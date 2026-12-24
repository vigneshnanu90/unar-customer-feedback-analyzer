"""Environment-based configuration. Secrets only come from the environment or backend/.env (git-ignored)."""

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(
        default="postgresql+psycopg://unar:unar@localhost:5432/unar", alias="DATABASE_URL"
    )
    frontend_origin: str = Field(default="http://localhost:5173", alias="UNAR_FRONTEND_ORIGIN")
    cookie_secure: bool = Field(default=False, alias="UNAR_COOKIE_SECURE")
    retention_days: int = Field(default=30, alias="UNAR_RETENTION_DAYS")
    session_days: int = Field(default=30, alias="UNAR_SESSION_DAYS")
    inline_worker: bool = Field(default=False, alias="UNAR_INLINE_WORKER")
    worker_poll_seconds: float = Field(default=1.0, alias="UNAR_WORKER_POLL_SECONDS")
    samples_dir: Path = Field(default=BACKEND_DIR.parent / "samples", alias="UNAR_SAMPLES_DIR")
    demo_dataset: str = Field(default="unar-synthetic-200.csv", alias="UNAR_DEMO_DATASET")

    # Uploads
    max_upload_bytes: int = Field(default=2 * 1024 * 1024, alias="UNAR_MAX_UPLOAD_BYTES")
    max_upload_rows: int = Field(default=2000, alias="UNAR_MAX_UPLOAD_ROWS")

    # AI. Fixture is the default; a live provider needs its key, model, prices, a cost ceiling and explicit enablement.
    ai_provider: str = Field(default="fixture", alias="UNAR_AI_PROVIDER")  # fixture | openai | gemini
    live_ai_enabled: bool = Field(default=False, alias="UNAR_LIVE_AI_ENABLED")
    google_api_key: SecretStr | None = Field(default=None, alias="GOOGLE_API_KEY")
    gemini_model: str = Field(default="", alias="UNAR_GEMINI_MODEL")
    gemini_region: str = Field(default="", alias="UNAR_GEMINI_REGION")
    openai_api_key: SecretStr | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="UNAR_OPENAI_MODEL")  # default live model
    # Optional: e.g. a data-residency endpoint for your OpenAI project. Blank uses the SDK default.
    openai_base_url: str = Field(default="", alias="UNAR_OPENAI_BASE_URL")
    # Owner-supplied list prices for the chosen model (USD per million tokens), used by the per-call cost ceiling.
    ai_input_usd_per_mtok: float = Field(default=0.0, alias="UNAR_AI_INPUT_USD_PER_MTOK")
    ai_output_usd_per_mtok: float = Field(default=0.0, alias="UNAR_AI_OUTPUT_USD_PER_MTOK")
    ai_max_output_tokens: int = Field(default=800, alias="UNAR_AI_MAX_OUTPUT_TOKENS")
    # Blank omits temperature (some reasoning models reject it); default 0 for repeatable labels.
    ai_temperature: str = Field(default="0", alias="UNAR_AI_TEMPERATURE")
    ai_batch_size: int = Field(default=20, alias="UNAR_AI_BATCH_SIZE")
    ai_max_concurrency: int = Field(default=5, alias="UNAR_AI_MAX_CONCURRENCY")
    ai_timeout_seconds: float = Field(default=30.0, alias="UNAR_AI_TIMEOUT_SECONDS")
    ai_max_retries: int = Field(default=2, alias="UNAR_AI_MAX_RETRIES")
    ai_backoff_seconds: float = Field(default=1.0, alias="UNAR_AI_BACKOFF_SECONDS")
    ai_max_cost_usd: float = Field(default=0.05, alias="UNAR_AI_MAX_COST_USD")
    # Ceiling for one whole weekly-insights job: every chunk, each with all its allowed attempts (worst case).
    ai_max_report_cost_usd: float = Field(default=0.25, alias="UNAR_AI_MAX_REPORT_COST_USD")
    # Ceiling for one whole live run: an analysis of an upload (every review, each with all its allowed attempts,
    # checked before the job is created) and the live evaluation (every request it reserves, retries included).
    ai_max_run_cost_usd: float = Field(default=1.0, alias="UNAR_AI_MAX_RUN_COST_USD")
    lease_seconds: int = Field(default=120, alias="UNAR_LEASE_SECONDS")

    # Email. Disabled by default: nothing is ever sent until an operator chooses a provider. `capture` writes each
    # message to UNAR_EMAIL_CAPTURE_DIR instead of sending it (local preview); `smtp` sends through your server.
    email_provider: str = Field(default="disabled", alias="UNAR_EMAIL_PROVIDER")  # disabled | capture | smtp
    email_from: str = Field(default="", alias="UNAR_EMAIL_FROM")
    email_capture_dir: Path = Field(default=BACKEND_DIR.parent / ".runs" / "mail", alias="UNAR_EMAIL_CAPTURE_DIR")
    smtp_host: str = Field(default="", alias="UNAR_SMTP_HOST")
    smtp_port: int = Field(default=587, alias="UNAR_SMTP_PORT")
    smtp_username: str = Field(default="", alias="UNAR_SMTP_USERNAME")
    smtp_password: SecretStr | None = Field(default=None, alias="UNAR_SMTP_PASSWORD")
    smtp_security: str = Field(default="starttls", alias="UNAR_SMTP_SECURITY")  # starttls | ssl
    smtp_timeout_seconds: float = Field(default=15.0, alias="UNAR_SMTP_TIMEOUT_SECONDS")
    # Second switch for automatic weekly sends (on top of each workspace's own schedule, which is off by default).
    scheduled_email_enabled: bool = Field(default=False, alias="UNAR_SCHEDULED_EMAIL_ENABLED")
    # Abuse limits per workspace and per recipient address.
    email_verification_per_hour: int = Field(default=3, alias="UNAR_EMAIL_VERIFICATION_PER_HOUR")
    email_manual_per_day: int = Field(default=5, alias="UNAR_EMAIL_MANUAL_PER_DAY")
    email_recipient_per_day: int = Field(default=10, alias="UNAR_EMAIL_RECIPIENT_PER_DAY")
    public_app_url: str = Field(default="", alias="UNAR_PUBLIC_APP_URL")  # links in emails; blank: frontend origin

    @field_validator("*", mode="before")
    @classmethod
    def _blank_means_default(cls, value: Any, info: Any) -> Any:
        """A key left blank in .env (as in .env.example) uses the field's default instead of failing to parse."""
        if isinstance(value, str) and not value.strip():
            field = cls.model_fields[info.field_name]
            if field.annotation in (int, float, bool):
                return field.default
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
