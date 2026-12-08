"""ORM model for property-based test execution evidence."""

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from codesentinel.database.base import Base, new_uuid, utc_now

if TYPE_CHECKING:
    from codesentinel.database.models.counterexample import CounterexampleRecord
    from codesentinel.database.models.discovered_defect import DiscoveredDefectRecord
    from codesentinel.database.models.semantic_property import SemanticPropertyRecord
    from codesentinel.database.models.verification_run import VerificationRun


class TestExecutionRecord(Base):
    """Records experimental property-based testing outcomes (not formal proof)."""

    __tablename__ = "test_executions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'passed', 'failed', 'error')",
            name="valid_execution_status",
        ),
        CheckConstraint("examples_executed >= 0", name="non_negative_examples_executed"),
        CheckConstraint("examples_passed >= 0", name="non_negative_examples_passed"),
        CheckConstraint("examples_failed >= 0", name="non_negative_examples_failed"),
        CheckConstraint("examples_skipped >= 0", name="non_negative_examples_skipped"),
        CheckConstraint("execution_errors >= 0", name="non_negative_execution_errors"),
        Index("ix_test_executions_run_id", "run_id"),
        Index("ix_test_executions_property_id", "property_id"),
        Index("ix_test_executions_executed_at", "executed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("verification_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    property_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("semantic_properties.id", ondelete="RESTRICT"),
        nullable=True,
    )
    framework: Mapped[str] = mapped_column(String(64), nullable=False, default="hypothesis")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    examples_executed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    examples_passed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    examples_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    examples_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    execution_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failure_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    executed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    verification_run: Mapped[VerificationRun] = relationship(
        back_populates="test_executions",
        lazy="select",
    )
    semantic_property: Mapped[SemanticPropertyRecord | None] = relationship(
        back_populates="test_executions",
        lazy="select",
    )
    defects: Mapped[list[DiscoveredDefectRecord]] = relationship(
        back_populates="test_execution",
        lazy="select",
    )
    counterexamples: Mapped[list[CounterexampleRecord]] = relationship(
        back_populates="test_execution",
        lazy="select",
    )
