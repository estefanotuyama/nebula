import asyncio
import json
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from pydantic_ai.usage import RunUsage

from app.core.config import Settings
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.events import (
    ChatDeltaEvent,
    ChatDeltaPayload,
    DurableEvent,
    durable_event,
    encode_sse,
)
from app.runs.executor import _usage_payload
from app.runs.live_chat import LiveChatHub
from app.runs.models import RunEvent
from app.runs.runtime import assert_single_worker
from app.runs.tasks import RunControl, TaskRegistry


async def test_event_bus_coalesces_payload_free_wakes() -> None:
    study_id = uuid4()
    bus = InMemoryStudyEventBus()

    async with bus.subscribe(study_id) as subscription:
        await bus.poke(study_id)
        await bus.poke(study_id)
        await asyncio.wait_for(subscription.wait(), timeout=0.1)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(subscription.wait(), timeout=0.01)


async def test_live_chat_offsets_are_monotonic_and_snapshots_are_run_scoped() -> None:
    study_id = uuid4()
    run_id = uuid4()
    hub = LiveChatHub()

    await hub.start(study_id, run_id)
    first = await hub.append(run_id, "Alpha")
    second = await hub.append(run_id, " beta")
    snapshot = hub.snapshot(run_id)

    assert (first.offset, second.offset) == (1, 2)
    assert snapshot.text == "Alpha beta"
    assert snapshot.through_offset == 2
    assert snapshot.phase == "awaiting"
    assert tuple(fragment.text for fragment in snapshot.fragments) == ("Alpha", " beta")

    await hub.finish(run_id)
    assert hub.snapshot(run_id).through_offset == 0


def test_sse_envelope_uses_event_seq_only_for_durable_events() -> None:
    durable = encode_sse(DurableEvent(event_seq=7, kind="run.started", payload={"run_id": str(uuid4())}))
    delta = encode_sse(ChatDeltaEvent(payload=ChatDeltaPayload(run_id=uuid4(), offset=1, text="Hi")))

    assert durable.startswith("id: 7\nevent: run.started\n")
    assert '"protocol_version":2' in durable
    assert "\nid:" not in delta
    assert delta.startswith("event: chat.delta\n")


async def test_task_registry_keeps_strong_refs_and_interrupts_after_grace() -> None:
    entered = asyncio.Event()
    interrupted: list[set[UUID]] = []

    async def execute(_: UUID, control: RunControl) -> None:
        entered.set()
        await control.shutdown_requested.wait()
        await asyncio.Event().wait()

    async def persist(run_ids: set[UUID]) -> None:
        interrupted.append(run_ids)

    registry = TaskRegistry(execute, persist, shutdown_grace_seconds=0.0)
    run_id = uuid4()
    registry.start(run_id)
    await entered.wait()

    assert registry.run_ids == frozenset({run_id})
    await registry.shutdown()
    assert interrupted == [{run_id}]


def test_single_worker_enforcement() -> None:
    assert_single_worker(Settings(web_concurrency=1))

    with pytest.raises(RuntimeError, match="WEB_CONCURRENCY=1"):
        assert_single_worker(Settings(web_concurrency=2))


def test_usage_payload_is_json_native_when_the_provider_reports_a_cost() -> None:
    # RunUsage is a third-party dataclass, so its field types are not ours to hold still: pydantic-ai
    # 2.32 added `cost` as a Decimal, which dataclasses.asdict preserves verbatim and the JSONB
    # serializer then dies on, failing the whole run at _finish_run. Only real providers populate it
    # (genai-prices has nothing to price a FunctionModel with), so every scripted test sees cost=None
    # and this is invisible until a real key is used.
    usage = RunUsage(
        input_tokens=3632,
        cache_write_tokens=3629,
        output_tokens=12,
        cost=Decimal("0.00042"),
    )

    payload = _usage_payload(usage)

    # json.dumps is what SQLAlchemy calls for a JSONB column, so this is the persistence boundary.
    json.dumps(payload)
    assert payload["cost"] == "0.00042"
    assert payload["input_tokens"] == 3632


def test_a_replayed_canvas_patch_carries_no_quiz_answer_key() -> None:
    # run_events keeps the committed payload verbatim (spec 4.2: the audit trail comes free with
    # replay), so the key is dropped where the event leaves the server, not where it is written.
    quiz = {
        "id": str(uuid4()),
        "position": 0,
        "type": "quiz",
        "revision": 1,
        "status": "active",
        "semantic_label": "Which lock has one owner?",
        "payload": {
            "question": "Which lock has one owner?",
            "quiz_type": "multiple_choice",
            "options": ["Mutex", "Semaphore"],
            "correct_answer": "Mutex",
        },
        "source_refs": [],
    }
    row = RunEvent(
        study_id=uuid4(),
        event_seq=3,
        run_id=uuid4(),
        kind="canvas.patch",
        payload={
            "command_id": str(uuid4()),
            "canvas_version": 1,
            "origin": "composer",
            "operations": [{"op": "append", "blocks": [quiz]}],
        },
    )

    event = durable_event(row)
    operations = event.payload["operations"]

    assert "correct_answer" not in json.dumps(event.payload)
    assert isinstance(operations, list)
    assert operations[0]["blocks"][0]["payload"]["question"] == "Which lock has one owner?"
    # The stored row is the audit trail and stays whole.
    assert row.payload["operations"][0]["blocks"][0]["payload"]["correct_answer"] == "Mutex"
