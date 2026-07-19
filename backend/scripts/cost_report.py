"""Cost visibility over runs.usage against the §6.2 budget line (<= $1.00/study p50).

Aggregates persisted per-run token usage into a per-study cost estimate at the default-config
prices (§6.1) and reports the p50, flagging any study over $2. Per-run usage already sums the
delegated Composer/Planner calls (they share the Tutor run's usage), so this is a per-study total,
not a per-role split; the per-role token/cost breakdown lives in Logfire, where each role is its own
agent span (§6.4). Estimates carry the spec's stated +/-50%; real numbers recalibrate with real use.

Usage: uv run python scripts/cost_report.py
"""

import asyncio
import math
import sys
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select

from app.core.database import async_session
from app.runs.models import Run

# §6.1 default assignment: Tutor and Composer are both gpt-5.6-luna and ~90% of the bill (§6.2).
PRICE_INPUT_PER_M = 1.0
PRICE_CACHE_READ_PER_M = 0.10
PRICE_OUTPUT_PER_M = 6.0
BUDGET_P50 = 1.00
INVESTIGATE_ABOVE = 2.00


@dataclass
class Usage:
    input_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0

    def cost(self) -> float:
        uncached_input = max(0, self.input_tokens - self.cache_read_tokens)
        return (
            uncached_input / 1_000_000 * PRICE_INPUT_PER_M
            + self.cache_read_tokens / 1_000_000 * PRICE_CACHE_READ_PER_M
            + self.output_tokens / 1_000_000 * PRICE_OUTPUT_PER_M
        )


def _int(value: Any) -> int:
    return value if isinstance(value, int) else 0


def _read_usage(raw: dict[str, Any] | None) -> Usage:
    if not raw:
        return Usage()
    details = raw.get("details") if isinstance(raw.get("details"), dict) else {}
    return Usage(
        input_tokens=_int(raw.get("input_tokens")) or _int(raw.get("request_tokens")),
        cache_read_tokens=_int(raw.get("cache_read_tokens")) or _int(details.get("cached_tokens")),
        output_tokens=_int(raw.get("output_tokens")) or _int(raw.get("response_tokens")),
    )


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    rank = max(0, math.ceil(pct / 100 * len(ordered)) - 1)
    return ordered[rank]


async def _run() -> None:
    per_study: dict[Any, Usage] = defaultdict(Usage)
    async with async_session() as session:
        rows = (
            await session.scalars(select(Run).where(Run.status == "completed").order_by(Run.study_id))
        ).all()
    for run in rows:
        usage = _read_usage(run.usage)
        totals = per_study[run.study_id]
        totals.input_tokens += usage.input_tokens
        totals.cache_read_tokens += usage.cache_read_tokens
        totals.output_tokens += usage.output_tokens

    if not per_study:
        sys.stdout.write("No completed runs with usage yet — study locally, then re-run (§6.2/§6.4).\n")
        return

    costs = [totals.cost() for totals in per_study.values()]
    p50 = _percentile(costs, 50)
    over_budget = [cost for cost in costs if cost > INVESTIGATE_ABOVE]
    sys.stdout.write(
        f"Cost per study (estimate at §6.1 default prices, +/-50%) over {len(per_study)} studies:\n"
    )
    sys.stdout.write(f"  p50 ${p50:.3f}   p95 ${_percentile(costs, 95):.3f}   max ${max(costs):.3f}\n")
    verdict = "within" if p50 <= BUDGET_P50 else "OVER"
    sys.stdout.write(f"  budget line <= ${BUDGET_P50:.2f}/study p50: p50 is {verdict} budget\n")
    sys.stdout.write(f"  studies over the ${INVESTIGATE_ABOVE:.2f} investigate line: {len(over_budget)}\n")
    sys.stdout.write("Per-role split is in Logfire (each role is its own agent span, §6.4).\n")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
