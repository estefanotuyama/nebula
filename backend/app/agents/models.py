from dataclasses import dataclass
from typing import cast

from pydantic_ai.models import Model, infer_model
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers import Provider, infer_provider
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_ai.providers.google import GoogleProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings, ThinkingLevel

from app.core.config import RoleModelConfig, Settings


@dataclass(frozen=True)
class ModelBinding:
    model: Model
    settings: ModelSettings


@dataclass(frozen=True)
class AgentModelBindings:
    tutor: ModelBinding
    composer: ModelBinding
    planner: ModelBinding
    illustrator: ModelBinding


def build_agent_model_bindings(settings: Settings) -> AgentModelBindings:
    return AgentModelBindings(
        tutor=_build_binding(settings.tutor, settings),
        composer=_build_binding(settings.composer, settings),
        planner=_build_binding(settings.planner, settings),
        illustrator=_build_binding(settings.illustrator, settings),
    )


def build_compactor_binding(settings: Settings) -> ModelBinding:
    # The Compactor is model-assisted infrastructure, not an agent, so it lives outside
    # AgentModelBindings but goes through the same provider-neutral settings gate.
    return _build_binding(settings.compactor, settings)


def _build_binding(config: RoleModelConfig, settings: Settings) -> ModelBinding:
    models = [_configured_model(model_id, settings) for model_id in (config.model, *config.fallback)]
    return ModelBinding(
        model=FallbackModel(models[0], *models[1:]),
        settings=_unified_settings(config),
    )


def _configured_model(model_id: str, settings: Settings) -> Model:
    if model_id == "openai:gpt-6-luna":
        # Pydantic AI's bundled profile does not yet recognize Luna 6 reasoning.
        return OpenAIResponsesModel(
            "gpt-6-luna",
            provider=OpenAIProvider(api_key=settings.openai_api_key or None),
            profile=OpenAIModelProfile(
                supports_thinking=True,
                openai_supports_reasoning=True,
                openai_reasoning_enabled_by_default=True,
                openai_supports_reasoning_effort_none=True,
                openai_supports_encrypted_reasoning_content=True,
                openai_supports_phase=True,
                openai_supports_minimal_reasoning_effort=False,
            ),
        )

    def provider_factory(provider_name: str) -> Provider[object]:
        if provider_name in {"openai", "openai-responses", "openai-chat"}:
            return cast(
                Provider[object],
                OpenAIProvider(api_key=settings.openai_api_key or None),
            )
        if provider_name == "google":
            return cast(
                Provider[object],
                GoogleProvider(api_key=settings.google_api_key),
            )
        if provider_name == "deepseek":
            return cast(
                Provider[object],
                DeepSeekProvider(api_key=settings.deepseek_api_key or None),
            )
        return cast(Provider[object], infer_provider(provider_name))

    return infer_model(model_id, provider_factory=provider_factory)


def _unified_settings(config: RoleModelConfig) -> ModelSettings:
    unexpected = set(config.settings) - {"thinking"}
    if unexpected:
        names = ", ".join(sorted(unexpected))
        raise ValueError(f"fallback model settings must be provider-neutral; found: {names}")
    thinking = config.settings.get("thinking")
    allowed_levels = {"minimal", "low", "medium", "high", "xhigh"}
    if not isinstance(thinking, bool) and thinking not in allowed_levels:
        raise ValueError("fallback model settings require a unified thinking level")
    return {"thinking": cast(ThinkingLevel, thinking)}
