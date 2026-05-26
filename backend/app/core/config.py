from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/nebula"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_TEMPERATURE: float = 0.0
    GEMINI_MAX_OUTPUT_TOKENS: int = 65536
    # Per-block worker calls (orchestrator-worker pipeline). Each worker emits
    # exactly one block, schema-bounded to a handful of fields, so 1500 is
    # comfortable headroom even for the largest block (worked_example with
    # 2 subgoals x 3 steps). Tighter caps turn runaway emissions into
    # fast-fail signals rather than full-budget burns.
    GEMINI_WORKER_MAX_OUTPUT_TOKENS: int = 1500
    GEMINI_THINKING_BUDGET: int = 1024
    GEMINI_PLANNER_THINKING_BUDGET: int = 1024
    GENERATION_FANOUT_CONCURRENCY: int = 4
    SUPABASE_URL: str = ""
    SUPABASE_SECRET_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "studydocs"
    OPENAI_API_KEY: str = ""
    CHAT_MODEL: str = "gpt-4o-mini"
    CHAT_TEMPERATURE: float = 0.7
    PHOENIX_ENABLED: bool = False
    PHOENIX_ENDPOINT: str = "http://localhost:6006/v1/traces"


settings = Settings()
