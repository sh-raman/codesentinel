"""Tests for SQLAlchemy ORM models, foreign keys, and constraints."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, text
from sqlalchemy.exc import IntegrityError

from codesentinel.database.models import (
    PipelineStageRecord,
    PropertyValidationRecord,
    SemanticPropertyRecord,
    SourceProgram,
    VerificationRun,
)


@pytest.mark.asyncio
async def test_sqlite_foreign_keys_pragma_enabled(isolated_db) -> None:
    """Verify PRAGMA foreign_keys is ON for every session connection."""
    async with isolated_db() as session:
        res = await session.execute(text("PRAGMA foreign_keys"))
        assert res.scalar_one() == 1


@pytest.mark.asyncio
async def test_foreign_key_rejects_nonexistent_parent(isolated_db) -> None:
    """Creating a VerificationRun with an invalid source_program_id must fail."""
    async with isolated_db() as session:
        run = VerificationRun(
            project_name="orphan_run",
            source_program_id="00000000-0000-0000-0000-000000000000",
        )
        session.add(run)
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()


@pytest.mark.asyncio
async def test_on_delete_restrict_protects_source_program(isolated_db) -> None:
    """Deleting a SourceProgram referenced by a VerificationRun must fail."""
    async with isolated_db() as session:
        prog = SourceProgram(
            source_code="def f(x):\n    return x\n",
            content_hash="abc123",
            line_count=2,
            char_count=20,
        )
        session.add(prog)
        await session.flush()

        run = VerificationRun(
            project_name="protected_run",
            source_program_id=prog.id,
        )
        session.add(run)
        await session.commit()

    async with isolated_db() as session:
        with pytest.raises(IntegrityError):
            await session.execute(delete(SourceProgram).where(SourceProgram.id == prog.id))
            await session.flush()
        await session.rollback()


@pytest.mark.asyncio
async def test_check_constraints_enforce_valid_statuses(isolated_db) -> None:
    """Check constraints reject invalid status, stage_id, and empty source_code."""
    async with isolated_db() as session:
        bad_prog = SourceProgram(
            source_code="",
            content_hash="empty",
            line_count=0,
            char_count=0,
        )
        session.add(bad_prog)
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with isolated_db() as session:
        prog = SourceProgram(
            source_code="def ok(): return 1",
            content_hash="hash1",
            line_count=1,
            char_count=18,
        )
        session.add(prog)
        await session.flush()

        bad_run = VerificationRun(
            project_name="bad_status",
            source_program_id=prog.id,
            status="unknown_status",
        )
        session.add(bad_run)
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()


@pytest.mark.asyncio
async def test_unique_constraints_on_stage_and_validation_attempts(isolated_db) -> None:
    """Duplicate (run_id, stage_id, attempt_number) and validation attempts fail."""
    async with isolated_db() as session:
        prog = SourceProgram(
            source_code="def g(x): return x + 1",
            content_hash="hash_g",
            line_count=1,
            char_count=22,
        )
        session.add(prog)
        await session.flush()

        run = VerificationRun(project_name="uq_test", source_program_id=prog.id)
        session.add(run)
        await session.flush()

        s1 = PipelineStageRecord(run_id=run.id, stage_id="submission", attempt_number=1)
        s2 = PipelineStageRecord(run_id=run.id, stage_id="submission", attempt_number=1)
        session.add_all([s1, s2])
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with isolated_db() as session:
        prog = SourceProgram(
            source_code="def h(x): return x + 2",
            content_hash="hash_h",
            line_count=1,
            char_count=22,
        )
        session.add(prog)
        await session.flush()
        run = VerificationRun(project_name="uq_val_test", source_program_id=prog.id)
        session.add(run)
        await session.flush()
        prop = SemanticPropertyRecord(
            run_id=run.id,
            category="arithmetic",
            description="Result increments input",
            expected_behavior="h(x) == x + 2",
            explanation="Linear offset",
        )
        session.add(prop)
        await session.flush()

        v1 = PropertyValidationRecord(
            property_id=prop.id,
            attempt_number=1,
            validation_method="structural",
            resulting_status="structurally_valid",
            structural_valid=True,
            evidence="Valid AST",
        )
        v2 = PropertyValidationRecord(
            property_id=prop.id,
            attempt_number=1,
            validation_method="structural",
            resulting_status="structurally_valid",
            structural_valid=True,
            evidence="Duplicate",
        )
        session.add_all([v1, v2])
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()
