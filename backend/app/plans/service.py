from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import NotFoundError
from app.core.wake_channel import StudyWakeChannel
from app.plans.models import PlanItem, PlanItemCoverage
from app.plans.schemas import CoverageReceipt, CoverageState
from app.runs.models import RunEvent
from app.runs.support import lock_owned_study, next_event_seq


@dataclass(frozen=True)
class CoverageService:
    session_factory: async_sessionmaker[AsyncSession]
    wake_channel: StudyWakeChannel

    async def mark_coverage(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        run_id: UUID,
        plan_item_id: UUID,
        state: CoverageState,
        evidence: str,
    ) -> CoverageReceipt:
        async with self.session_factory() as session, session.begin():
            study = await lock_owned_study(session, user_id=user_id, study_id=study_id)
            item = await session.get(PlanItem, plan_item_id, with_for_update=True)
            if item is None:
                raise NotFoundError("Plan item", str(plan_item_id))
            coverage = await session.get(PlanItemCoverage, plan_item_id, with_for_update=True)
            evidence_summary = evidence if state == "covered" else None
            evidence_study_id = study.id if state == "covered" else None
            if coverage is None:
                coverage = PlanItemCoverage(
                    plan_item_id=plan_item_id,
                    state=state,
                    evidence_summary=evidence_summary,
                    evidence_study_id=evidence_study_id,
                )
                session.add(coverage)
            else:
                coverage.state = state
                coverage.evidence_summary = evidence_summary
                coverage.evidence_study_id = evidence_study_id
            event_seq = await next_event_seq(session, study.id)
            session.add(
                RunEvent(
                    study_id=study.id,
                    event_seq=event_seq,
                    run_id=run_id,
                    kind="coverage.updated",
                    payload={
                        "plan_item_id": str(plan_item_id),
                        "state": state,
                        "evidence_summary": evidence_summary,
                        "evidence_study_id": str(evidence_study_id)
                        if evidence_study_id is not None
                        else None,
                    },
                )
            )
            receipt = CoverageReceipt(
                plan_item_id=plan_item_id,
                state=state,
                evidence_summary=evidence_summary,
                evidence_study_id=evidence_study_id,
                event_seq=event_seq,
            )
        await self.wake_channel.poke(study_id)
        return receipt
