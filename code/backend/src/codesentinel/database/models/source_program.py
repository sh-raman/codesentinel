"""ORM model for submitted Python source programs."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from codesentinel.database.base import Base, new_uuid, utc_now

if TYPE_CHECKING:
    from codesentinel.database.models.verification_run import VerificationRun


class SourceProgram(Base):
    """Stores submitted Python source code separately from run metadata.

    Separating source_programs from verification_runs allows run summary queries
    to avoid loading large source strings unless explicitly requested, and enables
    future deduplication or versioning via content_hash (SHA-256).
    """

    __tablename__ = "source_programs"
    __table_args__ = (
        CheckConstraint("length(source_code) > 0", name="source_code_non_empty"),
        CheckConstraint("line_count >= 0", name="line_count_non_negative"),
        CheckConstraint("char_count >= 0", name="char_count_non_negative"),
        Index("ix_source_programs_content_hash", "content_hash"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    language: Mapped[str] = mapped_column(String(32), nullable=False, default="python")
    source_code: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    verification_runs: Mapped[list[VerificationRun]] = relationship(
        back_populates="source_program",
        lazy="select",
    )
