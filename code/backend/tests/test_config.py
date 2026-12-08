"""Tests for centralized configuration and database session lifecycle."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from codesentinel.config import Settings, get_settings


def test_default_settings_load() -> None:
    """Settings load cleanly with Phase 1 defaults."""
    s = Settings(_env_file=None)
    assert s.app_name == "CodeSentinel AI"
    assert s.app_version == "0.1.0"
    assert s.app_env == "development"
    assert s.port == 8000
    assert s.database_url.startswith("sqlite")
    assert s.cors_origins_list == ["http://localhost:5173", "http://localhost:5174"]
    assert s.is_development is True


def test_settings_validation_rejects_invalid_values() -> None:
    """Invalid log_level, app_env, port, or non-SQLite URL must raise ValidationError."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="VERBOSE")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="local")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, port=80)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql+asyncpg://user:pass@localhost/db")


def test_get_settings_cache() -> None:
    """get_settings returns a cached singleton."""
    get_settings.cache_clear()
    s1 = get_settings()
    s2 = get_settings()
    assert s1 is s2


@pytest.mark.asyncio
async def test_isolated_database_session_executes_query(isolated_db, tmp_path: Path) -> None:
    """Verify SQLAlchemy async session executes queries against the isolated DB."""
    async with isolated_db() as session:
        result = await session.execute(text("SELECT 1"))
        assert result.scalar_one() == 1
    assert (tmp_path / "test_codesentinel.db").exists()
