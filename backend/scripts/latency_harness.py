"""Warm-path latency harness (§4.8) — NOT part of CI.

Drives the real streaming path end to end (create study -> run -> committed patches -> SSE),
timing from user submit to first chat token (TTFT) and to first canvas block, split free-form vs
source. Built to dry-run under FAKE_MODEL=1; the real-provider numbers land at Checkpoint C. There
is no gating here — this is measurement and honesty, never a pass/fail bar.

Usage: FAKE_MODEL=1 uv run python scripts/latency_harness.py [samples]
"""

import asyncio
import math
import sys
import tempfile
from dataclasses import dataclass, field
from time import perf_counter
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.database import Base
from app.core.dependencies import get_or_create_current_user
from app.runs.runtime import RunRuntime
from tests.fixtures.decks import synthetic_pptx

DEFAULT_SAMPLES = 20
CONSUME_TIMEOUT_SECONDS = 20.0
FREE_FORM_PROMPT = "Explain how a B-tree stays balanced as it grows."
SOURCE_PROMPT = "Teach me this deck."


@dataclass
class Samples:
    ttft: list[float] = field(default_factory=list)
    first_block: list[float] = field(default_factory=list)


async def _consume(runtime: RunRuntime, study_id: UUID, after: int, t0: float) -> tuple[float, float]:
    ttft: float | None = None
    first_block: float | None = None
    stream = runtime.streamer.events(study_id, after)

    async def run() -> None:
        nonlocal ttft, first_block
        async for event in stream:
            now = perf_counter() - t0
            if event.kind == "canvas.patch" and first_block is None:
                first_block = now
            elif ttft is None and _is_first_token(event):
                ttft = now
            if ttft is not None and first_block is not None:
                return

    try:
        await asyncio.wait_for(run(), CONSUME_TIMEOUT_SECONDS)
    finally:
        await stream.aclose()
    if ttft is None or first_block is None:
        raise RuntimeError("the run produced no chat token or canvas block within the timeout")
    return ttft, first_block


def _is_first_token(event: object) -> bool:
    # First visible chat token: a live delta, a sync carrying accumulated text, or — if live deltas
    # were missed before we subscribed — the durable assistant chat.message.
    kind = getattr(event, "kind", None)
    if kind == "chat.delta":
        return True
    payload = getattr(event, "payload", None)
    if kind == "chat.sync":
        return bool(getattr(payload, "text", ""))
    if kind == "chat.message" and isinstance(payload, dict):
        return payload.get("role") == "assistant"
    return False


async def _measure_free_form(runtime: RunRuntime, user_id: UUID, into: Samples) -> None:
    t0 = perf_counter()
    restore = await runtime.create_study(user_id=user_id, message=FREE_FORM_PROMPT)
    ttft, first_block = await _consume(runtime, restore.id, restore.stream_cursor, t0)
    into.ttft.append(ttft)
    into.first_block.append(first_block)


async def _measure_source(runtime: RunRuntime, user_id: UUID, deck: bytes, into: Samples) -> None:
    t0 = perf_counter()
    restore = await runtime.create_study_with_source(
        user_id=user_id,
        message=SOURCE_PROMPT,
        filename="deck.pptx",
        content=deck,
    )
    ttft, first_block = await _consume(runtime, restore.id, restore.stream_cursor, t0)
    into.ttft.append(ttft)
    into.first_block.append(first_block)


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(0, math.ceil(pct / 100 * len(ordered)) - 1)
    return ordered[rank]


def _fmt(value: float | None) -> str:
    return "   -  " if value is None else f"{value * 1000:6.0f}"


def _report(label: str, samples: Samples) -> None:
    line = (
        f"{label:<10} n={len(samples.ttft):<3} "
        f"TTFT p50 {_fmt(_percentile(samples.ttft, 50))}ms  p95 {_fmt(_percentile(samples.ttft, 95))}ms   "
        f"first-block p50 {_fmt(_percentile(samples.first_block, 50))}ms  "
        f"p95 {_fmt(_percentile(samples.first_block, 95))}ms"
    )
    sys.stdout.write(f"{line}\n")


async def _run(samples: int) -> None:
    engine = create_async_engine(settings.test_database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    assets_dir = tempfile.mkdtemp(prefix="nebula-latency-")
    run_settings = settings.model_copy(update={"fake_model": True, "assets_dir": assets_dir})
    runtime = RunRuntime(session_factory=session_factory, settings=run_settings)
    deck = synthetic_pptx()

    free_form = Samples()
    source = Samples()
    try:
        async with session_factory() as session, session.begin():
            user_id = (await get_or_create_current_user(session)).id
        for _ in range(samples):
            await _measure_free_form(runtime, user_id, free_form)
            await _measure_source(runtime, user_id, deck, source)
    finally:
        await runtime.shutdown()
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await engine.dispose()

    mode = "FAKE_MODEL" if run_settings.fake_model else "REAL PROVIDER"
    sys.stdout.write(f"Warm-path latency ({mode}, {samples} samples/path) — from user submit\n")
    _report("free-form", free_form)
    _report("source", source)
    sys.stdout.write(
        "Warm free-form targets (§4.8): first token < 1s, first block 2-4s. "
        "Fake numbers reflect the harness path, not model latency; real numbers land at Checkpoint C.\n"
    )


def main() -> None:
    samples = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SAMPLES
    asyncio.run(_run(samples))


if __name__ == "__main__":
    main()
