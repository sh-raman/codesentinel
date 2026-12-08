"""Tests for Alembic schema migration upgrade, downgrade, and re-upgrade."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_TABLES = {
    "source_programs",
    "verification_runs",
    "pipeline_stages",
    "semantic_properties",
    "property_validations",
    "test_executions",
    "discovered_defects",
    "counterexamples",
}


def _make_alembic_config(db_path: Path) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    return cfg


def test_alembic_upgrade_downgrade_reupgrade(tmp_path: Path, monkeypatch) -> None:
    """Verify full Alembic migration lifecycle on a disposable SQLite database."""
    db_path = tmp_path / "migration_test.db"
    async_url = f"sqlite+aiosqlite:///{db_path}"

    # Point settings.database_url to the disposable DB so migrations/env.py uses it.
    from codesentinel.config import settings

    monkeypatch.setattr(settings, "database_url", async_url)
    cfg = _make_alembic_config(db_path)

    # 1. Upgrade to head
    command.upgrade(cfg, "head")
    with sqlite3.connect(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert EXPECTED_TABLES.issubset(tables)

    # 2. Downgrade to base
    command.downgrade(cfg, "base")
    with sqlite3.connect(db_path) as conn:
        tables_after_downgrade = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert EXPECTED_TABLES.isdisjoint(tables_after_downgrade)

    # 3. Re-upgrade to head
    command.upgrade(cfg, "head")
    with sqlite3.connect(db_path) as conn:
        tables_reupgraded = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert EXPECTED_TABLES.issubset(tables_reupgraded)
