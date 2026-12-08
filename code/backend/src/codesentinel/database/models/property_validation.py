"""ORM model for semantic property validation evidence and history."""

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
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from codesentinel.database.base import Base, new_uuid, utc_now

if TYPE_CHECKING:
    from codesentinel.database.models.semantic_property import SemanticPropertyRecord


class PropertyValidationRecord(Base):
    """Preserves validation evidence across attempts without overwriting history."""

    __tablename__ = "property_validations"
    __table_args__ = (
        CheckConstraint(
            "resulting_status IN ('candidate', 'structurally_valid', "
            "'experimentally_validated', 'rejected')",
            name="valid_resulting_status",
        ),
        CheckConstraint("attempt_number >= 1", name="positive_validation_attempt"),
        UniqueConstraint(
            "property_id",
            "attempt_number",
            "validation_method",
            name="uq_property_validations_prop_attempt_method",
        ),
        Index("ix_property_validations_property_id", "property_id"),
        Index("ix_property_validations_validated_at", "validated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    property_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("semantic_properties.id", ondelete="RESTRICT"),
        nullable=False,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    validation_method: Mapped[str] = mapped_column(String(64), nullable=False)
    resulting_status: Mapped[str] = mapped_column(String(32), nullable=False)
    structural_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reference_oracle_valid: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    execution_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    diagnostic_info: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    validated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    semantic_property: Mapped[SemanticPropertyRecord] = relationship(
        back_populates="validations",
        lazy="select",
    )
