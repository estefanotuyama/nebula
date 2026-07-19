from pydantic_settings import SettingsConfigDict
from pytest import MonkeyPatch

from app.core.config import ModelRole, Settings


class NoEnvSettings(Settings):
    model_config = SettingsConfigDict(env_file=None)


def test_default_model_configuration() -> None:
    settings = NoEnvSettings()

    expected = {
        ModelRole.TUTOR: (
            "openai:gpt-5.6-luna",
            {"effort": "none"},
            ("google:gemini-3.5-flash",),
        ),
        ModelRole.COMPOSER: (
            "openai:gpt-5.6-luna",
            {"effort": "low"},
            ("google:gemini-3.5-flash",),
        ),
        ModelRole.PLANNER: (
            "deepseek:deepseek-v4-pro",
            {"thinking": "on", "effort": "max"},
            ("google:gemini-3.5-flash",),
        ),
        ModelRole.ILLUSTRATOR: (
            "zai:glm-5.2",
            {"effort": "high"},
            ("google:gemini-3.5-flash",),
        ),
        ModelRole.COMPACTOR: (
            "deepseek:deepseek-v4-flash",
            {"thinking": "off"},
            ("openai:gpt-5.4-nano",),
        ),
        ModelRole.SOURCE_DIGEST: (
            "deepseek:deepseek-v4-flash",
            {"thinking": "off"},
            ("google:gemini-3.1-flash-lite",),
        ),
    }

    actual = {
        role: (config.model, config.settings, config.fallback)
        for role, config in settings.role_models.items()
    }

    assert actual == expected


def test_tutor_effort_is_env_overridable(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("TUTOR__SETTINGS", '{"effort":"low"}')

    settings = NoEnvSettings()

    assert settings.tutor.settings == {"effort": "low"}


def test_fake_model_mode_is_env_selectable(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_MODEL", "1")

    settings = NoEnvSettings()

    assert settings.fake_model is True
