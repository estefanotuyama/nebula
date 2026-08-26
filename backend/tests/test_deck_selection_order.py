from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.memory.models import LearnerNote
from app.memory.service import rank_notes

USER_ID = UUID("00000000-0000-0000-0000-000000000001")
LOW_ID = UUID("00000000-0000-0000-0000-000000000001")
HIGH_ID = UUID("ffffffff-ffff-ffff-ffff-ffffffffffff")


def _note(*, note_id: UUID, observed_at: datetime, concept_key: str) -> LearnerNote:
    return LearnerNote(
        id=note_id,
        user_id=USER_ID,
        scope="user",
        topic_id=None,
        concept_key=concept_key,
        kind="prior_knowledge",
        observation="A deck of material.",
        basis="stated",
        status="active",
        evidence_refs=[],
        last_observed_at=observed_at,
    )


def test_rank_notes_picks_by_recency_not_reverse_uuid() -> None:
    """When spec ranking keys match, last_observed_at decides — not reverse UUID sort.

    rank_notes folded str(id) into sorted(..., reverse=True), so a lexicographically
    larger UUID won whenever concept match, kind class, and recency tied. UUID may
    only break a remaining tie, and only in ascending order.
    """
    now = datetime(2026, 8, 26, 19, 0, tzinfo=UTC)
    older = _note(note_id=HIGH_ID, observed_at=now - timedelta(hours=2), concept_key="mechanics")
    newer = _note(note_id=LOW_ID, observed_at=now, concept_key="electromagnetism")

    ranked = rank_notes([older, newer], current_concept_keys=frozenset())
    assert [note.id for note in ranked] == [newer.id, older.id]

    ranked_reversed = rank_notes([newer, older], current_concept_keys=frozenset())
    assert [note.id for note in ranked_reversed] == [newer.id, older.id]

    tied_high = _note(note_id=HIGH_ID, observed_at=now, concept_key="mechanics")
    tied_low = _note(note_id=LOW_ID, observed_at=now, concept_key="electromagnetism")
    tied = rank_notes([tied_high, tied_low], current_concept_keys=frozenset())
    assert [note.id for note in tied] == [tied_low.id, tied_high.id]
    tied_reversed = rank_notes([tied_low, tied_high], current_concept_keys=frozenset())
    assert [note.id for note in tied_reversed] == [tied_low.id, tied_high.id]
