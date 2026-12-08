"""Repository for PropertyValidationRecord persistence."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.models.property_validation import PropertyValidationRecord


class PropertyValidationRepository:
    """Data-access operations for property_validations (append-only history)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        property_id: str,
        validation_method: str,
        resulting_status: str,
        evidence: str,
        attempt_number: int = 1,
        structural_valid: bool = False,
        reference_oracle_valid: bool | None = None,
        execution_valid: bool = False,
        rejection_reason: str | None = None,
        diagnostic_info: dict[str, Any] | None = None,
    ) -> PropertyValidationRecord:
        """Append a new validation record without overwriting previous history."""
        record = PropertyValidationRecord(
            property_id=property_id,
            attempt_number=attempt_number,
            validation_method=validation_method,
            resulting_status=resulting_status,
            structural_valid=structural_valid,
            reference_oracle_valid=reference_oracle_valid,
            execution_valid=execution_valid,
            evidence=evidence,
            rejection_reason=rejection_reason,
            diagnostic_info=diagnostic_info,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def list_history(self, property_id: str) -> list[PropertyValidationRecord]:
        """Return full validation history for a property ordered chronologically."""
        stmt = (
            select(PropertyValidationRecord)
            .where(PropertyValidationRecord.property_id == property_id)
            .order_by(
                PropertyValidationRecord.validated_at.asc(),
                PropertyValidationRecord.attempt_number.asc(),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_latest(self, property_id: str) -> PropertyValidationRecord | None:
        """Return the most recent validation record for a property."""
        stmt = (
            select(PropertyValidationRecord)
            .where(PropertyValidationRecord.property_id == property_id)
            .order_by(
                PropertyValidationRecord.attempt_number.desc(),
                PropertyValidationRecord.validated_at.desc(),
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
