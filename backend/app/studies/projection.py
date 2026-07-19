import json
from dataclasses import dataclass
from datetime import date
from typing import cast
from uuid import UUID

from pydantic_ai import ModelMessage, ModelRequest, SystemPromptPart
from pydantic_ai.messages import ModelMessagesTypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.deps import CanvasDigestItem, StudySnapshot
from app.canvas.models import CanvasBlock
from app.runs.models import Run
from app.studies.models import Study, StudyMessage

RECENT_RUN_LIMIT = 24
RECENT_TURN_CHARACTER_BUDGET = 24_000


@dataclass(frozen=True)
class StudyProjection:
    snapshot: StudySnapshot
    message_history: tuple[ModelMessage, ...]
    user_prompt: str


async def build_study_projection(
    session: AsyncSession,
    *,
    run_id: UUID,
    system_prompt: str,
) -> StudyProjection | None:
    row = (
        await session.execute(
            select(Run, Study, StudyMessage.content)
            .join(Study, Study.id == Run.study_id)
            .join(
                StudyMessage,
                (StudyMessage.run_id == Run.id) & (StudyMessage.role == "user"),
            )
            .where(Run.id == run_id)
        )
    ).one_or_none()
    if row is None:
        return None
    run, study, user_prompt = row
    if run.status not in {"running", "cancel_requested"}:
        return None

    digest = tuple(
        CanvasDigestItem(
            id=block_id,
            position=position,
            type=block_type,
            revision=revision,
            status=status,
            semantic_label=semantic_label,
        )
        for block_id, position, block_type, revision, status, semantic_label in (
            await session.execute(
                select(
                    CanvasBlock.id,
                    CanvasBlock.position,
                    CanvasBlock.type,
                    CanvasBlock.revision,
                    CanvasBlock.status,
                    CanvasBlock.semantic_label,
                )
                .where(CanvasBlock.study_id == study.id)
                .order_by(CanvasBlock.position)
            )
        ).all()
    )
    snapshot = StudySnapshot(
        study_id=study.id,
        title=study.title,
        language=study.language,
        canvas_version=study.canvas_version,
        current_date=date.today(),
        thread_summary=cast(dict[str, object] | None, study.thread_summary),
        canvas_digest=digest,
    )
    recent_rows = (
        await session.execute(
            select(Run.model_messages, Run.schema_version)
            .where(
                Run.study_id == study.id,
                Run.run_seq < run.run_seq,
                Run.status == "completed",
            )
            .order_by(Run.run_seq.desc())
            .limit(RECENT_RUN_LIMIT)
        )
    ).all()
    selected_turns: list[list[dict[str, object]]] = []
    selected_characters = 0
    for payload, schema_version in recent_rows:
        if schema_version != 1:
            raise RuntimeError(f"Unsupported run model_messages schema version: {schema_version}")
        turn = cast(list[dict[str, object]], payload)
        turn_characters = len(json.dumps(turn, separators=(",", ":")))
        if selected_turns and selected_characters + turn_characters > RECENT_TURN_CHARACTER_BUDGET:
            break
        selected_turns.append(turn)
        selected_characters += turn_characters

    history: list[ModelMessage] = [
        ModelRequest(
            parts=[
                SystemPromptPart(system_prompt),
                SystemPromptPart(f"<study_snapshot>{snapshot.model_dump_json()}</study_snapshot>"),
            ]
        )
    ]
    for turn in reversed(selected_turns):
        history.extend(ModelMessagesTypeAdapter.validate_python(turn))
    return StudyProjection(
        snapshot=snapshot,
        message_history=tuple(history),
        user_prompt=user_prompt,
    )
