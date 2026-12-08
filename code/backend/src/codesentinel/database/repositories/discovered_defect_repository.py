"""Repository for DiscoveredDefectRecord persistence."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.models.discovered_defect import DiscoveredDefectRecord


class DiscoveredDefectRepository:
    """Data-access operations for discovered_defects."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        run_id: str,
        defect_category: str,
        summary: str,
        description: str,
        property_id: str | None = None,
        test_execution_id: str | None = None,
        severity: str = "medium",
        resolution_status: str = "open",
        source_location: str | None = None,
        diagnostic_info: dict[str, Any] | None = None,
        is_simulated: bool = False,
    ) -> DiscoveredDefectRecord:
        """Create a discovered defect record."""
        defect = DiscoveredDefectRecord(
            run_id=run_id,
            property_id=property_id,
            test_execution_id=test_execution_id,
            defect_category=defect_category,
            summary=summary,
            description=description,
            severity=severity,
            resolution_status=resolution_status,
            source_location=source_location,
            diagnostic_info=diagnostic_info,
            is_simulated=is_simulated,
        )
        self.session.add(defect)
        await self.session.flush()
        return defect

    async def list_by_run(
        self, run_id: str, *, severity: str | None = None
    ) -> list[DiscoveredDefectRecord]:
        """List defects discovered during a verification run."""
        stmt = (
            select(DiscoveredDefectRecord)
            .where(DiscoveredDefectRecord.run_id == run_id)
            .order_by(DiscoveredDefectRecord.discovered_at.asc())
        )
        if severity is not None:
            stmt = stmt.where(DiscoveredDefectRecord.severity == severity)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
