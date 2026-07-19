from dataclasses import dataclass
from typing import Protocol

import logfire
from pydantic_ai.messages import ModelMessage

from app.agents.illustrator.agent import illustrator_agent
from app.agents.illustrator.schemas import IllustrationRequest
from app.agents.models import ModelBinding
from app.canvas.sanitizer import SanitizationError, sanitize_svg


@dataclass(frozen=True)
class IllustrationSuccess:
    svg: str
    attempts: int


@dataclass(frozen=True)
class IllustrationFailure:
    attempts: int
    error: str


IllustrationOutcome = IllustrationSuccess | IllustrationFailure


class IllustrationExecutor(Protocol):
    async def execute(
        self,
        request: IllustrationRequest,
        *,
        namespace: str,
        max_retries: int,
    ) -> IllustrationOutcome: ...


class PydanticIllustrationExecutor:
    """Run the Illustrator, sanitize its SVG, and feed each rejection back for ≤max_retries retries."""

    def __init__(self, *, binding: ModelBinding) -> None:
        self._binding = binding

    async def execute(
        self,
        request: IllustrationRequest,
        *,
        namespace: str,
        max_retries: int,
    ) -> IllustrationOutcome:
        prompt = request.model_dump_json()
        history: list[ModelMessage] | None = None
        last_error = "no illustration was produced"
        for attempt in range(1, max_retries + 2):
            with logfire.span("run illustrator", role="illustrator", attempt=attempt):
                result = await illustrator_agent.run(
                    prompt,
                    message_history=history,
                    model=self._binding.model,
                    model_settings=self._binding.settings,
                    metadata={"role": "illustrator"},
                )
            history = result.all_messages()
            try:
                svg = sanitize_svg(result.output.svg, namespace=namespace)
            except SanitizationError as exc:
                last_error = str(exc)
                prompt = (
                    f"The previous SVG was rejected by the sanitizer: {exc}. Return a corrected "
                    "SvgArtifact that fixes exactly this problem and stays within the allowlist and budget."
                )
                continue
            return IllustrationSuccess(svg=svg, attempts=attempt)
        return IllustrationFailure(attempts=max_retries + 1, error=last_error)
