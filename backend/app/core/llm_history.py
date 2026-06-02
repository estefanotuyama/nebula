"""Shared helpers for converting our chat schemas into Pydantic AI messages.

Both the study-chat (``app.chat.service``) and intake-chat
(``app.learn.service``) flows replay the same user/assistant turn history to
the model. The conversion is identical — extracting it here keeps the two
services from drifting.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)


class _RoleContent(Protocol):
    """Structural type for any message with a role + textual content."""

    role: str
    content: str


def history_to_messages(history: Iterable[_RoleContent]) -> list[ModelMessage]:
    """Convert a user/assistant transcript into Pydantic AI's message format.

    Each turn becomes one ``ModelRequest`` (user) or ``ModelResponse``
    (assistant) so the model sees the conversation as it actually unfolded.
    """
    messages: list[ModelMessage] = []
    for m in history:
        if m.role == "user":
            messages.append(ModelRequest(parts=[UserPromptPart(content=m.content)]))
        else:
            messages.append(ModelResponse(parts=[TextPart(content=m.content)]))
    return messages
