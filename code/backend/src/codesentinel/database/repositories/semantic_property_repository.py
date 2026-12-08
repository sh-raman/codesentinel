"""Repository for SemanticPropertyRecord persistence."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.models.semantic_property import SemanticPropertyRecord


class SemanticPropertyRepository:
    """Data-access operations for semantic_properties."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        run_id: str,
        category: str,
        description: str,
        expected_behavior: str,
        explanation: str,
        function_name: str | None = None,
        code_location: str | None = None,
        preconditions: str | None = None,
        formal_representation: str | None = None,
        generation_source: str = "llm",
        current_status: str = "candidate",
        property_metadata: dict[str, Any] | None = None,
    ) -> SemanticPropertyRecord:
        """Create a candidate semantic property record."""
        prop = SemanticPropertyRecord(
            run_id=run_id,
            function_name=function_name,
            code_location=code_location,
            category=category,
            description=description,
            preconditions=preconditions,
            expected_behavior=expected_behavior,
            formal_representation=formal_representation,
            generation_source=generation_source,
            explanation=explanation,
            current_status=current_status,
            property_metadata=property_metadata,
        )
        self.session.add(prop)
        await self.session.flush()
        return prop

    async def get_by_id(self, property_id: str) -> SemanticPropertyRecord | None:
        """Retrieve a single SemanticPropertyRecord by ID."""
        stmt = select(SemanticPropertyRecord).where(SemanticPropertyRecord.id == property_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_run(
        self, run_id: str, *, status: str | None = None
    ) -> list[SemanticPropertyRecord]:
        """List semantic properties for a run, optionally filtered by current_status."""
        stmt = (
            select(SemanticPropertyRecord)
            .where(SemanticPropertyRecord.run_id == run_id)
            .order_by(SemanticPropertyRecord.created_at.asc())
        )
        if status is not None:
            stmt = stmt.where(SemanticPropertyRecord.current_status == status)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_status(
        self, prop: SemanticPropertyRecord, *, current_status: str
    ) -> SemanticPropertyRecord:
        """Update the property's current lifecycle status."""
        prop.current_status = current_status
        await self.session.flush()
        return prop
