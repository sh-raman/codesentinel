"""Repository for TestExecutionRecord persistence."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.models.test_execution import TestExecutionRecord


class TestExecutionRepository:
    """Data-access operations for test_executions."""

    __test__ = False

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        run_id: str,
        status: str,
        property_id: str | None = None,
        framework: str = "hypothesis",
        examples_executed: int = 0,
        examples_passed: int = 0,
        examples_failed: int = 0,
        examples_skipped: int = 0,
        execution_errors: int = 0,
        duration_ms: int | None = None,
        failure_summary: str | None = None,
        execution_metadata: dict[str, Any] | None = None,
    ) -> TestExecutionRecord:
        """Record a property-based test execution."""
        record = TestExecutionRecord(
            run_id=run_id,
            property_id=property_id,
            framework=framework,
            status=status,
            examples_executed=examples_executed,
            examples_passed=examples_passed,
            examples_failed=examples_failed,
            examples_skipped=examples_skipped,
            execution_errors=execution_errors,
            duration_ms=duration_ms,
            failure_summary=failure_summary,
            execution_metadata=execution_metadata,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def list_by_run(self, run_id: str) -> list[TestExecutionRecord]:
        """List all test executions for a verification run."""
        stmt = (
            select(TestExecutionRecord)
            .where(TestExecutionRecord.run_id == run_id)
            .order_by(TestExecutionRecord.executed_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_property(self, property_id: str) -> list[TestExecutionRecord]:
        """List all test executions for a specific semantic property."""
        stmt = (
            select(TestExecutionRecord)
            .where(TestExecutionRecord.property_id == property_id)
            .order_by(TestExecutionRecord.executed_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
