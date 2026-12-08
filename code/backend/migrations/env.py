"""
Alembic migration environment — CodeSentinel AI.

Configured for:
- Async SQLAlchemy engine (aiosqlite)
- Autogenerate support (discovers models via Base.metadata)
- Database URL loaded from application settings (never hardcoded)

Usage:
    uv run alembic revision --autogenerate -m "description"
    uv run alembic upgrade head
    uv run alembic downgrade -1
    uv run alembic history

Important: Import all ORM model modules before running autogenerate so that
their tables are registered against Base.metadata and Alembic can detect them.
"""

from __future__ import annotations

import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

# ── Ensure src/ is importable ─────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

# ── Application imports ───────────────────────────────────────────────────────
from codesentinel.config import settings
from codesentinel.database import models  # noqa: F401  — registers all models
from codesentinel.database.base import Base

# ── Alembic config ────────────────────────────────────────────────────────────
config = context.config

# Override the sqlalchemy.url in alembic.ini with the value from settings.
# Convert aiosqlite URL to synchronous form for the sync migration runner,
# then use the async form for the async runner below.
_SYNC_URL = settings.database_url.replace("sqlite+aiosqlite", "sqlite")
config.set_main_option("sqlalchemy.url", _SYNC_URL)

# Apply logging configuration from alembic.ini.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Target metadata for autogenerate.
target_metadata = Base.metadata


# ── Offline migrations (emit SQL to stdout/file) ──────────────────────────────


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    Generates SQL scripts without connecting to the database.
    Useful for auditing, production review, or environments without DB access.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# ── Online migrations (connect and apply) ─────────────────────────────────────


def do_run_migrations(connection):
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations using the async engine."""
    connectable = async_engine_from_config(
        {
            "sqlalchemy.url": settings.database_url,
            "sqlalchemy.poolclass": pool.NullPool,
        },
        prefix="sqlalchemy.",
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode against the live database."""
    asyncio.run(run_async_migrations())


# ── Entry point ───────────────────────────────────────────────────────────────
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
