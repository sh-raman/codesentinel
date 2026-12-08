"""ORM model for potential software defects discovered during verification."""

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
    from codesentinel.database.models.semantic_property import SemanticPropertyRecord
    from codesentinel.database.models.test_execution import TestExecutionRecord
    from codesentinel.database.models.verification_run import VerificationRun


class DiscoveredDefectRecord(Base):
    """Records a potential defect linked to its property and test execution."""

    __tablename__ = "discovered_defects"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="valid_defect_severity",
        ),
        CheckConstraint(
            "resolution_status IN ('open', 'confirmed', 'false_positive', 'resolved')",
            name="valid_resolution_status",
        ),
        Index("ix_discovered_defects_run_id", "run_id"),
        Index("ix_discovered_defects_property_id", "property_id"),
        Index("ix_discovered_defects_test_execution_id", "test_execution_id"),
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
    test_execution_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("test_executions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    defect_category: Mapped[str] = mapped_column(String(100), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    resolution_status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    source_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    diagnostic_info: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    verification_run: Mapped[VerificationRun] = relationship(
        back_populates="defects",
        lazy="select",
    )
    semantic_property: Mapped[SemanticPropertyRecord | None] = relationship(
        back_populates="defects",
        lazy="select",
    )
    test_execution: Mapped[TestExecutionRecord | None] = relationship(
        back_populates="defects",
        lazy="select",
    )
    counterexamples: Mapped[list[CounterexampleRecord]] = relationship(
        back_populates="defect",
        lazy="select",
    )
