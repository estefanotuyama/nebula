from typing import Protocol
from uuid import UUID


class StudyWakeChannel(Protocol):
    async def poke(self, study_id: UUID) -> None:
        """Wake subscribers that may have durable events to read."""
