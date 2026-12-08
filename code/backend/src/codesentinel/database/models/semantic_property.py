"""ORM model for LLM-generated candidate semantic properties."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from codesentinel.database.base import Base, new_uuid, utc_now

if TYPE_CHECKING:
    from codesentinel.database.models.counterexample import CounterexampleRecord
    from codesentinel.database.models.discovered_defect import DiscoveredDefectRecord
    from codesentinel.database.models.property_validation import PropertyValidationRecord
    from codesentinel.database.models.test_execution import TestExecutionRecord
    from codesentinel.database.models.verification_run import VerificationRun


class SemanticPropertyRecord(Base):
    """Represents a semantic property proposed for a Python program."""

    __tablename__ = "semantic_properties"
    __table_args__ = (
        CheckConstraint(
            "current_status IN ('candidate', 'structurally_valid', "
            "'experimentally_validated', 'rejected')",
            name="valid_property_status",
        ),
        Index("ix_semantic_properties_run_id", "run_id"),
        Index("ix_semantic_properties_current_status", "current_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("verification_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    function_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    code_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    preconditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    formal_representation: Mapped[str | None] = mapped_column(Text, nullable=True)
    generation_source: Mapped[str] = mapped_column(String(64), nullable=False, default="llm")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    current_status: Mapped[str] = mapped_column(String(32), nullable=False, default="candidate")
    property_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    verification_run: Mapped[VerificationRun] = relationship(
        back_populates="properties",
        lazy="select",
    )
    validations: Mapped[list[PropertyValidationRecord]] = relationship(
        back_populates="semantic_property",
        lazy="select",
        order_by="PropertyValidationRecord.validated_at",
    )
    test_executions: Mapped[list[TestExecutionRecord]] = relationship(
        back_populates="semantic_property",
        lazy="select",
    )
    defects: Mapped[list[DiscoveredDefectRecord]] = relationship(
        back_populates="semantic_property",
        lazy="select",
    )
    counterexamples: Mapped[list[CounterexampleRecord]] = relationship(
        back_populates="semantic_property",
        lazy="select",
    )
