"""Repository for PipelineStageRecord persistence."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.models.pipeline_stage import PipelineStageRecord


class PipelineStageRepository:
    """Data-access operations for pipeline_stages."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        run_id: str,
        stage_id: str,
        attempt_number: int = 1,
        status: str = "pending",
        message: str | None = None,
        started_at: datetime | None = None,
        execution_metadata: dict[str, Any] | None = None,
    ) -> PipelineStageRecord:
        """Create a pipeline stage record for a run attempt."""
        stage = PipelineStageRecord(
            run_id=run_id,
            stage_id=stage_id,
            attempt_number=attempt_number,
            status=status,
            message=message,
            started_at=started_at,
            execution_metadata=execution_metadata,
        )
        self.session.add(stage)
        await self.session.flush()
        return stage

    async def list_by_run(self, run_id: str) -> list[PipelineStageRecord]:
        """Return all stage records (including retries) for a run ordered chronologically."""
        stmt = (
            select(PipelineStageRecord)
            .where(PipelineStageRecord.run_id == run_id)
            .order_by(
                PipelineStageRecord.created_at.asc(),
                PipelineStageRecord.attempt_number.asc(),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_status(
        self,
        stage: PipelineStageRecord,
        *,
        status: str,
        message: str | None = None,
        error_details: str | None = None,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
        duration_ms: int | None = None,
    ) -> PipelineStageRecord:
        """Update stage status, timing, and diagnostics."""
        stage.status = status
        if message is not None:
            stage.message = message
        if error_details is not None:
            stage.error_details = error_details
        if started_at is not None:
            stage.started_at = started_at
        if completed_at is not None:
            stage.completed_at = completed_at
        if duration_ms is not None:
            stage.duration_ms = duration_ms
        await self.session.flush()
        return stage
