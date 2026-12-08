"""
Phase 6 execution orchestration and persistence service.

Coordinates:
1. Loading validated properties and source/AST evidence.
2. Building Hypothesis strategies, compiling formal properties, and generating
   trusted harnesses.
3. Executing harnesses inside an isolated WorkerClient (DockerWorkerClient).
4. Optional mutation execution inside isolated containers.
5. Persisting TestExecutionRecord, DiscoveredDefectRecord, CounterexampleRecord,
   and updating semantic_properties.current_status atomically.
"""

from __future__ import annotations

import hashlib
import json
import logging
import platform
from typing import Any

import hypothesis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.config import settings
from codesentinel.database.base import new_uuid, utc_now
from codesentinel.database.models.semantic_property import SemanticPropertyRecord
from codesentinel.database.models.test_execution import TestExecutionRecord
from codesentinel.database.repositories import (
    CounterexampleRepository,
    DiscoveredDefectRepository,
    PipelineStageRepository,
    PropertyValidationRepository,
    SemanticPropertyRepository,
    TestExecutionRepository,
    VerificationRunRepository,
)
from codesentinel.execution.resource_limits import (
    ExecutionOutcomeStatus,
    WorkerResourceLimits,
)
from codesentinel.execution.worker_client import WorkerClient, WorkerExecutionError
from codesentinel.execution.worker_protocol import WorkerExecutionRequest
from codesentinel.schemas.executions import (
    CounterexampleResponse,
    DiscoveredDefectResponse,
    ExecutionBatchResponse,
    ExecutionConfigInput,
    ExecutionCounterexamplesResponse,
    ExecutionHistoryResponse,
    ExecutionResultItem,
    MutationOutcomeResponse,
    OracleSourceInput,
)
from codesentinel.testing.hypothesis.property_compiler import (
    PROPERTY_COMPILER_VERSION,
    compile_formal_property,
    compile_preconditions,
)
from codesentinel.testing.hypothesis.strategies import build_strategies_for_function
from codesentinel.testing.hypothesis.test_builder import (
    HARNESS_VERSION,
    build_hypothesis_harness,
)
from codesentinel.testing.mutation.executor import execute_mutations
from codesentinel.validation.analyzers.evidence_analyzer import resolve_function_evidence

logger = logging.getLogger(__name__)


class ExecutionRunNotFoundError(ValueError):
    """Raised when the verification run does not exist."""


class ExecutionPreconditionError(ValueError):
    """Raised when source/AST or eligible properties are missing."""


class ExecutionPropertyNotFoundError(ValueError):
    """Raised when a requested property ID does not exist."""


class ExecutionPropertyOwnershipError(ValueError):
    """Raised when a property belongs to another verification run."""


class ExecutionRecordNotFoundError(ValueError):
    """Raised when a requested test execution ID does not exist."""


def _map_db_status(detailed: str) -> str:
    if detailed == ExecutionOutcomeStatus.PASSED.value:
        return "passed"
    if detailed == ExecutionOutcomeStatus.FAILED.value:
        return "failed"
    return "error"


def _to_execution_item(
    rec: TestExecutionRecord,
    *,
    defects: list[DiscoveredDefectResponse] | None = None,
    counterexamples: list[CounterexampleResponse] | None = None,
    mutations: list[MutationOutcomeResponse] | None = None,
) -> ExecutionResultItem:
    meta = rec.execution_metadata or {}
    return ExecutionResultItem(
        execution_id=rec.id,
        verification_run_id=rec.run_id,
        property_id=rec.property_id,
        framework=rec.framework,
        status=rec.status,
        detailed_status=str(meta.get("detailedStatus") or rec.status),
        examples_executed=rec.examples_executed,
        examples_passed=rec.examples_passed,
        examples_failed=rec.examples_failed,
        examples_skipped=rec.examples_skipped,
        execution_errors=rec.execution_errors,
        duration_ms=rec.duration_ms,
        failure_summary=rec.failure_summary,
        execution_metadata=meta,
        defects=defects or [],
        counterexamples=counterexamples or [],
        mutations=mutations or [],
        executed_at=rec.executed_at.isoformat(),
    )


def _summarize_mutant_counts(mutation_items: list[MutationOutcomeResponse]) -> dict[str, int]:
    """Summarize mutant counts without counting equivalent or unexecuted mutants as evaluated."""
    killed = sum(1 for m in mutation_items if m.status == "killed")
    survived = sum(1 for m in mutation_items if m.status == "survived")
    inconclusive = sum(1 for m in mutation_items if m.status == "inconclusive")
    equivalent_suspected = sum(1 for m in mutation_items if m.status == "equivalent_suspected")
    return {
        "generated": len(mutation_items),
        "executed": killed + survived + inconclusive,
        "evaluated": killed + survived,
        "killed": killed,
        "survived": survived,
        "inconclusive": inconclusive,
        "equivalentSuspected": equivalent_suspected,
    }


def _classify_property_soundness(
    *,
    has_reference_oracle: bool,
    ref_status: str | None,
    ref_tests_executed: int,
    run_mutations: bool,
    mutant_outcomes: list[MutationOutcomeResponse],
    ref_worker_status: str | None = "completed",
    ref_tests_passed: int | None = None,
    ref_timed_out: bool = False,
    ref_resource_limit_exceeded: bool = False,
) -> tuple[str, str]:
    """Classify property soundness against an independent reference and its mutants."""
    if not has_reference_oracle:
        return "not_evaluated", "No independent reference implementation was supplied."

    if ref_timed_out or ref_resource_limit_exceeded or ref_worker_status != "completed":
        return (
            "inconclusive",
            "Reference implementation execution did not complete cleanly.",
        )

    if ref_status == "failed" and ref_tests_executed >= 1:
        return (
            "potentially_over_constrained",
            "Property rejected behavior demonstrated by the supplied reference implementation.",
        )

    passed_count = ref_tests_executed if ref_tests_passed is None else ref_tests_passed
    if ref_status != "passed" or ref_tests_executed < 1 or passed_count < 1:
        return (
            "inconclusive",
            "Reference implementation execution produced incomplete evidence.",
        )

    if not run_mutations:
        return (
            "reference_passed_strength_not_evaluated",
            "Reference execution passed, but mutation testing was disabled; "
            "property strength was not evaluated.",
        )

    counts = _summarize_mutant_counts(mutant_outcomes)
    killed = counts["killed"]
    evaluated = counts["evaluated"]
    if evaluated == 0:
        return (
            "inconclusive",
            "No usable, non-equivalent reference mutants could be evaluated.",
        )
    if killed == 0:
        return (
            "potentially_under_constrained",
            "All evaluated non-equivalent reference mutants survived this property.",
        )
    return (
        "validated_against_reference",
        f"Reference execution passed and property killed {killed}/{evaluated} "
        "evaluated non-equivalent mutant(s) (experimental evidence only, not proof).",
    )


class TestExecutionService:
    """Orchestrates isolated property-based test execution and persistence."""

    def __init__(self, worker_client: WorkerClient) -> None:
        self._worker = worker_client

    async def execute_for_run(
        self,
        session: AsyncSession,
        *,
        verification_run_id: str,
        property_ids: list[str] | None = None,
        execution_config: ExecutionConfigInput | None = None,
        oracle_source: OracleSourceInput | None = None,
    ) -> ExecutionBatchResponse:
        config = execution_config or ExecutionConfigInput()
        limits = WorkerResourceLimits(timeout_seconds=config.max_execution_seconds)

        run_repo = VerificationRunRepository(session)
        prop_repo = SemanticPropertyRepository(session)
        val_repo = PropertyValidationRepository(session)
        exec_repo = TestExecutionRepository(session)
        defect_repo = DiscoveredDefectRepository(session)
        ce_repo = CounterexampleRepository(session)
        stage_repo = PipelineStageRepository(session)

        run = await run_repo.get_with_full_evidence(verification_run_id)
        if run is None:
            msg = f"Verification run '{verification_run_id}' was not found."
            raise ExecutionRunNotFoundError(msg)

        if not run.source_program or not run.source_program.source_code or not run.ast_summary_json:
            msg = f"Source program or AST analysis is missing for run '{verification_run_id}'."
            raise ExecutionPreconditionError(msg)

        all_props = await prop_repo.list_by_run(verification_run_id)
        by_id = {p.id: p for p in all_props}

        if property_ids is not None:
            if not property_ids:
                msg = "propertyIds must not be empty when provided."
                raise ExecutionPreconditionError(msg)
            targets: list[SemanticPropertyRecord] = []
            for pid in dict.fromkeys(property_ids):
                if pid in by_id:
                    targets.append(by_id[pid])
                    continue
                other = await prop_repo.get_by_id(pid)
                if other is not None:
                    msg = (
                        f"Property '{pid}' does not belong to verification run "
                        f"'{verification_run_id}'."
                    )
                    raise ExecutionPropertyOwnershipError(msg)
                msg = f"Semantic property '{pid}' was not found."
                raise ExecutionPropertyNotFoundError(msg)
        else:
            targets = [
                p
                for p in all_props
                if p.current_status in {"structurally_valid", "experimentally_validated"}
            ]
            if not targets:
                msg = (
                    f"No structurally validated properties found for run '{verification_run_id}'. "
                    "Run Phase 5 validation before execution."
                )
                raise ExecutionPreconditionError(msg)

        source_code = run.source_program.source_code
        ast_payload = run.ast_summary_json
        source_hash = run.source_program.content_hash
        oracle_code = oracle_source.reference_code if oracle_source else None

        items: list[ExecutionResultItem] = []
        passed_count = 0
        failed_count = 0
        unsupported_or_error_count = 0
        now_dt = utc_now()

        try:
            for prop in targets:
                latest_val = await val_repo.get_latest(prop.id)
                if (
                    prop.current_status not in {"structurally_valid", "experimentally_validated"}
                    or latest_val is None
                    or not latest_val.structural_valid
                ):
                    rec = await exec_repo.create(
                        run_id=verification_run_id,
                        property_id=prop.id,
                        status="error",
                        failure_summary=(
                            "Property has not passed Phase 5 structural validation and is not "
                            "eligible for experimental validation."
                        ),
                        execution_metadata={
                            "detailedStatus": ExecutionOutcomeStatus.SKIPPED.value,
                            "sourceHash": source_hash,
                        },
                    )
                    unsupported_or_error_count += 1
                    items.append(_to_execution_item(rec))
                    continue

                fn_ev = resolve_function_evidence(ast_payload, source_code, prop.function_name)
                if fn_ev is None:
                    rec = await exec_repo.create(
                        run_id=verification_run_id,
                        property_id=prop.id,
                        status="error",
                        failure_summary=f"Function '{prop.function_name}' not found in AST.",
                        execution_metadata={
                            "detailedStatus": ExecutionOutcomeStatus.UNSUPPORTED.value,
                            "sourceHash": source_hash,
                        },
                    )
                    unsupported_or_error_count += 1
                    items.append(_to_execution_item(rec))
                    continue

                fn_ast = next(
                    (
                        f
                        for f in (ast_payload.get("functions") or [])
                        if f.get("name") == fn_ev.name
                    ),
                    {},
                )
                strategies, all_supported, strat_limitations = build_strategies_for_function(
                    fn_ast.get("parameters") or []
                )
                compiled = compile_formal_property(
                    prop.formal_representation,
                    parameter_names=fn_ev.parameter_names,
                    function_name=fn_ev.name,
                )

                if (
                    not all_supported
                    or not compiled.compilable
                    or (compiled.assertion_expr is None and compiled.expected_exception is None)
                ):
                    reasons = strat_limitations + ([compiled.reason] if compiled.reason else [])
                    summary = (
                        "; ".join(reasons) or "Property cannot be compiled into an executable test."
                    )
                    rec = await exec_repo.create(
                        run_id=verification_run_id,
                        property_id=prop.id,
                        status="error",
                        failure_summary=summary,
                        execution_metadata={
                            "detailedStatus": ExecutionOutcomeStatus.UNSUPPORTED.value,
                            "compilerVersion": PROPERTY_COMPILER_VERSION,
                            "sourceHash": source_hash,
                            "limitations": reasons,
                            "referenceValidation": {
                                "classification": "unsupported",
                                "explanation": summary,
                                "candidateSourceHash": source_hash,
                                "referenceSourceHash": hashlib.sha256(
                                    oracle_code.encode("utf-8")
                                ).hexdigest()
                                if oracle_code
                                else None,
                            },
                        },
                    )
                    unsupported_or_error_count += 1
                    items.append(_to_execution_item(rec))
                    continue

                raw_preconditions: list[str] = []
                if prop.preconditions:
                    try:
                        parsed_pre = json.loads(prop.preconditions)
                        if isinstance(parsed_pre, list):
                            raw_preconditions = [str(x) for x in parsed_pre]
                    except json.JSONDecodeError:
                        raw_preconditions = [prop.preconditions]

                precondition_exprs, non_compilable_preconditions = compile_preconditions(
                    raw_preconditions,
                    parameter_names=fn_ev.parameter_names,
                    function_name=fn_ev.name,
                )

                harness_code = build_hypothesis_harness(
                    function_name=fn_ev.name,
                    is_async=fn_ev.is_async,
                    strategies=strategies,
                    assertion_expr=compiled.assertion_expr,
                    expected_behavior=prop.expected_behavior,
                    max_examples=config.max_examples,
                    deadline_ms=config.deadline_ms,
                    precondition_exprs=precondition_exprs,
                    oracle_source=oracle_code,
                    expected_exception=compiled.expected_exception,
                    exception_condition_expr=compiled.exception_condition_expr,
                )

                exec_id = new_uuid()
                worker_req = WorkerExecutionRequest(
                    execution_id=exec_id,
                    verification_run_id=verification_run_id,
                    source_code=source_code,
                    harness_code=harness_code,
                )

                try:
                    worker_resp = await self._worker.execute(worker_req, limits=limits)
                except WorkerExecutionError as exc:
                    rec = await exec_repo.create(
                        run_id=verification_run_id,
                        property_id=prop.id,
                        status="error",
                        execution_errors=1,
                        failure_summary=str(exc),
                        execution_metadata={
                            "detailedStatus": ExecutionOutcomeStatus.ERROR.value,
                            "failureCategory": "worker_infrastructure_error",
                            "sourceHash": source_hash,
                        },
                    )
                    unsupported_or_error_count += 1
                    items.append(_to_execution_item(rec))
                    continue

                detailed_status = worker_resp.test_status
                if detailed_status == "passed" and (
                    worker_resp.worker_status != "completed"
                    or worker_resp.tests_executed < 1
                    or worker_resp.tests_passed < 1
                    or worker_resp.tests_failed > 0
                    or worker_resp.tests_skipped > 0
                    or worker_resp.timed_out
                    or worker_resp.resource_limit_exceeded
                ):
                    detailed_status = ExecutionOutcomeStatus.INCONCLUSIVE.value

                db_status = _map_db_status(detailed_status)

                mutation_items: list[MutationOutcomeResponse] = []
                ref_validation_meta: dict[str, Any] = {
                    "classification": "not_evaluated",
                    "explanation": "No independent reference implementation was supplied.",
                    "referenceSourceHash": None,
                    "candidateSourceHash": source_hash,
                    "referenceExecution": None,
                    "mutantTarget": None,
                    "mutantCounts": _summarize_mutant_counts([]),
                }

                if oracle_code:
                    ref_hash = hashlib.sha256(oracle_code.encode("utf-8")).hexdigest()
                    ref_harness = build_hypothesis_harness(
                        function_name=fn_ev.name,
                        is_async=fn_ev.is_async,
                        strategies=strategies,
                        assertion_expr=compiled.assertion_expr,
                        expected_behavior=prop.expected_behavior,
                        max_examples=config.max_examples,
                        deadline_ms=config.deadline_ms,
                        precondition_exprs=precondition_exprs,
                        oracle_source=None,
                        expected_exception=compiled.expected_exception,
                        exception_condition_expr=compiled.exception_condition_expr,
                    )
                    ref_req = WorkerExecutionRequest(
                        execution_id=new_uuid(),
                        verification_run_id=verification_run_id,
                        source_code=oracle_code,
                        harness_code=ref_harness,
                    )
                    ref_status_str = "error"
                    ref_worker_status = "error"
                    ref_executed = 0
                    ref_passed = 0
                    ref_timed_out = False
                    ref_resource_exceeded = False
                    ref_exec_info: dict[str, Any]
                    try:
                        ref_resp = await self._worker.execute(ref_req, limits=limits)
                        ref_status_str = ref_resp.test_status
                        ref_worker_status = ref_resp.worker_status
                        ref_executed = ref_resp.tests_executed
                        ref_passed = ref_resp.tests_passed
                        ref_timed_out = ref_resp.timed_out
                        ref_resource_exceeded = ref_resp.resource_limit_exceeded
                        ref_exec_info = {
                            "executionId": ref_resp.execution_id,
                            "workerStatus": ref_resp.worker_status,
                            "testStatus": ref_resp.test_status,
                            "testsExecuted": ref_resp.tests_executed,
                            "testsPassed": ref_resp.tests_passed,
                            "testsFailed": ref_resp.tests_failed,
                            "timedOut": ref_resp.timed_out,
                            "resourceLimitExceeded": ref_resp.resource_limit_exceeded,
                            "failureCategory": ref_resp.failure_category,
                            "counterexample": ref_resp.counterexample.model_dump()
                            if ref_resp.counterexample
                            else None,
                        }
                    except WorkerExecutionError as exc:
                        ref_exec_info = {
                            "workerStatus": "error",
                            "testStatus": "error",
                            "testsExecuted": 0,
                            "error": str(exc),
                        }

                    if (
                        config.run_mutations
                        and ref_status_str == "passed"
                        and ref_worker_status == "completed"
                        and not ref_timed_out
                        and not ref_resource_exceeded
                    ):
                        mut_outcomes = await execute_mutations(
                            worker_client=self._worker,
                            verification_run_id=verification_run_id,
                            source_code=oracle_code,
                            function_name=fn_ev.name,
                            harness_code=ref_harness,
                            limits=limits,
                            source_hash=ref_hash,
                            max_mutations=settings.mutation_max_executions,
                        )
                        mutation_items = [
                            MutationOutcomeResponse(
                                operator=m.operator,
                                description=m.description,
                                line_number=m.line_number,
                                status=m.status.value,
                                detail=m.detail,
                            )
                            for m in mut_outcomes
                        ]
                        ref_validation_meta["mutantHashes"] = [m.source_hash for m in mut_outcomes]

                    soundness_cls, soundness_expl = _classify_property_soundness(
                        has_reference_oracle=True,
                        ref_status=ref_status_str,
                        ref_tests_executed=ref_executed,
                        run_mutations=config.run_mutations,
                        mutant_outcomes=mutation_items,
                        ref_worker_status=ref_worker_status,
                        ref_tests_passed=ref_passed,
                        ref_timed_out=ref_timed_out,
                        ref_resource_limit_exceeded=ref_resource_exceeded,
                    )
                    ref_validation_meta.update(
                        {
                            "classification": soundness_cls,
                            "explanation": soundness_expl,
                            "referenceSourceHash": ref_hash,
                            "referenceExecution": ref_exec_info,
                            "mutantTarget": "reference" if config.run_mutations else None,
                            "mutantCounts": _summarize_mutant_counts(mutation_items),
                        }
                    )
                elif config.run_mutations and detailed_status == "passed":
                    mut_outcomes = await execute_mutations(
                        worker_client=self._worker,
                        verification_run_id=verification_run_id,
                        source_code=source_code,
                        function_name=fn_ev.name,
                        harness_code=harness_code,
                        limits=limits,
                        source_hash=source_hash,
                        max_mutations=settings.mutation_max_executions,
                    )
                    mutation_items = [
                        MutationOutcomeResponse(
                            operator=m.operator,
                            description=m.description,
                            line_number=m.line_number,
                            status=m.status.value,
                            detail=m.detail,
                        )
                        for m in mut_outcomes
                    ]
                    ref_validation_meta["mutantTarget"] = "candidate"
                    ref_validation_meta["mutantHashes"] = [m.source_hash for m in mut_outcomes]
                    ref_validation_meta["mutantCounts"] = _summarize_mutant_counts(mutation_items)

                exec_meta: dict[str, Any] = {
                    "detailedStatus": detailed_status,
                    "failureCategory": worker_resp.failure_category,
                    "timedOut": worker_resp.timed_out,
                    "resourceLimitExceeded": worker_resp.resource_limit_exceeded,
                    "workerVersion": worker_resp.worker_version,
                    "hypothesisVersion": worker_resp.hypothesis_version,
                    "pythonVersion": worker_resp.python_version,
                    "compilerVersion": PROPERTY_COMPILER_VERSION,
                    "harnessVersion": HARNESS_VERSION,
                    "sourceHash": source_hash,
                    "stdoutPreview": worker_resp.stdout[:1000],
                    "stderrPreview": worker_resp.stderr[:1000],
                    "reproducibility": {
                        **worker_resp.reproducibility,
                        "hostPythonVersion": platform.python_version(),
                        "hostHypothesisVersion": hypothesis.__version__,
                        "strategies": [
                            {
                                "parameter": s.parameter_name,
                                "method": s.method,
                                "assumptions": s.assumptions,
                            }
                            for s in strategies
                        ],
                    },
                    "oracleExecuted": bool(oracle_code),
                    "referenceValidation": ref_validation_meta,
                    "nonCompilablePreconditions": non_compilable_preconditions,
                    "scientificInterpretation": (
                        "Experimental consistency observed across finite Hypothesis inputs; "
                        "not proof of universal correctness."
                    ),
                    "mutations": [m.model_dump(by_alias=True) for m in mutation_items],
                }

                failure_summary = (
                    worker_resp.counterexample.failure_message
                    if worker_resp.counterexample
                    else (worker_resp.stderr[:500] if db_status == "error" else None)
                )

                exec_rec = await exec_repo.create(
                    run_id=verification_run_id,
                    property_id=prop.id,
                    framework="hypothesis",
                    status=db_status,
                    examples_executed=worker_resp.tests_executed,
                    examples_passed=worker_resp.tests_passed,
                    examples_failed=worker_resp.tests_failed,
                    examples_skipped=worker_resp.tests_skipped,
                    execution_errors=1 if db_status == "error" else 0,
                    duration_ms=worker_resp.duration_ms,
                    failure_summary=failure_summary,
                    execution_metadata=exec_meta,
                )

                defect_responses: list[DiscoveredDefectResponse] = []
                ce_responses: list[CounterexampleResponse] = []

                if detailed_status == "failed" and worker_resp.counterexample is not None:
                    ce = worker_resp.counterexample
                    defect_rec = await defect_repo.create(
                        run_id=verification_run_id,
                        property_id=prop.id,
                        test_execution_id=exec_rec.id,
                        defect_category=worker_resp.failure_category or "property_violation",
                        summary=(
                            f"Property violation in '{fn_ev.name}': {ce.failure_message[:200]}"
                        ),
                        description=ce.failure_message,
                        severity="medium",
                        resolution_status="open",
                        source_location=prop.code_location,
                        diagnostic_info={"reproducibility": exec_meta["reproducibility"]},
                        is_simulated=False,
                    )
                    ce_rec = await ce_repo.create(
                        run_id=verification_run_id,
                        property_id=prop.id,
                        test_execution_id=exec_rec.id,
                        defect_id=defect_rec.id,
                        serialized_input=ce.inputs
                        if isinstance(ce.inputs, (dict, list))
                        else {"value": ce.inputs},
                        expected_behavior=ce.expected_behavior or prop.expected_behavior,
                        actual_behavior=repr(ce.observed_output)
                        if ce.observed_output is not None
                        else None,
                        failure_explanation=ce.failure_message,
                        reproduction_metadata={
                            "serializationIncomplete": ce.serialization_incomplete,
                            **exec_meta["reproducibility"],
                        },
                    )
                    defect_responses.append(
                        DiscoveredDefectResponse(
                            id=defect_rec.id,
                            verification_run_id=defect_rec.run_id,
                            property_id=defect_rec.property_id,
                            test_execution_id=defect_rec.test_execution_id,
                            defect_category=defect_rec.defect_category,
                            summary=defect_rec.summary,
                            description=defect_rec.description,
                            severity=defect_rec.severity,
                            resolution_status=defect_rec.resolution_status,
                            is_simulated=defect_rec.is_simulated,
                            discovered_at=defect_rec.discovered_at.isoformat(),
                        )
                    )
                    ce_responses.append(
                        CounterexampleResponse(
                            id=ce_rec.id,
                            verification_run_id=ce_rec.run_id,
                            property_id=ce_rec.property_id,
                            test_execution_id=ce_rec.test_execution_id,
                            defect_id=ce_rec.defect_id,
                            serialized_input=ce_rec.serialized_input,
                            expected_behavior=ce_rec.expected_behavior,
                            actual_behavior=ce_rec.actual_behavior,
                            failure_explanation=ce_rec.failure_explanation,
                            reproduction_metadata=ce_rec.reproduction_metadata,
                            discovered_at=ce_rec.discovered_at.isoformat(),
                        )
                    )
                    failed_count += 1
                elif detailed_status == "passed":
                    # Strict promotion criteria: structurally_valid + compiled + >=1 executed +
                    # 0 failed/skipped + completed worker + no timeout/resource error
                    eligible_for_promotion = (
                        latest_val is not None
                        and latest_val.structural_valid
                        and worker_resp.execution_id == exec_id
                        and worker_resp.worker_status == "completed"
                        and worker_resp.tests_executed >= 1
                        and worker_resp.tests_passed >= 1
                        and worker_resp.tests_failed == 0
                        and worker_resp.tests_skipped == 0
                        and not worker_resp.timed_out
                        and not worker_resp.resource_limit_exceeded
                    )
                    if eligible_for_promotion:
                        await prop_repo.update_status(
                            prop, current_status="experimentally_validated"
                        )
                    passed_count += 1
                else:
                    unsupported_or_error_count += 1

                items.append(
                    _to_execution_item(
                        exec_rec,
                        defects=defect_responses,
                        counterexamples=ce_responses,
                        mutations=mutation_items,
                    )
                )

            existing_stages = await stage_repo.list_by_run(verification_run_id)
            stage_attempt = sum(1 for s in existing_stages if s.stage_id == "property_testing") + 1
            await stage_repo.create(
                run_id=verification_run_id,
                stage_id="property_testing",
                attempt_number=stage_attempt,
                status="completed",
                message=(
                    f"Executed {len(items)} property test(s): {passed_count} passed, "
                    f"{failed_count} failed, {unsupported_or_error_count} unsupported/error."
                ),
                started_at=now_dt,
            )
            await run_repo.update_status(
                run,
                status=run.status,
                current_stage="property_testing",
            )
            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception("Execution persistence failed; transaction rolled back.")
            raise

        return ExecutionBatchResponse(
            verification_run_id=verification_run_id,
            executed_count=len(items),
            passed_count=passed_count,
            failed_count=failed_count,
            unsupported_or_error_count=unsupported_or_error_count,
            executions=items,
        )

    async def get_execution(
        self, session: AsyncSession, *, execution_id: str
    ) -> ExecutionResultItem:
        stmt = select(TestExecutionRecord).where(TestExecutionRecord.id == execution_id)
        rec = (await session.execute(stmt)).scalar_one_or_none()
        if rec is None:
            msg = f"Test execution '{execution_id}' was not found."
            raise ExecutionRecordNotFoundError(msg)

        ce_repo = CounterexampleRepository(session)
        ces = await ce_repo.list_by_execution(execution_id)
        ce_items = [
            CounterexampleResponse(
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
            for c in ces
        ]
        return _to_execution_item(rec, counterexamples=ce_items)

    async def list_for_run(
        self,
        session: AsyncSession,
        *,
        verification_run_id: str,
        limit: int = 20,
        offset: int = 0,
    ) -> ExecutionHistoryResponse:
        run_repo = VerificationRunRepository(session)
        if await run_repo.get_by_id(verification_run_id) is None:
            msg = f"Verification run '{verification_run_id}' was not found."
            raise ExecutionRunNotFoundError(msg)

        bounded_limit = max(1, min(limit, 100))
        bounded_offset = max(0, offset)
        stmt = (
            select(TestExecutionRecord)
            .where(TestExecutionRecord.run_id == verification_run_id)
            .order_by(TestExecutionRecord.executed_at.desc())
            .limit(bounded_limit)
            .offset(bounded_offset)
        )
        records = list((await session.execute(stmt)).scalars().all())
        return ExecutionHistoryResponse(
            verification_run_id=verification_run_id,
            count=len(records),
            executions=[_to_execution_item(r) for r in records],
        )

    async def get_counterexamples(
        self, session: AsyncSession, *, execution_id: str
    ) -> ExecutionCounterexamplesResponse:
        stmt = select(TestExecutionRecord).where(TestExecutionRecord.id == execution_id)
        if (await session.execute(stmt)).scalar_one_or_none() is None:
            msg = f"Test execution '{execution_id}' was not found."
            raise ExecutionRecordNotFoundError(msg)

        ce_repo = CounterexampleRepository(session)
        ces = await ce_repo.list_by_execution(execution_id)
        return ExecutionCounterexamplesResponse(
            execution_id=execution_id,
            count=len(ces),
            counterexamples=[
                CounterexampleResponse(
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
                for c in ces
            ],
        )
