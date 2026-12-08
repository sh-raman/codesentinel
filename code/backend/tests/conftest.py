"""
Shared pytest fixtures for CodeSentinel AI backend tests.

All tests use an isolated temporary SQLite database created under pytest's
`tmp_path` so the developer's local `./data/codesentinel.db` is never modified.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from codesentinel.database import models  # noqa: F401
from codesentinel.database.base import Base
from codesentinel.main import create_app


@pytest.fixture
async def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Create an isolated temporary SQLite engine and session factory for a test."""
    db_file = tmp_path / "test_codesentinel.db"
    test_url = f"sqlite+aiosqlite:///{db_file}"

    test_engine = create_async_engine(
        test_url,
        echo=False,
        pool_pre_ping=True,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(test_engine.sync_engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    test_session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Patch the session module to use the isolated engine and session factory.
    import codesentinel.database.session as session_module

    monkeypatch.setattr(session_module, "engine", test_engine)
    monkeypatch.setattr(session_module, "AsyncSessionLocal", test_session_factory)

    yield test_session_factory

    await test_engine.dispose()


@pytest.fixture
async def client(isolated_db) -> AsyncIterator[AsyncClient]:
    """Provide an HTTPX AsyncClient wired to a fresh FastAPI app using the isolated DB."""
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
