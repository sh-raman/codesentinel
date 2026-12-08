"""Integration tests for repositories, transactions, and full persistence lifecycle."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from codesentinel.database.base import utc_now
from codesentinel.database.repositories import (
    CounterexampleRepository,
    DiscoveredDefectRepository,
    PipelineStageRepository,
    PropertyValidationRepository,
    SemanticPropertyRepository,
    SourceProgramRepository,
    TestExecutionRepository,
    VerificationRunRepository,
)


@pytest.mark.asyncio
async def test_full_verification_persistence_lifecycle(isolated_db) -> None:
    """Exercise all 8 repositories in a complete 10-step persistence lifecycle."""
    sample_code = "def clamp(x, low, high):\n    return max(low, min(x, high))\n"

    async with isolated_db() as session:
        prog_repo = SourceProgramRepository(session)
        run_repo = VerificationRunRepository(session)
        stage_repo = PipelineStageRepository(session)
        prop_repo = SemanticPropertyRepository(session)
        val_repo = PropertyValidationRepository(session)
        exec_repo = TestExecutionRepository(session)
        defect_repo = DiscoveredDefectRepository(session)
        ce_repo = CounterexampleRepository(session)

        # 1-2. Store source program & create verification run
        prog = await prog_repo.create(source_code=sample_code, file_name="clamp.py")
        run = await run_repo.create(project_name="clamp_fixture", source_program_id=prog.id)

        # 3. Create initial pipeline stages + retry attempt
        s1 = await stage_repo.create(run_id=run.id, stage_id="submission", status="completed")
        s2_a1 = await stage_repo.create(
            run_id=run.id, stage_id="property_testing", attempt_number=1, status="failed"
        )
        await stage_repo.update_status(s2_a1, status="failed", error_details="Transient timeout")
        s2_a2 = await stage_repo.create(
            run_id=run.id,
            stage_id="property_testing",
            attempt_number=2,
            status="completed",
            started_at=utc_now(),
        )
        await stage_repo.update_status(s2_a2, status="completed", completed_at=utc_now())
        assert s1.attempt_number == 1

        # 4. Create semantic property
        prop = await prop_repo.create(
            run_id=run.id,
            function_name="clamp",
            category="bounds",
            description="Result lies within [low, high] when low <= high",
            preconditions="low <= high",
            expected_behavior="low <= clamp(x, low, high) <= high",
            explanation="Fixture property for persistence testing",
        )

        # 5. Append validation history across statuses without overwriting
        await val_repo.create(
            property_id=prop.id,
            attempt_number=1,
            validation_method="structural",
            resulting_status="structurally_valid",
            structural_valid=True,
            evidence="Fixture structural check passed",
        )
        await val_repo.create(
            property_id=prop.id,
            attempt_number=2,
            validation_method="reference_oracle",
            resulting_status="experimentally_validated",
            structural_valid=True,
            reference_oracle_valid=True,
            execution_valid=True,
            evidence="Fixture oracle check passed",
        )
        await prop_repo.update_status(prop, current_status="experimentally_validated")

        # 6. Store test execution summary
        test_exec = await exec_repo.create(
            run_id=run.id,
            property_id=prop.id,
            status="failed",
            examples_executed=50,
            examples_passed=49,
            examples_failed=1,
            examples_skipped=0,
            execution_errors=0,
            duration_ms=42,
            failure_summary="Counterexample found when low > high",
        )

        # 7. Store discovered defect
        defect = await defect_repo.create(
            run_id=run.id,
            property_id=prop.id,
            test_execution_id=test_exec.id,
            defect_category="precondition_violation",
            summary="No guard when low > high",
            description="Fixture defect record",
            severity="medium",
            is_simulated=False,
        )

        # 8. Store JSON-serialized counterexample
        await ce_repo.create(
            run_id=run.id,
            property_id=prop.id,
            test_execution_id=test_exec.id,
            defect_id=defect.id,
            serialized_input={"x": 0, "low": 10, "high": 5},
            expected_behavior="ValueError or bounded output",
            actual_behavior="Returned 10 > high",
            failure_explanation="Fixture counterexample",
        )

        # 9. Update run status
        await run_repo.update_status(
            run,
            status="failed",
            current_stage="report_generation",
            ast_summary_json={"functionName": "clamp", "arguments": ["x", "low", "high"]},
            completed_at=utc_now(),
        )
        await session.commit()

    # 10. Retrieve complete run and verify all relationships & histories
    async with isolated_db() as session:
        run_repo = VerificationRunRepository(session)
        val_repo = PropertyValidationRepository(session)
        ce_repo = CounterexampleRepository(session)

        full_run = await run_repo.get_with_full_evidence(run.id)
        assert full_run is not None
        assert full_run.status == "failed"
        assert full_run.source_program.source_code == sample_code
        assert len(full_run.stages) == 3
        assert len(full_run.properties) == 1
        assert full_run.properties[0].current_status == "experimentally_validated"

        history = await val_repo.list_history(full_run.properties[0].id)
        assert [h.resulting_status for h in history] == [
            "structurally_valid",
            "experimentally_validated",
        ]
        latest = await val_repo.get_latest(full_run.properties[0].id)
        assert latest is not None
        assert latest.resulting_status == "experimentally_validated"

        assert len(full_run.test_executions) == 1
        assert len(full_run.defects) == 1
        assert len(full_run.counterexamples) == 1
        assert full_run.counterexamples[0].serialized_input == {"x": 0, "low": 10, "high": 5}

        ces = await ce_repo.list_by_execution(full_run.test_executions[0].id)
        assert len(ces) == 1


@pytest.mark.asyncio
async def test_run_pagination_filtering_and_soft_delete(isolated_db) -> None:
    """Verify bounded pagination, status filtering, and soft deletion."""
    async with isolated_db() as session:
        prog_repo = SourceProgramRepository(session)
        run_repo = VerificationRunRepository(session)

        prog = await prog_repo.create(source_code="def id_fn(x): return x")
        r1 = await run_repo.create(project_name="p1", source_program_id=prog.id, status="passed")
        r2 = await run_repo.create(project_name="p2", source_program_id=prog.id, status="failed")
        r3 = await run_repo.create(project_name="p3", source_program_id=prog.id, status="passed")
        await run_repo.soft_delete(r3)
        await session.commit()

    async with isolated_db() as session:
        run_repo = VerificationRunRepository(session)
        all_active = await run_repo.list_runs(limit=10, offset=0)
        assert {r.id for r in all_active} == {r1.id, r2.id}

        passed_only = await run_repo.list_runs(status="passed", limit=10, offset=0)
        assert [r.id for r in passed_only] == [r1.id]

        assert await run_repo.get_by_id(r3.id) is None
        assert await run_repo.get_by_id(r3.id, include_deleted=True) is not None


@pytest.mark.asyncio
async def test_transaction_rollback_leaves_no_partial_state(isolated_db) -> None:
    """If an operation fails inside a transaction, earlier flushed rows roll back."""
    async with isolated_db() as session:
        prog_repo = SourceProgramRepository(session)
        run_repo = VerificationRunRepository(session)

        prog = await prog_repo.create(source_code="def rollback_test(): return 0")
        prog_hash = prog.content_hash

        with pytest.raises(IntegrityError):
            await run_repo.create(
                project_name="bad_run",
                source_program_id=prog.id,
                status="invalid_status_triggers_check_error",
            )
        await session.rollback()

    async with isolated_db() as session:
        prog_repo = SourceProgramRepository(session)
        assert await prog_repo.get_by_hash(prog_hash) is None
