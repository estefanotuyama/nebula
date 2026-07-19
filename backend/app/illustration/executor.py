from dataclasses import dataclass
from typing import Protocol

import logfire
from pydantic_ai.messages import ModelMessage

from app.agents.illustrator.agent import illustrator_agent
from app.agents.illustrator.schemas import IllustrationRequest
from app.agents.models import ModelBinding, build_agent_model_bindings
from app.canvas.sanitizer import SanitizationError, sanitize_svg
from app.core.config import Settings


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

    # Bindings build lazily on first execute (never at import): provider construction requires API
    # keys, and RunRuntime is instantiated when app.main is imported — same pattern as PydanticRunExecutor.
    def __init__(self, *, settings: Settings | None = None, binding: ModelBinding | None = None) -> None:
        if settings is None and binding is None:
            raise ValueError("settings or a model binding is required")
        self._settings = settings
        self._binding = binding

    def _model_binding(self) -> ModelBinding:
        if self._binding is None:
            assert self._settings is not None
            self._binding = build_agent_model_bindings(self._settings).illustrator
        return self._binding

    async def execute(
        self,
        request: IllustrationRequest,
        *,
        namespace: str,
        max_retries: int,
    ) -> IllustrationOutcome:
        binding = self._model_binding()
        prompt = request.model_dump_json()
        history: list[ModelMessage] | None = None
        last_error = "no illustration was produced"
        for attempt in range(1, max_retries + 2):
            with logfire.span("run illustrator", role="illustrator", attempt=attempt):
                result = await illustrator_agent.run(
                    prompt,
                    message_history=history,
                    model=binding.model,
                    model_settings=binding.settings,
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
