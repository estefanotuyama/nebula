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

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/nebula"
    test_database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/nebula_test"
    logfire_token: str = ""
    logfire_environment: str = "development"
    openai_api_key: str = ""
    google_api_key: str = ""
    deepseek_api_key: str = ""
    # Matches studies/projection.py's RECENT_TURN_TOKEN_BUDGET on purpose. §442 says the trigger
    # measures the projection builder's own estimate of the recent-turn tail, and a trigger above
    # what the window carries leaves every run in between covered by nothing: unsummarized because
    # the fold has not run, unreadable because the window stopped short. At the previous 20k that
    # band reached six runs and 15k tokens. Raising this trades a learner's own turns for fewer
    # Compactor calls, which is the cheapest model in the roster.
    compaction_token_threshold: int = 6_000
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
        settings={"thinking": "medium"},
        fallback=("google:gemini-3.7-flash",),
    )
    composer: RoleModelConfig = RoleModelConfig(
        model="openai:gpt-5.6-luna",
        settings={"thinking": "medium"},
        fallback=("google:gemini-3.7-flash",),
    )
    planner: RoleModelConfig = RoleModelConfig(
        model="deepseek:deepseek-v4-flash",
        settings={"thinking": "high"},
        fallback=("google:gemini-3.7-flash",),
    )
    illustrator: RoleModelConfig = RoleModelConfig(
        model="deepseek:deepseek-v4-flash",
        settings={"thinking": "high"},
        fallback=("openai:gpt-5.6-luna",),
    )
    compactor: RoleModelConfig = RoleModelConfig(
        model="openai:gpt-5.6-luna",
        # §6.1: thinking off, unified shape (False) so the FallbackModel chain passes it as-is.
        settings={"thinking": False},
        fallback=("google:gemini-3.5-flash-lite",),
    )
    source_digest: RoleModelConfig = RoleModelConfig(
        model="google:gemini-3.5-flash-lite",
        settings={"thinking": False},
        fallback=("openai:gpt-5.6-luna",),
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
