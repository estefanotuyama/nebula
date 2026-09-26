"""Report persisted, model-priced completed-run subtotals; never estimate unattributed usage."""

import asyncio
import math
import sys
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select

from app.core.database import async_session
from app.runs.models import Run


@dataclass
class StudyCost:
    priced: Decimal = Decimal(0)
    priced_runs: int = 0
    unpriced_runs: int = 0
    other_runs: int = 0


def _recorded_cost(usage: dict[str, Any] | None) -> Decimal | None:
    value = usage.get("cost") if isinstance(usage, dict) else None
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    try:
        cost = Decimal(str(value))
    except InvalidOperation:
        return None
    return cost if cost.is_finite() and cost >= 0 else None


def _percentile(values: list[Decimal], pct: float) -> Decimal:
    ordered = sorted(values)
    rank = max(0, math.ceil(pct / 100 * len(ordered)) - 1)
    return ordered[rank]


def render_cost_report(rows: list[tuple[str, str, dict[str, Any] | None]]) -> str:
    per_study: dict[str, StudyCost] = defaultdict(StudyCost)
    for study_id, status, usage in rows:
        summary = per_study[study_id]
        if status != "completed":
            summary.other_runs += 1
        elif (cost := _recorded_cost(usage)) is None:
            summary.unpriced_runs += 1
        else:
            summary.priced += cost
            summary.priced_runs += 1

    eligible = [
        item.priced
        for item in per_study.values()
        if item.priced_runs and not item.unpriced_runs and not item.other_runs
    ]
    unpriced = sum(item.unpriced_runs for item in per_study.values())
    other = sum(item.other_runs for item in per_study.values())
    lines = [
        "Recorded completed-run cost is a subtotal, not a bill: detached work and failed/cancelled "
        "attempts may cost money."
    ]
    if eligible:
        lines.append(
            f"Fully priced completed-run studies: {len(eligible)}; "
            f"p50 ${_percentile(eligible, 50):.3f}, "
            f"p95 ${_percentile(eligible, 95):.3f}, max ${max(eligible):.3f}."
        )
    else:
        lines.append("No studies have a complete set of priced, completed runs.")
    lines.append(
        f"Incomplete evidence: {unpriced} completed runs without recorded cost; "
        f"{other} non-completed runs; {len(per_study) - len(eligible)} studies excluded from percentiles."
    )
    return "\n".join(lines) + "\n"


async def _run() -> None:
    async with async_session() as session:
        rows = (await session.execute(select(Run.study_id, Run.status, Run.usage))).all()
    sys.stdout.write(render_cost_report([(str(study_id), status, usage) for study_id, status, usage in rows]))


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
