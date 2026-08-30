from collections.abc import Sequence
from typing import Protocol, cast
from uuid import UUID

from app.agents.prompting import escape_prompt_text
from app.memory.schemas import (
    LearnerMemoryContext,
    LearnerMemoryPromptNote,
    MemoryBasis,
    MemoryKind,
)
from app.memory.service import LANGUAGE_NOTE_KEY


class ProjectedMemoryNote(Protocol):
    id: UUID
    concept_key: str
    kind: str
    observation: str
    basis: str


def learner_memory_context(
    global_notes: Sequence[ProjectedMemoryNote],
    current_topic_notes: Sequence[ProjectedMemoryNote],
) -> LearnerMemoryContext:
    return LearnerMemoryContext(
        global_notes=tuple(_prompt_note(note) for note in global_notes if not _is_language_note(note)),
        current_topic_notes=tuple(_prompt_note(note) for note in current_topic_notes),
    )


def tutor_memory_references(
    global_notes: Sequence[ProjectedMemoryNote],
    current_topic_notes: Sequence[ProjectedMemoryNote],
) -> dict[str, UUID]:
    visible_global = tuple(note for note in global_notes if not _is_language_note(note))
    return {
        **{f"U{index}": note.id for index, note in enumerate(visible_global, start=1)},
        **{f"T{index}": note.id for index, note in enumerate(current_topic_notes, start=1)},
    }


def render_tutor_learner_memory(
    global_notes: Sequence[ProjectedMemoryNote],
    current_topic_notes: Sequence[ProjectedMemoryNote],
    references: dict[str, UUID],
) -> str:
    visible_global = tuple(note for note in global_notes if not _is_language_note(note))
    global_lines = tuple(_tutor_line(_reference_for(note.id, references), note) for note in visible_global)
    topic_lines = tuple(
        _tutor_line(_reference_for(note.id, references), note) for note in current_topic_notes
    )
    return _render_block(global_lines, topic_lines)


def render_learner_memory(context: LearnerMemoryContext) -> str:
    return _render_block(
        tuple(_semantic_line(note) for note in context.global_notes),
        tuple(_semantic_line(note) for note in context.current_topic_notes),
    )


def append_learner_memory(payload: str, context: LearnerMemoryContext) -> str:
    rendered = render_learner_memory(context)
    return f"{payload}\n{rendered}" if rendered else payload


def _prompt_note(note: ProjectedMemoryNote) -> LearnerMemoryPromptNote:
    return LearnerMemoryPromptNote(
        kind=cast(MemoryKind, note.kind),
        basis=cast(MemoryBasis, note.basis),
        observation=note.observation,
    )


def _is_language_note(note: ProjectedMemoryNote) -> bool:
    return note.kind == "preference" and note.concept_key.casefold() == LANGUAGE_NOTE_KEY


def _reference_for(note_id: UUID, references: dict[str, UUID]) -> str:
    return next(reference for reference, referenced_id in references.items() if referenced_id == note_id)


def _tutor_line(reference: str, note: ProjectedMemoryNote) -> str:
    return (
        f"- {reference}; key {_safe(note.concept_key)}; "
        f"{_safe(note.kind)} ({_safe(note.basis)}): {_safe(note.observation)}"
    )


def _semantic_line(note: LearnerMemoryPromptNote) -> str:
    return f"- {_safe(note.kind)} ({_safe(note.basis)}): {_safe(note.observation)}"


def _render_block(global_lines: tuple[str, ...], topic_lines: tuple[str, ...]) -> str:
    if not global_lines and not topic_lines:
        return ""
    sections: list[str] = ["<learner_memory>"]
    if global_lines:
        sections.extend(("<global>", *global_lines, "</global>"))
    if topic_lines:
        sections.extend(("<current_topic>", *topic_lines, "</current_topic>"))
    sections.append("</learner_memory>")
    return "\n".join(sections)


def _safe(value: str) -> str:
    return escape_prompt_text(" ".join(value.split()))
