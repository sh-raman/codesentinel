"""Repository for VerificationRun persistence and querying."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from codesentinel.database.base import utc_now
from codesentinel.database.models.semantic_property import SemanticPropertyRecord
from codesentinel.database.models.verification_run import VerificationRun


class VerificationRunRepository:
    """Data-access operations for verification_runs."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        project_name: str,
        source_program_id: str,
        language: str = "python",
        status: str = "pending",
        current_stage: str | None = "submission",
        submitted_at: datetime | None = None,
        execution_metadata: dict[str, Any] | None = None,
    ) -> VerificationRun:
        """Create a new VerificationRun and flush without committing."""
        run = VerificationRun(
            project_name=project_name,
            source_program_id=source_program_id,
            language=language,
            status=status,
            current_stage=current_stage,
            submitted_at=submitted_at or utc_now(),
            execution_metadata=execution_metadata,
        )
        self.session.add(run)
        await self.session.flush()
        return run

    async def get_by_id(
        self, run_id: str, *, include_deleted: bool = False
    ) -> VerificationRun | None:
        """Retrieve run metadata by ID without loading large source/counterexample blobs."""
        stmt = select(VerificationRun).where(VerificationRun.id == run_id)
        if not include_deleted:
            stmt = stmt.where(VerificationRun.is_deleted.is_(False))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_with_full_evidence(self, run_id: str) -> VerificationRun | None:
        """Retrieve a VerificationRun with all related evidence eagerly loaded."""
        stmt = (
            select(VerificationRun)
            .where(VerificationRun.id == run_id, VerificationRun.is_deleted.is_(False))
            .options(
                selectinload(VerificationRun.source_program),
                selectinload(VerificationRun.stages),
                selectinload(VerificationRun.properties).selectinload(
                    SemanticPropertyRecord.validations
                ),
                selectinload(VerificationRun.test_executions),
                selectinload(VerificationRun.defects),
                selectinload(VerificationRun.counterexamples),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_runs(
        self,
        *,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[VerificationRun]:
        """List non-deleted verification runs with pagination and optional status filter."""
        bounded_limit = max(1, min(limit, 100))
        bounded_offset = max(0, offset)
        stmt = (
            select(VerificationRun)
            .where(VerificationRun.is_deleted.is_(False))
            .order_by(VerificationRun.submitted_at.desc())
            .limit(bounded_limit)
            .offset(bounded_offset)
        )
        if status is not None:
            stmt = stmt.where(VerificationRun.status == status)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_status(
        self,
        run: VerificationRun,
        *,
        status: str,
        current_stage: str | None = None,
        ast_summary_json: dict[str, Any] | None = None,
        error_message: str | None = None,
        completed_at: datetime | None = None,
    ) -> VerificationRun:
        """Update permitted run lifecycle fields and flush."""
        run.status = status
        if current_stage is not None:
            run.current_stage = current_stage
        if ast_summary_json is not None:
            run.ast_summary_json = ast_summary_json
        if error_message is not None:
            run.error_message = error_message
        if completed_at is not None:
            run.completed_at = completed_at
        await self.session.flush()
        return run

    async def soft_delete(self, run: VerificationRun) -> VerificationRun:
        """Mark a verification run as soft-deleted without destroying evidence."""
        run.is_deleted = True
        await self.session.flush()
        return run
