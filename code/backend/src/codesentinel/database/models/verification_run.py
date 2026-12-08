"""ORM model for top-level verification runs."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from codesentinel.database.base import Base, new_uuid, utc_now

if TYPE_CHECKING:
    from codesentinel.database.models.counterexample import CounterexampleRecord
    from codesentinel.database.models.discovered_defect import DiscoveredDefectRecord
    from codesentinel.database.models.pipeline_stage import PipelineStageRecord
    from codesentinel.database.models.semantic_property import SemanticPropertyRecord
    from codesentinel.database.models.source_program import SourceProgram
    from codesentinel.database.models.test_execution import TestExecutionRecord


class VerificationRun(Base):
    """Central parent entity representing one complete verification request."""

    __tablename__ = "verification_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'passed', 'failed', 'error')",
            name="valid_run_status",
        ),
        CheckConstraint("language = 'python'", name="valid_language"),
        Index("ix_verification_runs_status", "status"),
        Index("ix_verification_runs_submitted_at", "submitted_at"),
        Index("ix_verification_runs_source_program_id", "source_program_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    project_name: Mapped[str] = mapped_column(String(200), nullable=False)
    language: Mapped[str] = mapped_column(String(32), nullable=False, default="python")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    current_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_program_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("source_programs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ast_summary_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    source_program: Mapped[SourceProgram] = relationship(
        back_populates="verification_runs",
        lazy="select",
    )
    stages: Mapped[list[PipelineStageRecord]] = relationship(
        back_populates="verification_run",
        lazy="select",
        order_by="PipelineStageRecord.created_at",
    )
    properties: Mapped[list[SemanticPropertyRecord]] = relationship(
        back_populates="verification_run",
        lazy="select",
        order_by="SemanticPropertyRecord.created_at",
    )
    test_executions: Mapped[list[TestExecutionRecord]] = relationship(
        back_populates="verification_run",
        lazy="select",
        order_by="TestExecutionRecord.executed_at",
    )
    defects: Mapped[list[DiscoveredDefectRecord]] = relationship(
        back_populates="verification_run",
        lazy="select",
        order_by="DiscoveredDefectRecord.discovered_at",
    )
    counterexamples: Mapped[list[CounterexampleRecord]] = relationship(
        back_populates="verification_run",
        lazy="select",
        order_by="CounterexampleRecord.discovered_at",
    )
