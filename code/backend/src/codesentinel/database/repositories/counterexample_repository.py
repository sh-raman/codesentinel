"""Repository for CounterexampleRecord persistence."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.models.counterexample import CounterexampleRecord


class CounterexampleRepository:
    """Data-access operations for counterexamples (JSON-serialized, never pickle)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        run_id: str,
        property_id: str,
        test_execution_id: str,
        serialized_input: dict[str, Any] | list[Any],
        failure_explanation: str,
        defect_id: str | None = None,
        expected_behavior: str | None = None,
        actual_behavior: str | None = None,
        reproduction_metadata: dict[str, Any] | None = None,
    ) -> CounterexampleRecord:
        """Persist a safely JSON-serialized counterexample."""
        record = CounterexampleRecord(
            run_id=run_id,
            property_id=property_id,
            test_execution_id=test_execution_id,
            defect_id=defect_id,
            serialized_input=serialized_input,
            expected_behavior=expected_behavior,
            actual_behavior=actual_behavior,
            failure_explanation=failure_explanation,
            reproduction_metadata=reproduction_metadata,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def list_by_property(self, property_id: str) -> list[CounterexampleRecord]:
        """Retrieve counterexamples associated with a semantic property."""
        stmt = (
            select(CounterexampleRecord)
            .where(CounterexampleRecord.property_id == property_id)
            .order_by(CounterexampleRecord.discovered_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_execution(self, test_execution_id: str) -> list[CounterexampleRecord]:
        """Retrieve counterexamples captured during a specific test execution."""
        stmt = (
            select(CounterexampleRecord)
            .where(CounterexampleRecord.test_execution_id == test_execution_id)
            .order_by(CounterexampleRecord.discovered_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
