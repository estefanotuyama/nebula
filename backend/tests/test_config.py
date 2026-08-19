from pydantic_ai.models.fallback import FallbackModel
from pydantic_settings import SettingsConfigDict
from pytest import MonkeyPatch

from app.agents.models import build_agent_model_bindings, build_compactor_binding
from app.core.config import ModelRole, Settings


class NoEnvSettings(Settings):
    model_config = SettingsConfigDict(env_file=None)


def test_default_model_configuration() -> None:
    settings = NoEnvSettings()

    expected = {
        ModelRole.TUTOR: (
            "openai:gpt-5.6-luna",
            {"thinking": "medium"},
            ("google:gemini-3.7-flash",),
        ),
        ModelRole.COMPOSER: (
            "openai:gpt-5.6-luna",
            {"thinking": "medium"},
            ("google:gemini-3.7-flash",),
        ),
        ModelRole.PLANNER: (
            "deepseek:deepseek-v4-flash",
            {"thinking": "high"},
            ("google:gemini-3.7-flash",),
        ),
        ModelRole.ILLUSTRATOR: (
            "deepseek:deepseek-v4-flash",
            {"thinking": "high"},
            ("openai:gpt-5.6-luna",),
        ),
        ModelRole.COMPACTOR: (
            "openai:gpt-5.6-luna",
            {"thinking": False},
            ("google:gemini-3.5-flash-lite",),
        ),
        ModelRole.SOURCE_DIGEST: (
            "google:gemini-3.5-flash-lite",
            {"thinking": False},
            ("openai:gpt-5.6-luna",),
        ),
    }

    actual = {
        role: (config.model, config.settings, config.fallback)
        for role, config in settings.role_models.items()
    }

    assert actual == expected


def test_tutor_thinking_is_env_overridable(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("TUTOR__SETTINGS", '{"thinking":"low"}')

    settings = NoEnvSettings()

    assert settings.tutor.settings == {"thinking": "low"}


def test_fake_model_mode_is_env_selectable(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_MODEL", "1")

    settings = NoEnvSettings()

    assert settings.fake_model is True


def test_agent_roles_use_fallback_models_with_unified_settings() -> None:
    settings = NoEnvSettings(
        openai_api_key="test",
        google_api_key="test",
        deepseek_api_key="test",
    )

    bindings = build_agent_model_bindings(settings)

    assert isinstance(bindings.tutor.model, FallbackModel)
    assert isinstance(bindings.composer.model, FallbackModel)
    assert isinstance(bindings.planner.model, FallbackModel)
    assert isinstance(bindings.illustrator.model, FallbackModel)
    assert [model.model_name for model in bindings.tutor.model.models] == [
        "gpt-5.6-luna",
        "gemini-3.7-flash",
    ]
    assert [model.model_name for model in bindings.illustrator.model.models] == [
        "deepseek-v4-flash",
        "gpt-5.6-luna",
    ]
    assert bindings.tutor.settings == {"thinking": "medium"}
    assert bindings.composer.settings == {"thinking": "medium"}
    assert bindings.planner.settings == {"thinking": "high"}
    assert bindings.illustrator.settings == {"thinking": "high"}


def test_compactor_binding_uses_unified_off_settings() -> None:
    settings = NoEnvSettings(openai_api_key="test", google_api_key="test")

    binding = build_compactor_binding(settings)

    assert isinstance(binding.model, FallbackModel)
    assert [model.model_name for model in binding.model.models] == [
        "gpt-5.6-luna",
        "gemini-3.5-flash-lite",
    ]
    assert binding.settings == {"thinking": False}
