"""
End-to-end verification pipeline orchestration service (Phase 7).

Coordinates Phase 3 (syntax + AST), Phase 4 (LLM property generation),
Phase 5 (general-purpose property validation), and Phase 6 (isolated Docker
Hypothesis + mutation execution) using existing services and repositories.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.base import utc_now
from codesentinel.database.models.verification_run import VerificationRun
from codesentinel.database.repositories import (
    PipelineStageRepository,
    VerificationRunRepository,
)
from codesentinel.execution.worker_client import WorkerClient
from codesentinel.llm.base import LLMProvider
from codesentinel.llm.errors import LLMError
from codesentinel.pipeline.analysis_service import AnalysisService
from codesentinel.pipeline.context_builder import ContextSelectionError, ContextTooLargeError
from codesentinel.pipeline.property_generation_service import (
    PropertyGenerationService,
)
from codesentinel.pipeline.property_generation_service import (
    _record_to_response as _prop_to_response,
)
from codesentinel.pipeline.property_validation_service import PropertyValidationService
from codesentinel.pipeline.test_execution_service import (
    TestExecutionService,
    _to_execution_item,
)
from codesentinel.schemas.analysis import SyntaxErrorDetail, SyntaxValidationResult
from codesentinel.schemas.executions import (
    CounterexampleResponse,
    DiscoveredDefectResponse,
    MutationOutcomeResponse,
)
from codesentinel.schemas.response import (
    AstSummary,
    PipelineStage,
    PipelineStageId,
    StageStatus,
)
from codesentinel.schemas.validation import PropertyValidationHistoryItem, ReferenceOracleInput
from codesentinel.schemas.verification import (
    OverallVerificationOutcome,
    VerificationPipelineReport,
    VerificationRunRequest,
    VerificationSummary,
)

logger = logging.getLogger(__name__)


class VerificationRunNotFoundError(ValueError):
    """Raised when a verification run ID cannot be found."""


def _compute_overall_outcome(
    *,
    run: VerificationRun,
    syntax_valid: bool,
    gen_error: str | None,
    prop_count: int,
    struct_valid_count: int,
    passed_exec: int,
    failed_exec: int,
    unsupported_exec: int,
    defects_count: int,
) -> tuple[OverallVerificationOutcome, str]:
    """Compute (overallOutcome, db_run_status) without exaggerating results."""
    if not syntax_valid:
        return "syntax_invalid", "failed"
    if gen_error is not None:
        return "failed", "error"
    if prop_count == 0:
        return "inconclusive", "error"
    if struct_valid_count == 0:
        return "failed", "failed"
    if defects_count > 0 or failed_exec > 0:
        if unsupported_exec > 0:
            return "partially_completed", "failed"
        return "completed_with_findings", "failed"
    if passed_exec > 0 and unsupported_exec == 0:
        return "completed", "passed"
    if passed_exec > 0 and unsupported_exec > 0:
        return "partially_completed", "passed"
    return "inconclusive", "error"


def _build_report_from_run(run: VerificationRun) -> VerificationPipelineReport:
    """Assemble a bounded VerificationPipelineReport from a loaded VerificationRun."""
    meta: dict[str, Any] = dict(run.execution_metadata or {})

    # Latest stage record per stage_id
    latest_stage_by_id: dict[str, PipelineStage] = {}
    for s in run.stages:
        try:
            sid = PipelineStageId(s.stage_id)
            st_status = StageStatus(s.status)
        except ValueError:
            continue
        latest_stage_by_id[s.stage_id] = PipelineStage(
            id=sid,
            label=s.stage_id.replace("_", " ").title(),
            status=st_status,
            message=s.message,
        )

    stages = list(latest_stage_by_id.values())

    # Syntax & AST
    syntax_stage = next((s for s in run.stages if s.stage_id == "syntax_validation"), None)
    syntax_valid = syntax_stage is not None and syntax_stage.status == "completed"
    syntax_errors: list[SyntaxErrorDetail] = []
    syntax_dur = 0.0
    if syntax_stage and syntax_stage.execution_metadata:
        syntax_dur = float(syntax_stage.execution_metadata.get("durationMs") or 0.0)
        for err in syntax_stage.execution_metadata.get("errors") or []:
            syntax_errors.append(
                SyntaxErrorDetail(
                    error_type=str(err.get("error_type") or "SyntaxError"),
                    message=str(err.get("message") or ""),
                    lineno=err.get("lineno"),
                    col_offset=err.get("col_offset"),
                    end_lineno=err.get("end_lineno"),
                    end_offset=err.get("end_offset"),
                    text=err.get("text"),
                )
            )
    syntax_result = SyntaxValidationResult(
        is_valid=syntax_valid,
        language="python",
        error_count=len(syntax_errors),
        errors=syntax_errors,
        warnings=[],
        validation_duration_ms=syntax_dur,
    )

    ast_summary: AstSummary | None = None
    if run.ast_summary_json and isinstance(run.ast_summary_json.get("ast"), dict):
        ast_summary = AstSummary.model_validate(run.ast_summary_json["ast"])

    # Properties & validations (bounded to 100 items)
    prop_responses = [_prop_to_response(p) for p in run.properties[:100]]
    val_items: list[PropertyValidationHistoryItem] = []
    for p in run.properties[:100]:
        for v in p.validations[:20]:
            val_items.append(
                PropertyValidationHistoryItem(
                    validation_id=v.id,
                    property_id=v.property_id,
                    attempt_number=v.attempt_number,
                    validation_method=v.validation_method,
                    resulting_status=v.resulting_status,
                    structural_valid=v.structural_valid,
                    reference_oracle_valid=v.reference_oracle_valid,
                    execution_valid=v.execution_valid,
                    evidence=v.evidence,
                    rejection_reason=v.rejection_reason,
                    diagnostic_info=v.diagnostic_info,
                    validated_at=v.validated_at.isoformat(),
                )
            )

    # Defects & counterexamples indexed by execution_id (bounded)
    defects_by_exec: dict[str, list[DiscoveredDefectResponse]] = {}
    all_defects: list[DiscoveredDefectResponse] = []
    for d in run.defects[:100]:
        d_resp = DiscoveredDefectResponse(
            id=d.id,
            verification_run_id=d.run_id,
            property_id=d.property_id,
            test_execution_id=d.test_execution_id,
            defect_category=d.defect_category,
            summary=d.summary,
            description=d.description,
            severity=d.severity,
            resolution_status=d.resolution_status,
            is_simulated=d.is_simulated,
            discovered_at=d.discovered_at.isoformat(),
        )
        all_defects.append(d_resp)
        if d.test_execution_id:
            defects_by_exec.setdefault(d.test_execution_id, []).append(d_resp)

    ces_by_exec: dict[str, list[CounterexampleResponse]] = {}
    all_ces: list[CounterexampleResponse] = []
    for c in run.counterexamples[:100]:
        c_resp = CounterexampleResponse(
            id=c.id,
            verification_run_id=c.run_id,
            property_id=c.property_id,
            test_execution_id=c.test_execution_id,
            defect_id=c.defect_id,
            serialized_input=c.serialized_input,
            expected_behavior=c.expected_behavior,
            actual_behavior=c.actual_behavior,
            failure_explanation=c.failure_explanation,
            reproduction_metadata=c.reproduction_metadata,
            discovered_at=c.discovered_at.isoformat(),
        )
        all_ces.append(c_resp)
        ces_by_exec.setdefault(c.test_execution_id, []).append(c_resp)

    exec_items = []
    unsupported_notes: list[str] = list(meta.get("unsupportedOrInconclusive") or [])
    passed_exec = 0
    failed_exec = 0
    unsupported_exec = 0

    for ex in run.test_executions[:100]:
        ex_meta = ex.execution_metadata or {}
        det = str(ex_meta.get("detailedStatus") or ex.status)
        mut_list = [
            MutationOutcomeResponse.model_validate(m) for m in (ex_meta.get("mutations") or [])
        ]
        exec_items.append(
            _to_execution_item(
                ex,
                defects=defects_by_exec.get(ex.id, []),
                counterexamples=ces_by_exec.get(ex.id, []),
                mutations=mut_list,
            )
        )
        if det == "passed":
            passed_exec += 1
        elif det == "failed":
            failed_exec += 1
        else:
            unsupported_exec += 1
            if ex.failure_summary:
                unsupported_notes.append(ex.failure_summary)

    struct_valid_count = sum(
        1
        for p in run.properties
        if p.current_status in {"structurally_valid", "experimentally_validated"}
    )
    exp_val_count = sum(1 for p in run.properties if p.current_status == "experimentally_validated")
    rejected_count = sum(1 for p in run.properties if p.current_status == "rejected")

    overall_outcome: OverallVerificationOutcome = meta.get("overallOutcome") or "inconclusive"

    return VerificationPipelineReport(
        run_id=run.id,
        project_name=run.project_name,
        language="python",
        source_hash=run.source_program.content_hash,
        created_at=run.created_at.isoformat(),
        completed_at=run.completed_at.isoformat() if run.completed_at else None,
        status=run.status,
        overall_outcome=overall_outcome,
        current_stage=run.current_stage,
        is_mock=False,
        stages=stages,
        syntax_validation=syntax_result,
        ast=ast_summary,
        properties=prop_responses,
        validations=val_items,
        executions=exec_items,
        defects=all_defects,
        counterexamples=all_ces,
        unsupported_or_inconclusive=list(dict.fromkeys(unsupported_notes)),
        warnings=list(meta.get("warnings") or []),
        error_message=run.error_message,
        summary=VerificationSummary(
            total_properties_generated=len(run.properties),
            structurally_valid_count=struct_valid_count,
            experimentally_validated_count=exp_val_count,
            rejected_count=rejected_count,
            executions_passed=passed_exec,
            executions_failed=failed_exec,
            executions_unsupported_or_error=unsupported_exec,
            defects_found=len(all_defects),
            counterexamples_found=len(all_ces),
        ),
        provenance={
            "sourceProgramId": run.source_program_id,
            "sourceHash": run.source_program.content_hash,
            "idempotencyKey": meta.get("idempotencyKey"),
        },
    )


class VerificationOrchestrationService:
    """Coordinates Phases 3-6 into a single traceable verification workflow."""

    def __init__(self, *, provider: LLMProvider, worker_client: WorkerClient) -> None:
        self._provider = provider
        self._worker = worker_client

    async def _find_by_idempotency_key(
        self, session: AsyncSession, key: str
    ) -> VerificationRun | None:
        stmt = (
            select(VerificationRun)
            .where(VerificationRun.is_deleted.is_(False))
            .order_by(VerificationRun.submitted_at.desc())
            .limit(50)
        )
        runs = list((await session.execute(stmt)).scalars().all())
        for r in runs:
            if (r.execution_metadata or {}).get("idempotencyKey") == key:
                return await VerificationRunRepository(session).get_with_full_evidence(r.id)
        return None

    async def run_verification(
        self,
        session: AsyncSession,
        *,
        request: VerificationRunRequest,
    ) -> VerificationPipelineReport:
        if request.idempotency_key:
            existing = await self._find_by_idempotency_key(session, request.idempotency_key)
            if existing is not None:
                return _build_report_from_run(existing)

        run_repo = VerificationRunRepository(session)
        stage_repo = PipelineStageRepository(session)

        # Stage 1-3: Input validation, syntax validation, AST analysis (Phase 3)
        analysis_resp = await AnalysisService().analyze_and_persist(
            session,
            source_code=request.source_code,
            language=request.language,
            project_name=request.project_name,
            file_name=request.file_name,
        )
        assert analysis_resp.run_id is not None
        run_id = analysis_resp.run_id
        run = await run_repo.get_with_full_evidence(run_id)
        assert run is not None

        warnings: list[str] = []
        unsupported_notes: list[str] = []
        gen_error: str | None = None

        base_meta = dict(run.execution_metadata or {})
        if request.idempotency_key:
            base_meta["idempotencyKey"] = request.idempotency_key

        if analysis_resp.analysis_status == "syntax_invalid":
            for sid in (
                "property_generation",
                "property_validation",
                "property_testing",
            ):
                await stage_repo.create(
                    run_id=run_id,
                    stage_id=sid,
                    status="skipped",
                    message="Skipped because Python syntax validation failed.",
                )
            await stage_repo.create(
                run_id=run_id,
                stage_id="report_generation",
                status="completed",
                message="Report assembled with syntax diagnostics.",
                started_at=utc_now(),
            )
            base_meta["overallOutcome"] = "syntax_invalid"
            run.execution_metadata = base_meta
            await run_repo.update_status(
                run,
                status="failed",
                current_stage="report_generation",
                completed_at=utc_now(),
            )
            await session.commit()
            session.expire_all()
            loaded = await run_repo.get_with_full_evidence(run_id)
            assert loaded is not None
            return _build_report_from_run(loaded)

        # Stage 4: Candidate property generation (Phase 4)
        prop_count = 0
        try:
            gen_resp = await PropertyGenerationService(provider=self._provider).generate_for_run(
                session,
                verification_run_id=run_id,
                function_names=request.function_names,
                regenerate=False,
            )
            prop_count = gen_resp.generated_count
            warnings.extend(gen_resp.warnings)
            if prop_count == 0:
                unsupported_notes.append("No candidate semantic properties could be inferred.")
        except (LLMError, ContextSelectionError, ContextTooLargeError) as exc:
            gen_error = str(exc)
            st = await stage_repo.create(
                run_id=run_id,
                stage_id="property_generation",
                attempt_number=1,
                status="failed",
                message=f"Property generation failed: {type(exc).__name__}",
                started_at=utc_now(),
            )
            await stage_repo.update_status(st, status="failed", error_details=gen_error)
            await session.commit()

        if gen_error is not None or prop_count == 0:
            for sid in ("property_validation", "property_testing"):
                await stage_repo.create(
                    run_id=run_id,
                    stage_id=sid,
                    status="skipped",
                    message="Skipped because no candidate properties were available.",
                )
            await stage_repo.create(
                run_id=run_id,
                stage_id="report_generation",
                status="completed",
                message="Report assembled after property generation outcome.",
                started_at=utc_now(),
            )
            outcome, db_status = _compute_overall_outcome(
                run=run,
                syntax_valid=True,
                gen_error=gen_error,
                prop_count=prop_count,
                struct_valid_count=0,
                passed_exec=0,
                failed_exec=0,
                unsupported_exec=0,
                defects_count=0,
            )
            base_meta["overallOutcome"] = outcome
            base_meta["warnings"] = warnings
            base_meta["unsupportedOrInconclusive"] = unsupported_notes
            run = await run_repo.get_by_id(run_id)
            assert run is not None
            run.execution_metadata = base_meta
            await run_repo.update_status(
                run,
                status=db_status,
                current_stage="report_generation",
                error_message=gen_error,
                completed_at=utc_now(),
            )
            await session.commit()
            session.expire_all()
            loaded = await run_repo.get_with_full_evidence(run_id)
            assert loaded is not None
            return _build_report_from_run(loaded)

        # Stage 5: General-purpose property validation (Phase 5)
        oracle_input = (
            ReferenceOracleInput(
                oracle_type=request.oracle_source.oracle_type,  # type: ignore[arg-type]
                source=request.oracle_source.source,
                is_independent=True,
            )
            if request.oracle_source is not None
            else None
        )
        val_resp = await PropertyValidationService().validate_for_run(
            session,
            verification_run_id=run_id,
            reference_oracle=oracle_input,
        )

        if val_resp.structurally_valid_count == 0:
            await stage_repo.create(
                run_id=run_id,
                stage_id="property_testing",
                status="skipped",
                message="Skipped because all candidate properties were rejected in validation.",
            )
            await stage_repo.create(
                run_id=run_id,
                stage_id="report_generation",
                status="completed",
                message="Report assembled with rejected properties.",
                started_at=utc_now(),
            )
            base_meta["overallOutcome"] = "failed"
            base_meta["warnings"] = warnings
            base_meta["unsupportedOrInconclusive"] = [
                "All generated properties were rejected during static validation."
            ]
            run = await run_repo.get_by_id(run_id)
            assert run is not None
            run.execution_metadata = base_meta
            await run_repo.update_status(
                run,
                status="failed",
                current_stage="report_generation",
                completed_at=utc_now(),
            )
            await session.commit()
            session.expire_all()
            loaded = await run_repo.get_with_full_evidence(run_id)
            assert loaded is not None
            return _build_report_from_run(loaded)

        # Stage 6: Isolated Hypothesis & mutation execution (Phase 6)
        exec_resp = await TestExecutionService(worker_client=self._worker).execute_for_run(
            session,
            verification_run_id=run_id,
            execution_config=request.execution_config,
            oracle_source=request.oracle_source,
        )

        # Stage 7: Report aggregation
        await stage_repo.create(
            run_id=run_id,
            stage_id="report_generation",
            status="completed",
            message="Structured verification report assembled.",
            started_at=utc_now(),
        )

        defects_total = sum(len(ex.defects) for ex in exec_resp.executions)
        outcome, db_status = _compute_overall_outcome(
            run=run,
            syntax_valid=True,
            gen_error=None,
            prop_count=prop_count,
            struct_valid_count=val_resp.structurally_valid_count,
            passed_exec=exec_resp.passed_count,
            failed_exec=exec_resp.failed_count,
            unsupported_exec=exec_resp.unsupported_or_error_count,
            defects_count=defects_total,
        )

        base_meta["overallOutcome"] = outcome
        base_meta["warnings"] = warnings
        base_meta["unsupportedOrInconclusive"] = unsupported_notes
        run = await run_repo.get_by_id(run_id)
        assert run is not None
        run.execution_metadata = base_meta
        await run_repo.update_status(
            run,
            status=db_status,
            current_stage="report_generation",
            completed_at=utc_now(),
        )
        await session.commit()
        session.expire_all()

        loaded = await run_repo.get_with_full_evidence(run_id)
        assert loaded is not None
        return _build_report_from_run(loaded)

    async def get_report(self, session: AsyncSession, *, run_id: str) -> VerificationPipelineReport:
        run = await VerificationRunRepository(session).get_with_full_evidence(run_id)
        if run is None:
            msg = f"Verification run '{run_id}' was not found."
            raise VerificationRunNotFoundError(msg)
        return _build_report_from_run(run)
