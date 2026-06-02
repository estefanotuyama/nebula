from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/nebula"
    GENERATION_FANOUT_CONCURRENCY: int = 4
    # Bounds concurrent image uploads to Supabase. A dense deck can hold
    # hundreds of images; an unbounded gather would exhaust sockets and trip
    # storage rate limits.
    IMAGE_UPLOAD_CONCURRENCY: int = 8
    SUPABASE_URL: str = ""
    SUPABASE_SECRET_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "studydocs"

    # --- Slides-upload generation (multimodal Gemini call) ---
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_TEMPERATURE: float = 0.0
    GEMINI_MAX_OUTPUT_TOKENS: int = 65536
    # Transforming slides into pedagogically-structured content IS reasoning
    # work (block-type selection, elaboration, active-engagement design — see
    # prompts.py). -1 enables dynamic thinking: the model spends what each deck
    # needs. Setting this to 0 disables thinking and collapses output to flat
    # slide transcription.
    GEMINI_THINKING_BUDGET: int = -1
    # Hard cap on the single multimodal call. Without it, a stalled connection
    # hangs the detached pipeline forever (no error, perma-loading) because the
    # google-genai client has no default request timeout. Fail loud instead.
    GEMINI_REQUEST_TIMEOUT: float = 180.0

    # --- Planner (orchestrator-worker pipeline) ---
    # Runs on OpenAI Structured Outputs because Gemini's grammar compiler
    # can't handle StudyOutline's nested-array + literal-enum shape ("too
    # many states for serving"). gpt-4.1-mini is the cost/capability sweet
    # spot; bump to gpt-4.1 if outline quality slips.
    OPENAI_API_KEY: str = ""
    PLANNER_MODEL: str = "gpt-4.1-mini"
    PLANNER_TEMPERATURE: float = 0.0
    PLANNER_MAX_TOKENS: int = 8192
    # Per-request cap so a stalled provider can't hang the planner call.
    PLANNER_REQUEST_TIMEOUT: float = 120.0

    # --- Per-block workers (orchestrator-worker pipeline) ---
    # Defaults to OpenAI gpt-4o-mini. Set WORKER_BASE_URL to point at any
    # OpenAI-API-compatible provider (DeepSeek, vLLM, LiteLLM, …) and
    # WORKER_API_KEY to its key; ``WORKER_API_KEY`` empty falls back to
    # ``OPENAI_API_KEY``. 1500 tokens is comfortable headroom for the
    # largest block (worked_example with 2 subgoals x 3 steps); tighter
    # caps turn runaway emissions into fast-fail signals.
    WORKER_MODEL: str = "gpt-4o-mini"
    WORKER_BASE_URL: str | None = None
    WORKER_API_KEY: str = ""
    WORKER_TEMPERATURE: float = 0.0
    WORKER_MAX_TOKENS: int = 1500
    # Per-request cap so one stalled worker can't hang the whole fanout.
    WORKER_REQUEST_TIMEOUT: float = 60.0

    # --- Chat (per-study tutor) ---
    CHAT_MODEL: str = "gpt-4o-mini"
    CHAT_TEMPERATURE: float = 0.7


settings = Settings()
