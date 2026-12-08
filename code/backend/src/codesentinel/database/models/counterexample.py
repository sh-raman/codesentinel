"""ORM model for failing property-based test counterexamples."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from codesentinel.database.base import Base, new_uuid, utc_now

if TYPE_CHECKING:
    from codesentinel.database.models.discovered_defect import DiscoveredDefectRecord
    from codesentinel.database.models.semantic_property import SemanticPropertyRecord
    from codesentinel.database.models.test_execution import TestExecutionRecord
    from codesentinel.database.models.verification_run import VerificationRun


class CounterexampleRecord(Base):
    """Stores failing inputs safely serialized as JSON (never pickle)."""

    __tablename__ = "counterexamples"
    __table_args__ = (
        Index("ix_counterexamples_run_id", "run_id"),
        Index("ix_counterexamples_property_id", "property_id"),
        Index("ix_counterexamples_test_execution_id", "test_execution_id"),
        Index("ix_counterexamples_defect_id", "defect_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("verification_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    property_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("semantic_properties.id", ondelete="RESTRICT"),
        nullable=False,
    )
    test_execution_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("test_executions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    defect_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("discovered_defects.id", ondelete="RESTRICT"),
        nullable=True,
    )
    serialized_input: Mapped[dict[str, Any] | list[Any]] = mapped_column(JSON, nullable=False)
    expected_behavior: Mapped[str | None] = mapped_column(Text, nullable=True)
    actual_behavior: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_explanation: Mapped[str] = mapped_column(Text, nullable=False)
    reproduction_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    verification_run: Mapped[VerificationRun] = relationship(
        back_populates="counterexamples",
        lazy="select",
    )
    semantic_property: Mapped[SemanticPropertyRecord] = relationship(
        back_populates="counterexamples",
        lazy="select",
    )
    test_execution: Mapped[TestExecutionRecord] = relationship(
        back_populates="counterexamples",
        lazy="select",
    )
    defect: Mapped[DiscoveredDefectRecord | None] = relationship(
        back_populates="counterexamples",
        lazy="select",
    )
