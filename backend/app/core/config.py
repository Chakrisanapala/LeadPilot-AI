"""Environment-backed application configuration.

Loads `backend/.env` deterministically regardless of working directory.
Never exposes API keys or secrets in reprs or API payloads.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_ENV_FILE = BACKEND_DIR / ".env"

# Reference pricing (USD per 1M tokens) — verify against official provider pricing.
# Marked as configurable defaults because pricing changes over time.
KNOWN_MODEL_PRICING_USD_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.6-flash": (0.75, 3.75),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-helium": (0.0, 0.0),  # Free tier; set overrides if billed.
}


class Settings(BaseSettings):
    """Central settings for LeadPilot AI."""

    model_config = SettingsConfigDict(
        env_file=str(DEFAULT_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "LeadPilot AI"
    app_env: Literal["development", "testing", "staging", "production"] = "development"
    app_debug: bool = False
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Security / Demo mode
    admin_api_key: SecretStr = Field(default=SecretStr(""))
    demo_mode: bool = True
    allow_live_eval_endpoint: bool = False
    max_payload_bytes: int = 65536

    # Database
    database_url: str = "sqlite:///./data/leadpilot.db"

    # LLM configuration
    llm_provider: Literal["gemini", "mock"] = "gemini"
    gemini_api_key: SecretStr = Field(default=SecretStr(""))
    gemini_model: str = ""
    llm_temperature: float = 0.0
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 2
    llm_max_repair_attempts: int = 2
    llm_cache_enabled: bool = True
    llm_cache_path: str = "./data/llm_cache.sqlite"
    llm_min_interval_seconds: float = 4.5
    llm_input_cost_per_1m_usd: float | None = None
    llm_output_cost_per_1m_usd: float | None = None
    active_prompt_version: Literal["v1", "v2"] = "v2"

    # Scoring & confidence assumptions
    score_hot_threshold: int = 75
    score_warm_threshold: int = 45
    confidence_low_threshold: float = 0.65

    # Follow-up & rate limits
    max_proactive_followups_per_7_days: int = 3
    min_followup_interval_hours: int = 24
    max_clarification_questions: int = 2
    clarification_timeout_hours: int = 24

    # Adapters
    delivery_adapter: Literal["simulated"] = "simulated"
    calendar_adapter: Literal["simulated", "google_calendar"] = "simulated"
    default_timezone: str = "Asia/Kolkata"
    google_calendar_credentials_path: str = ""
    google_calendar_id: str = "primary"

    # Optional observability
    langfuse_enabled: bool = False
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = Field(default=SecretStr(""))
    langfuse_host: str = "https://cloud.langfuse.com"
    langchain_tracing_v2: bool = False
    langchain_api_key: SecretStr = Field(default=SecretStr(""))
    langchain_project: str = "leadpilot-ai"

    # Paths
    prompts_dir: Path = REPO_ROOT / "prompts"
    evaluation_dir: Path = REPO_ROOT / "evaluation"
    sample_payloads_dir: Path = REPO_ROOT / "sample_payloads"

    @field_validator("llm_input_cost_per_1m_usd", "llm_output_cost_per_1m_usd", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if value == "" or value is None:
            return None
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key.get_secret_value().strip())

    @property
    def has_admin_key(self) -> bool:
        return bool(self.admin_api_key.get_secret_value().strip())

    @property
    def effective_llm_provider(self) -> Literal["gemini", "mock"]:
        """Returns active runtime provider without crashing if API key is unset."""
        if self.llm_provider == "gemini" and self.has_gemini_key and self.gemini_model.strip():
            return "gemini"
        return "mock"

    @property
    def provider_fallback_reason(self) -> str | None:
        if self.llm_provider == "mock":
            return "Configured explicitly as offline mock provider (LLM_PROVIDER=mock)."
        if not self.has_gemini_key:
            return (
                "GEMINI_API_KEY is empty in backend/.env. Running clearly labelled "
                "OFFLINE SIMULATION mode. Add your key and run scripts/test_gemini_connection.py."
            )
        if not self.gemini_model.strip():
            return (
                "GEMINI_MODEL is empty in backend/.env. Run scripts/test_gemini_connection.py "
                "to select a supported Flash model available to your key."
            )
        return None

    @property
    def resolved_database_url(self) -> str:
        """Resolves relative SQLite paths relative to `backend/`."""
        url = self.database_url
        if url.startswith("sqlite:///./"):
            rel = url[len("sqlite:///./") :]
            target = (BACKEND_DIR / rel).resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{target.as_posix()}"
        return url

    @property
    def resolved_cache_path(self) -> Path:
        raw = Path(self.llm_cache_path)
        if not raw.is_absolute():
            raw = (BACKEND_DIR / raw).resolve()
        raw.parent.mkdir(parents=True, exist_ok=True)
        return raw

    def get_model_cost_rates(self, model_name: str | None = None) -> tuple[float | None, float | None]:
        """Returns (input_usd_per_1m, output_usd_per_1m) if verifiable, else (None, None)."""
        if self.llm_input_cost_per_1m_usd is not None and self.llm_output_cost_per_1m_usd is not None:
            return (self.llm_input_cost_per_1m_usd, self.llm_output_cost_per_1m_usd)
        key = (model_name or self.gemini_model or "").strip().lower()
        return KNOWN_MODEL_PRICING_USD_PER_1M.get(key, (None, None))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """Used by tests and config reloads."""
    get_settings.cache_clear()
