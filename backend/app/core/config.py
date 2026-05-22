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
    # Per-section calls are bounded to ~8 blocks (see SectionBlocks). At a
    # generous ~1k tokens/block + thinking + schema overhead, ~12k is plenty;
    # capping smaller turns a runaway from a $0.50 / 30s burn into a fast fail.
    GEMINI_SECTION_MAX_OUTPUT_TOKENS: int = 12288
    GEMINI_THINKING_BUDGET: int = 1024
    GEMINI_PLANNER_THINKING_BUDGET: int = 1024
    GEMINI_SECTION_THINKING_BUDGET: int = 512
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
