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
    GEMINI_THINKING_BUDGET: int = 1024
    GENERATION_FANOUT_CONCURRENCY: int = 4
    # Per-block worker calls (orchestrator-worker pipeline). Defaults to
    # OpenAI gpt-4o-mini via strict tool-calling — cheapest tier with
    # grammar-constrained schema enforcement. Swap to DeepSeek V4 Pro by
    # setting:
    #   WORKER_BASE_URL=https://api.deepseek.com/beta
    #   WORKER_MODEL=deepseek-v4-pro
    #   WORKER_API_KEY=<deepseek-key>
    # DeepSeek is OpenAI-API-compatible, so the same openai SDK handles both.
    # Workers use tool-calling (not response_format) because DeepSeek's strict
    # mode is tool-only — letting both providers run the same code path.
    WORKER_MODEL: str = "gpt-4o-mini"
    WORKER_BASE_URL: str | None = None  # None = OpenAI default endpoint
    WORKER_API_KEY: str = ""  # empty falls back to OPENAI_API_KEY
    WORKER_TEMPERATURE: float = 0.0
    # 1500 is comfortable headroom for the largest block (worked_example with
    # 2 subgoals x 3 steps). Tighter caps turn runaway emissions into
    # fast-fail signals rather than full-budget burns.
    WORKER_MAX_TOKENS: int = 1500
    SUPABASE_URL: str = ""
    SUPABASE_SECRET_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "studydocs"
    OPENAI_API_KEY: str = ""
    CHAT_MODEL: str = "gpt-4o-mini"
    CHAT_TEMPERATURE: float = 0.7
    # OpenAI runs the planner via Structured Outputs because Gemini's grammar
    # compiler can't handle StudyOutline's nested-array + literal-enum shape
    # ("too many states for serving"). Workers stay on Gemini — their schemas
    # are flat and small. gpt-4.1-mini is the cost/capability sweet spot for
    # the planner's deliberation; bump to gpt-4.1 if outline quality slips.
    # Naming mirrors CHAT_* (domain-prefixed, no provider) — both happen to
    # live on OpenAI today but the setting names shouldn't presume that.
    PLANNER_MODEL: str = "gpt-4.1-mini"
    PLANNER_TEMPERATURE: float = 0.0
    PLANNER_MAX_TOKENS: int = 8192
    PHOENIX_ENABLED: bool = False
    PHOENIX_ENDPOINT: str = "http://localhost:6006/v1/traces"


settings = Settings()
