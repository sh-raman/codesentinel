"""
CodeSentinel AI — Centralized configuration.

All environment variables are read here through pydantic-settings.
Values are validated at application startup; a misconfigured environment
causes an immediate startup failure with a clear error message rather than
a silent runtime defect.

Usage:
    from codesentinel.config import settings
    db_url = settings.database_url
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application-wide configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ───────────────────────────────────────────────────────────
    app_name: str = "CodeSentinel AI"
    app_version: str = "0.1.0"
    app_env: str = "development"
    debug: bool = False

    # ── Server ────────────────────────────────────────────────────────────────
    host: str = "0.0.0.0"  # noqa: S104  # Required for Docker; override via HOST env var
    port: int = 8000

    # ── Database ──────────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./data/codesentinel.db"

    # ── CORS ──────────────────────────────────────────────────────────────────
    cors_origins: str = "http://localhost:5173,http://localhost:5174"

    # ── Logging ───────────────────────────────────────────────────────────────
    log_level: str = "INFO"

    # ── Static Analysis Limits ────────────────────────────────────────────────
    # 50,000 chars (~1,250 lines) bounds memory/CPU for ast.parse and tokenize
    # while remaining generous for academic single-file Python programs.
    max_source_length: int = 50_000

    # ── LLM Provider Configuration (Phase 4) ──────────────────────────────────
    llm_provider: str = "gemini"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 2
    llm_max_output_tokens: int = 4096
    llm_max_context_chars: int = 12_000
    llm_max_functions_per_request: int = 5
    llm_max_properties_per_function: int = 8

    # ── Isolated Execution Worker & Hypothesis Limits (Phase 6) ───────────────
    worker_image: str = "codesentinel-worker:phase6"
    worker_timeout_seconds: int = 15
    worker_memory_limit: str = "256m"
    worker_cpu_limit: str = "0.5"
    worker_pids_limit: int = 32
    worker_max_output_bytes: int = 32_768
    worker_max_concurrent: int = 2
    hypothesis_default_max_examples: int = 50
    hypothesis_max_examples_cap: int = 200
    hypothesis_default_deadline_ms: int = 500
    mutation_max_executions: int = 5

    # ── Computed properties ───────────────────────────────────────────────────
    @property
    def cors_origins_list(self) -> list[str]:
        """Return CORS origins as a parsed list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() == "development"

    # ── Validators ────────────────────────────────────────────────────────────
    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in allowed:
            msg = f"log_level must be one of {allowed}, got '{v}'"
            raise ValueError(msg)
        return upper

    @field_validator("app_env")
    @classmethod
    def validate_app_env(cls, v: str) -> str:
        allowed = {"development", "staging", "production"}
        lower = v.lower()
        if lower not in allowed:
            msg = f"app_env must be one of {allowed}, got '{v}'"
            raise ValueError(msg)
        return lower

    @field_validator("port")
    @classmethod
    def validate_port(cls, v: int) -> int:
        if not (1024 <= v <= 65535):
            msg = f"port must be between 1024 and 65535, got {v}"
            raise ValueError(msg)
        return v

    @field_validator("llm_timeout_seconds")
    @classmethod
    def validate_llm_timeout(cls, v: float) -> float:
        if v <= 0 or v > 300:
            msg = f"llm_timeout_seconds must be in (0, 300], got {v}"
            raise ValueError(msg)
        return v

    @field_validator("llm_max_retries")
    @classmethod
    def validate_llm_retries(cls, v: int) -> int:
        if v < 0 or v > 5:
            msg = f"llm_max_retries must be between 0 and 5, got {v}"
            raise ValueError(msg)
        return v

    @model_validator(mode="after")
    def validate_database_url(self) -> Settings:
        """Ensure only SQLite is used in Phase 1."""
        if not self.database_url.startswith("sqlite"):
            msg = "Phase 1 only supports SQLite. PostgreSQL support is planned for a future phase."
            raise ValueError(msg)
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the cached Settings singleton.

    Using lru_cache ensures the .env file is read exactly once at startup.
    In tests, call get_settings.cache_clear() to reload settings.
    """
    return Settings()


# Module-level singleton for convenience imports.
settings = get_settings()
