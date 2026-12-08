"""
Database session factory and connectivity helpers.

Design decisions:
- Uses SQLAlchemy 2.x async engine with aiosqlite for non-blocking I/O.
- Session lifecycle is managed per-request via a FastAPI dependency.
- The database directory is created automatically if it does not exist.
- Phase 1: SQLite only. Future phases may swap in a PostgreSQL URL without
  changing this module's public interface.

Async vs sync:
  SQLite + aiosqlite is used so that the FastAPI event loop is never blocked
  by disk I/O during database queries. For a research prototype this is
  the correct tradeoff between simplicity and correctness.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from pathlib import Path

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from codesentinel.config import settings

logger = logging.getLogger(__name__)

# ── Engine creation ───────────────────────────────────────────────────────────


def _ensure_data_directory() -> None:
    """Create the SQLite data directory if it does not exist."""
    # Extract file path from URL, e.g. sqlite+aiosqlite:///./data/codesentinel.db
    url = settings.database_url
    if ":///" in url:
        db_path_str = url.split("///", 1)[1]
        db_path = Path(db_path_str)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        logger.debug("Database directory ensured: %s", db_path.parent)


_ensure_data_directory()

engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,  # Log SQL statements only in debug mode
    pool_pre_ping=True,  # Verify connections before use
    connect_args={"check_same_thread": False},  # Required for SQLite
)


@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    """Enforce foreign-key constraints on every SQLite connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,  # Avoid lazy-load after commit in async context
    autocommit=False,
    autoflush=False,
)


# ── Database initialisation ───────────────────────────────────────────────────


async def init_db() -> None:
    """Create all tables registered against Base.metadata.

    This is used at startup to ensure the schema exists.
    In production workflows, prefer Alembic migrations instead.
    For Phase 1, the schema is minimal so this is acceptable.
    """
    # Import models so they register against Base.metadata before create_all.
    from codesentinel.database import models  # noqa: F401
    from codesentinel.database.base import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# ── Session dependency ────────────────────────────────────────────────────────


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency that provides a database session per request.

    Usage in a route:
        @router.get("/example")
        async def example(db: AsyncSession = Depends(get_db_session)):
            ...

    The session is closed automatically after the request completes,
    including on exceptions.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# ── Connectivity probe ────────────────────────────────────────────────────────


async def check_database_connectivity() -> bool:
    """Return True if the database is reachable, False otherwise.

    Used by the versioned health endpoint. Never raises — always returns bool.
    """
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        logger.exception("Database connectivity check failed.")
        return False
