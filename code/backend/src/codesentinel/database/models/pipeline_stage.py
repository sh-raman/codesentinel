"""ORM model for individual pipeline stage execution records."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from codesentinel.database.base import Base, new_uuid, utc_now

if TYPE_CHECKING:
    from codesentinel.database.models.verification_run import VerificationRun


class PipelineStageRecord(Base):
    """Tracks execution status, timing, and retry attempts for each workflow stage."""

    __tablename__ = "pipeline_stages"
    __table_args__ = (
        CheckConstraint(
            "stage_id IN ('submission', 'syntax_validation', 'ast_analysis', "
            "'property_generation', 'property_validation', 'property_testing', "
            "'report_generation')",
            name="valid_stage_id",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'skipped')",
            name="valid_stage_status",
        ),
        CheckConstraint("attempt_number >= 1", name="positive_attempt_number"),
        UniqueConstraint(
            "run_id",
            "stage_id",
            "attempt_number",
            name="uq_pipeline_stages_run_stage_attempt",
        ),
        Index("ix_pipeline_stages_run_id", "run_id"),
        Index("ix_pipeline_stages_stage_id", "stage_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("verification_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    stage_id: Mapped[str] = mapped_column(String(64), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    verification_run: Mapped[VerificationRun] = relationship(
        back_populates="stages",
        lazy="select",
    )
