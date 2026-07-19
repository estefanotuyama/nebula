from collections.abc import Mapping
from enum import StrEnum

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModelRole(StrEnum):
    TUTOR = "tutor"
    COMPOSER = "composer"
    PLANNER = "planner"
    ILLUSTRATOR = "illustrator"
    COMPACTOR = "compactor"
    SOURCE_DIGEST = "source_digest"


class RoleModelConfig(BaseModel):
    model: str
    settings: dict[str, str | int | float | bool] = Field(default_factory=dict)
    fallback: tuple[str, ...]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        nested_model_default_partial_update=True,
        extra="ignore",
    )

    app_environment: str = "development"
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/nebula"
    test_database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/nebula_test"
    logfire_token: str = ""
    logfire_environment: str = "development"
    openai_api_key: str = ""
    google_api_key: str = ""
    deepseek_api_key: str = ""
    zai_api_key: str = ""
    compaction_token_threshold: int = 20_000
    assets_dir: str = "var/assets"
    source_max_bytes: int = 50 * 1024 * 1024
    source_max_pages: int = 300
    source_parse_timeout_seconds: float = 60.0
    source_grounding_token_budget: int = 12_000
    fake_model: bool = False
    fake_model_delta_delay_seconds: float = 0.02
    stream_heartbeat_seconds: float = 15.0
    run_shutdown_grace_seconds: float = 5.0
    web_concurrency: int = 1
    tutor: RoleModelConfig = RoleModelConfig(
        model="openai:gpt-5.6-luna",
        settings={"thinking": False},
        fallback=("google:gemini-3.5-flash",),
    )
    composer: RoleModelConfig = RoleModelConfig(
        model="openai:gpt-5.6-luna",
        settings={"thinking": "low"},
        fallback=("google:gemini-3.5-flash",),
    )
    planner: RoleModelConfig = RoleModelConfig(
        model="deepseek:deepseek-v4-pro",
        settings={"thinking": "xhigh"},
        fallback=("google:gemini-3.5-flash",),
    )
    illustrator: RoleModelConfig = RoleModelConfig(
        model="zai:glm-5.2",
        settings={"thinking": "high"},
        fallback=("google:gemini-3.5-flash",),
    )
    compactor: RoleModelConfig = RoleModelConfig(
        model="deepseek:deepseek-v4-flash",
        # §6.1: thinking off, unified shape (False) so the FallbackModel chain passes it as-is.
        settings={"thinking": False},
        fallback=("openai:gpt-5.4-nano",),
    )
    source_digest: RoleModelConfig = RoleModelConfig(
        model="deepseek:deepseek-v4-flash",
        settings={"thinking": "off"},
        fallback=("google:gemini-3.1-flash-lite",),
    )

    @property
    def role_models(self) -> Mapping[ModelRole, RoleModelConfig]:
        return {
            ModelRole.TUTOR: self.tutor,
            ModelRole.COMPOSER: self.composer,
            ModelRole.PLANNER: self.planner,
            ModelRole.ILLUSTRATOR: self.illustrator,
            ModelRole.COMPACTOR: self.compactor,
            ModelRole.SOURCE_DIGEST: self.source_digest,
        }


settings = Settings()
