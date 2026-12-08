"""Bounded, reproducible benchmark orchestration reusing existing CodeSentinel services."""

from __future__ import annotations

import importlib.metadata
import json
import logging
import platform
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from codesentinel.benchmark.datasets import (
    BenchmarkDatasetError,
    BenchmarkProblem,
    CandidateSample,
    DatasetMetadata,
    DatasetName,
    LoadedBenchmarkDataset,
    load_benchmark_dataset,
    load_candidate_samples,
)
from codesentinel.benchmark.evalplus_runner import (
    EvalPlusBaselineOutcome,
    run_evalplus_baseline,
    verify_counterexample_against_reference,
)
from codesentinel.benchmark.metrics import (
    CandidateEvaluationRecord,
    MarginalDefectEvidence,
    PropertySoundnessRecord,
    RatioMetric,
    ResultASummary,
    ResultBSummary,
    compute_result_a,
    compute_result_b,
    map_soundness_bucket,
)
from codesentinel.config import settings
from codesentinel.database.base import Base, utc_now
from codesentinel.database.repositories import (
    PropertyValidationRepository,
    SemanticPropertyRepository,
)
from codesentinel.execution.worker_client import (
    DockerWorkerClient,
    WorkerClient,
    WorkerExecutionError,
)
from codesentinel.llm.base import LLMProvider
from codesentinel.llm.errors import LLMError
from codesentinel.llm.factory import create_llm_provider
from codesentinel.llm.prompts import PROMPT_VERSION
from codesentinel.pipeline.analysis_service import AnalysisService
from codesentinel.pipeline.test_execution_service import TestExecutionService
from codesentinel.pipeline.verification_orchestrator import VerificationOrchestrationService
from codesentinel.schemas.executions import ExecutionConfigInput, OracleSourceInput
from codesentinel.schemas.verification import VerificationPipelineReport, VerificationRunRequest

logger = logging.getLogger(__name__)

DatasetSelection = Literal["humaneval-plus", "mbpp-plus", "all"]


class BenchmarkExperimentConfig(BaseModel):
    """Explicit, secret-free benchmark configuration persisted for reproducibility/replay."""

    experiment_id: str = Field(default_factory=lambda: f"bench_{uuid.uuid4().hex[:12]}")
    dataset: DatasetSelection = "all"
    limit: int | None = Field(default=None, ge=1)
    problem_id: str | None = None
    output_dir: str = "./benchmark-results"
    humaneval_path: str | None = None
    mbpp_path: str | None = None
    samples_path: str | None = None
    cache_dir: str = "data/benchmarks"
    allow_download: bool = True
    max_examples: int = Field(default=settings.hypothesis_default_max_examples, ge=1, le=200)
    deadline_ms: int = Field(default=settings.hypothesis_default_deadline_ms, ge=50, le=5000)
    max_execution_seconds: int = Field(default=settings.worker_timeout_seconds, ge=1, le=60)
    run_mutations: bool = True
    resume: bool = True
    hypothesis_seed: int | None = None
    llm_provider: str = settings.llm_provider
    llm_model: str = settings.gemini_model
    worker_image: str = settings.worker_image
    prompt_version: str = PROMPT_VERSION


class ProblemBenchmarkResult(BaseModel):
    """Per-problem benchmark execution summary."""

    dataset: DatasetName
    task_id: str
    entry_point: str
    reference_source_hash: str
    verification_run_id: str | None = None
    status: Literal["completed", "infrastructure_error"] = "completed"
    error_message: str | None = None
    property_records: list[PropertySoundnessRecord] = Field(default_factory=list)
    candidate_records: list[CandidateEvaluationRecord] = Field(default_factory=list)
    evalplus_outcomes: list[EvalPlusBaselineOutcome] = Field(default_factory=list)
    unsupported_or_inconclusive_reasons: list[str] = Field(default_factory=list)


class BenchmarkExperimentReport(BaseModel):
    """Complete versioned benchmark report returned by runner and serialized to JSON/HTML."""

    schema_version: str = "1.0.0"
    experiment_id: str
    started_at: str
    completed_at: str
    reproducibility: dict[str, Any]
    config: BenchmarkExperimentConfig
    datasets: dict[str, DatasetMetadata]
    malformed_dataset_records: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    is_partial: bool = False
    incomplete_reason: str | None = None
    problems_requested: int = 0
    problems_completed: int = 0
    problems_errored: int = 0
    result_a_by_dataset: dict[str, ResultASummary]
    result_a_combined: ResultASummary
    result_b_by_dataset: dict[str, ResultBSummary]
    result_b_combined: ResultBSummary
    problem_results: list[ProblemBenchmarkResult] = Field(default_factory=list)
    unsupported_or_inconclusive_cases: list[dict[str, Any]] = Field(default_factory=list)
    scientific_limitations: list[str] = Field(default_factory=list)


def _package_versions() -> dict[str, str]:
    pkgs = ["fastapi", "pydantic", "hypothesis", "google-genai", "sqlalchemy", "httpx", "alembic"]
    out: dict[str, str] = {}
    for pkg in pkgs:
        try:
            out[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            out[pkg] = "not_installed"
    return out


def _extract_property_records(
    dataset: DatasetName,
    problem: BenchmarkProblem,
    report: VerificationPipelineReport,
) -> tuple[list[PropertySoundnessRecord], list[str]]:
    val_by_prop = {v.property_id: v for v in report.validations}
    exec_by_prop = {e.property_id: e for e in report.executions if e.property_id}
    records: list[PropertySoundnessRecord] = []
    reasons: list[str] = list(report.unsupported_or_inconclusive)

    for prop in report.properties:
        val = val_by_prop.get(prop.id)
        val_status = val.resulting_status if val else prop.current_status
        exe = exec_by_prop.get(prop.id)
        meta = (exe.execution_metadata or {}) if exe else {}
        ref_val = meta.get("referenceValidation") or {}

        soundness = str(ref_val.get("classification") or "not_evaluated")
        bucket = map_soundness_bucket(
            validation_status=val_status,
            property_soundness=soundness,
            execution_status=exe.detailed_status if exe else None,
        )

        ref_exec_info = ref_val.get("referenceExecution") or {}
        ref_exec = int(ref_exec_info.get("testsExecuted") or 0)
        ref_fail = int(ref_exec_info.get("testsFailed") or 0)
        ref_clean = (
            ref_exec_info.get("workerStatus") == "completed"
            and not ref_exec_info.get("timedOut", False)
            and not ref_exec_info.get("resourceLimitExceeded", False)
            and ref_exec > 0
        )
        if soundness != "not_evaluated" and ref_clean:
            ref_fpr = RatioMetric.from_counts(ref_fail, ref_exec)
        else:
            ref_fpr = RatioMetric.from_counts(
                0,
                0,
                na_reason="No completed reference execution examples recorded.",
            )

        mut_counts = ref_val.get("mutantCounts") or {}
        mut_gen = int(mut_counts.get("generated") or len(exe.mutations if exe else []))
        mut_eval = int(mut_counts.get("evaluated") or 0)
        mut_killed = int(mut_counts.get("killed") or 0)
        mut_survived = int(mut_counts.get("survived") or 0)
        mut_equiv = int(mut_counts.get("equivalentSuspected") or 0)
        mut_inconc = int(mut_counts.get("inconclusive") or 0)
        mut_other_excluded = max(0, mut_gen - (mut_eval + mut_equiv + mut_inconc))

        kill_rate = RatioMetric.from_counts(
            mut_killed,
            mut_eval,
            na_reason="No usable non-equivalent mutants evaluated.",
        )

        detail = str(ref_val.get("explanation") or "")
        if not detail and val and val.rejection_reason:
            detail = val.rejection_reason
        if bucket in {"unsupported", "inconclusive"} and detail:
            reasons.append(f"{problem.task_id}/{prop.id}: {detail}")

        records.append(
            PropertySoundnessRecord(
                dataset=dataset,
                problem_id=problem.task_id,
                property_id=prop.id,
                function_name=prop.function_name or problem.entry_point,
                formal_expression=prop.formal_representation or prop.expected_behavior,
                validation_status=val_status,
                property_soundness=soundness,
                soundness_bucket=bucket,
                reference_examples_executed=ref_exec,
                reference_examples_failed=ref_fail,
                reference_false_positive_rate=ref_fpr,
                mutants_generated=mut_gen,
                mutants_evaluated=mut_eval,
                mutants_killed=mut_killed,
                mutants_survived=mut_survived,
                mutants_equivalent_suspected=mut_equiv,
                mutants_inconclusive_or_unsupported=mut_inconc + mut_other_excluded,
                mutation_kill_rate=kill_rate,
                detail=detail,
            )
        )
    return records, reasons


class BenchmarkRunner:
    """Orchestrates reproducible HumanEval+ and MBPP+ benchmark experiments."""

    def __init__(
        self,
        *,
        llm_provider: LLMProvider | None = None,
        worker_client: WorkerClient | None = None,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        progress_callback: Callable[[str], None] | None = None,
    ) -> None:
        self._llm_provider = llm_provider
        self._worker_client = worker_client
        self._session_factory = session_factory
        self._progress = progress_callback or (lambda msg: None)

    async def _evaluate_candidate(
        self,
        *,
        session: AsyncSession,
        worker: WorkerClient,
        dataset: DatasetName,
        problem: BenchmarkProblem,
        sample: CandidateSample,
        ref_report: VerificationPipelineReport,
        sound_property_ids: set[str],
        config: BenchmarkExperimentConfig,
    ) -> tuple[CandidateEvaluationRecord, EvalPlusBaselineOutcome]:
        baseline = await run_evalplus_baseline(
            worker_client=worker,
            problem=problem,
            candidate_source=sample.source_code,
            run_id=f"{config.experiment_id}_{problem.task_id}",
        )

        # Clone validated (sound) properties onto an isolated VerificationRun for candidate
        analysis_svc = AnalysisService()
        cand_run = await analysis_svc.analyze_and_persist(
            session,
            project_name=f"bench_cand_{dataset}_{problem.task_id}",
            source_code=sample.source_code,
            language="python",
            file_name=f"{problem.entry_point}.py",
        )
        if not cand_run.syntax_validation.is_valid:
            return (
                CandidateEvaluationRecord(
                    dataset=dataset,
                    problem_id=problem.task_id,
                    candidate_id=sample.candidate_id,
                    candidate_source_hash=sample.source_hash,
                    detected_by_original_tests=baseline.detected_by_base,
                    detected_by_evalplus=baseline.detected_by_evalplus,
                    detected_by_codesentinel=False,
                    false_positive_by_codesentinel=False,
                    inconclusive=baseline.inconclusive,
                    inconclusive_reason="Candidate has invalid Python syntax.",
                    classification="detected_only_by_evalplus"
                    if baseline.detected_by_evalplus
                    else "missed_by_both",
                ),
                baseline,
            )

        prop_repo = SemanticPropertyRepository(session)
        val_repo = PropertyValidationRepository(session)
        cloned_prop_ids: list[str] = []
        source_prop_by_cloned_id: dict[str, str] = {}

        for prop in ref_report.properties:
            if prop.id not in sound_property_ids:
                continue
            created = await prop_repo.create(
                run_id=cand_run.run_id,
                function_name=prop.function_name,
                code_location=prop.code_location,
                category=prop.category,
                description=prop.description,
                preconditions=json.dumps(prop.preconditions) if prop.preconditions else None,
                expected_behavior=prop.expected_behavior,
                formal_representation=prop.formal_representation,
                generation_source="benchmark_validated_property",
                explanation=prop.explanation,
                current_status="structurally_valid",
                property_metadata={"sourcePropertyId": prop.id},
            )
            await val_repo.create(
                property_id=created.id,
                validation_method="phase9c_reused_validated_property",
                resulting_status="structurally_valid",
                structural_valid=True,
                reference_oracle_valid=True,
                execution_valid=False,
                evidence=f"Reused sound property {prop.id} from Result A reference validation.",
            )
            cloned_prop_ids.append(created.id)
            source_prop_by_cloned_id[created.id] = prop.id

        if not cloned_prop_ids:
            cls: Literal[
                "detected_by_both",
                "detected_only_by_codesentinel",
                "detected_only_by_evalplus",
                "missed_by_both",
                "inconclusive",
            ]
            if baseline.inconclusive:
                cls = "inconclusive"
            elif baseline.detected_by_evalplus:
                cls = "detected_only_by_evalplus"
            else:
                cls = "missed_by_both"
            return (
                CandidateEvaluationRecord(
                    dataset=dataset,
                    problem_id=problem.task_id,
                    candidate_id=sample.candidate_id,
                    candidate_source_hash=sample.source_hash,
                    detected_by_original_tests=baseline.detected_by_base,
                    detected_by_evalplus=baseline.detected_by_evalplus,
                    detected_by_codesentinel=False,
                    false_positive_by_codesentinel=False,
                    inconclusive=baseline.inconclusive,
                    inconclusive_reason=(
                        "No sound properties were available to test candidate."
                        if not baseline.inconclusive
                        else baseline.failure_detail
                    ),
                    classification=cls,
                ),
                baseline,
            )

        exec_svc = TestExecutionService(worker)
        batch = await exec_svc.execute_for_run(
            session,
            verification_run_id=cand_run.run_id,
            property_ids=cloned_prop_ids,
            execution_config=ExecutionConfigInput(
                max_examples=config.max_examples,
                deadline_ms=config.deadline_ms,
                max_execution_seconds=config.max_execution_seconds,
                run_mutations=False,
            ),
            oracle_source=OracleSourceInput(
                oracle_type="reference_implementation",
                source=f"evalplus:{dataset}:{problem.task_id}",
                reference_code=problem.reference_source,
            ),
        )

        evidences: list[MarginalDefectEvidence] = []
        confirmed_defect = False
        false_positive = False
        any_exec_inconclusive = baseline.inconclusive

        for item in batch.executions:
            orig_prop_id = source_prop_by_cloned_id.get(
                item.property_id or "", item.property_id or ""
            )
            if item.status in {"error", "timeout", "unsupported", "inconclusive"}:
                any_exec_inconclusive = True
                continue
            if item.status != "failed" or not item.counterexamples:
                continue

            ce = item.counterexamples[0]
            disagree = await verify_counterexample_against_reference(
                worker_client=worker,
                problem=problem,
                candidate_source=sample.source_code,
                serialized_input=ce.serialized_input,
                run_id=cand_run.run_id,
            )
            if disagree.inconclusive:
                any_exec_inconclusive = True
                continue

            if disagree.disagrees:
                confirmed_defect = True
                ev_cls = (
                    "detected_only_by_codesentinel"
                    if not baseline.detected_by_evalplus
                    else "detected_by_both"
                )
            else:
                if not baseline.detected_by_evalplus:
                    false_positive = True
                ev_cls = "false_positive_candidate_agrees_with_reference"

            evidences.append(
                MarginalDefectEvidence(
                    dataset=dataset,
                    problem_id=problem.task_id,
                    candidate_id=sample.candidate_id,
                    candidate_source_hash=sample.source_hash,
                    property_id=orig_prop_id,
                    counterexample_input=ce.serialized_input,
                    reference_result=disagree.reference_output,
                    candidate_result=disagree.candidate_output,
                    evalplus_detected=baseline.detected_by_evalplus,
                    codesentinel_detected=disagree.disagrees,
                    classification=ev_cls,
                    evidence_provenance=(
                        f"run={cand_run.run_id};execution={item.execution_id};"
                        f"counterexample={ce.id}"
                    ),
                )
            )

        if baseline.inconclusive or (any_exec_inconclusive and not confirmed_defect):
            final_cls: Literal[
                "detected_by_both",
                "detected_only_by_codesentinel",
                "detected_only_by_evalplus",
                "missed_by_both",
                "inconclusive",
            ] = "inconclusive"
            is_inconc = True
        elif baseline.detected_by_evalplus and confirmed_defect:
            final_cls = "detected_by_both"
            is_inconc = False
        elif confirmed_defect and not baseline.detected_by_evalplus:
            final_cls = "detected_only_by_codesentinel"
            is_inconc = False
        elif baseline.detected_by_evalplus:
            final_cls = "detected_only_by_evalplus"
            is_inconc = False
        else:
            final_cls = "missed_by_both"
            is_inconc = False

        return (
            CandidateEvaluationRecord(
                dataset=dataset,
                problem_id=problem.task_id,
                candidate_id=sample.candidate_id,
                candidate_source_hash=sample.source_hash,
                detected_by_original_tests=baseline.detected_by_base,
                detected_by_evalplus=baseline.detected_by_evalplus,
                detected_by_codesentinel=confirmed_defect,
                false_positive_by_codesentinel=false_positive,
                inconclusive=is_inconc,
                inconclusive_reason=baseline.failure_detail if baseline.inconclusive else None,
                classification=final_cls,
                property_evidences=evidences,
            ),
            baseline,
        )

    async def run(self, config: BenchmarkExperimentConfig) -> BenchmarkExperimentReport:
        """Execute a bounded, checkpointed benchmark experiment."""
        started_at = utc_now().isoformat()
        output_path = Path(config.output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        # Save secret-free experiment config
        config_file = output_path / "experiment_config.json"
        config_file.write_text(config.model_dump_json(indent=2), encoding="utf-8")

        checkpoint_file = output_path / "checkpoint.json"
        checkpoint_by_key: dict[str, ProblemBenchmarkResult] = {}
        if config.resume and checkpoint_file.exists():
            try:
                raw_ckpt = json.loads(checkpoint_file.read_text(encoding="utf-8"))
                for item in raw_ckpt.get("problems", []):
                    parsed = ProblemBenchmarkResult.model_validate(item)
                    if parsed.status == "completed":
                        checkpoint_by_key[f"{parsed.dataset}:{parsed.task_id}"] = parsed
            except Exception as exc:
                logger.warning("Ignoring corrupt checkpoint %s: %s", checkpoint_file, exc)

        # Load requested datasets
        target_datasets: list[DatasetName] = (
            ["humaneval-plus", "mbpp-plus"] if config.dataset == "all" else [config.dataset]
        )
        loaded_datasets: dict[DatasetName, LoadedBenchmarkDataset] = {}
        for ds_name in target_datasets:
            local_p = (
                Path(config.humaneval_path)
                if ds_name == "humaneval-plus" and config.humaneval_path
                else Path(config.mbpp_path)
                if ds_name == "mbpp-plus" and config.mbpp_path
                else None
            )
            loaded_datasets[ds_name] = load_benchmark_dataset(
                ds_name,
                local_path=local_p,
                cache_dir=Path(config.cache_dir),
                allow_download=config.allow_download,
            )

        # Select bounded problem list
        selected: list[tuple[DatasetName, BenchmarkProblem]] = []
        all_problems_by_id: dict[str, BenchmarkProblem] = {}
        for ds_name, loaded in loaded_datasets.items():
            for p in loaded.problems:
                all_problems_by_id[p.task_id] = p
                if config.problem_id and p.task_id != config.problem_id:
                    continue
                selected.append((ds_name, p))

        if config.limit is not None:
            selected = selected[: config.limit]

        if not selected:
            raise BenchmarkDatasetError(
                f"No benchmark problems matched dataset={config.dataset!r}, "
                f"problem_id={config.problem_id!r}."
            )

        # Load external candidate samples if provided
        samples_by_task: dict[str, list[CandidateSample]] = {}
        samples_supplied = config.samples_path is not None
        if config.samples_path is not None:
            samples = load_candidate_samples(
                Path(config.samples_path),
                problems_by_id=all_problems_by_id,
            )
            for s in samples:
                samples_by_task.setdefault(s.task_id, []).append(s)

        # Initialize isolated DB session factory if caller didn't inject one
        engine = None
        session_factory = self._session_factory
        if session_factory is None:
            db_path = output_path / "benchmark_state.db"
            engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            session_factory = async_sessionmaker(engine, expire_on_commit=False)

        llm = self._llm_provider or create_llm_provider()
        worker = self._worker_client or DockerWorkerClient()
        orchestrator = VerificationOrchestrationService(provider=llm, worker_client=worker)

        results: list[ProblemBenchmarkResult] = []
        try:
            for idx, (ds_name, problem) in enumerate(selected, start=1):
                key = f"{ds_name}:{problem.task_id}"
                if key in checkpoint_by_key:
                    self._progress(f"[{idx}/{len(selected)}] Reusing checkpoint for {key}")
                    results.append(checkpoint_by_key[key])
                    continue

                self._progress(f"[{idx}/{len(selected)}] Evaluating {key} ({problem.entry_point})")
                try:
                    async with session_factory() as session:
                        req = VerificationRunRequest(
                            project_name=f"bench_{ds_name}_{problem.task_id}",
                            source_code=problem.reference_source,
                            language="python",
                            file_name=f"{problem.entry_point}.py",
                            function_names=[problem.entry_point],
                            execution_config=ExecutionConfigInput(
                                max_examples=config.max_examples,
                                deadline_ms=config.deadline_ms,
                                max_execution_seconds=config.max_execution_seconds,
                                run_mutations=config.run_mutations,
                            ),
                            oracle_source=OracleSourceInput(
                                oracle_type="reference_implementation",
                                source=f"evalplus:{ds_name}:{problem.task_id}",
                                reference_code=problem.reference_source,
                            ),
                        )
                        ref_report = await orchestrator.run_verification(session, request=req)
                        if ref_report.overall_outcome == "failed" and ref_report.error_message:
                            raise LLMError(ref_report.error_message)
                        prop_records, reasons = _extract_property_records(
                            ds_name, problem, ref_report
                        )
                        sound_ids = {
                            r.property_id for r in prop_records if r.soundness_bucket == "sound"
                        }

                        cand_records: list[CandidateEvaluationRecord] = []
                        ep_outcomes: list[EvalPlusBaselineOutcome] = []
                        for sample in samples_by_task.get(problem.task_id, []):
                            cand_rec, ep_out = await self._evaluate_candidate(
                                session=session,
                                worker=worker,
                                dataset=ds_name,
                                problem=problem,
                                sample=sample,
                                ref_report=ref_report,
                                sound_property_ids=sound_ids,
                                config=config,
                            )
                            cand_records.append(cand_rec)
                            ep_outcomes.append(ep_out)

                        await session.commit()

                    prob_res = ProblemBenchmarkResult(
                        dataset=ds_name,
                        task_id=problem.task_id,
                        entry_point=problem.entry_point,
                        reference_source_hash=problem.reference_source_hash,
                        verification_run_id=ref_report.run_id,
                        status="completed",
                        property_records=prop_records,
                        candidate_records=cand_records,
                        evalplus_outcomes=ep_outcomes,
                        unsupported_or_inconclusive_reasons=reasons,
                    )
                except (LLMError, WorkerExecutionError, Exception) as exc:
                    logger.warning("Infrastructure error on %s: %s", key, exc)
                    prob_res = ProblemBenchmarkResult(
                        dataset=ds_name,
                        task_id=problem.task_id,
                        entry_point=problem.entry_point,
                        reference_source_hash=problem.reference_source_hash,
                        status="infrastructure_error",
                        error_message=f"{type(exc).__name__}: {exc}",
                        unsupported_or_inconclusive_reasons=[
                            f"{problem.task_id}: infrastructure error ({type(exc).__name__}: {exc})"
                        ],
                    )

                results.append(prob_res)
                if prob_res.status == "completed":
                    checkpoint_by_key[key] = prob_res
                checkpoint_file.write_text(
                    json.dumps(
                        {
                            "experiment_id": config.experiment_id,
                            "updated_at": utc_now().isoformat(),
                            "problems": [r.model_dump() for r in checkpoint_by_key.values()],
                        },
                        indent=2,
                    ),
                    encoding="utf-8",
                )
        finally:
            if engine is not None:
                await engine.dispose()

        # Aggregate Result A and Result B strictly by dataset and combined
        result_a_by_ds: dict[str, ResultASummary] = {}
        result_b_by_ds: dict[str, ResultBSummary] = {}
        all_prop_records: list[PropertySoundnessRecord] = []
        all_cand_records: list[CandidateEvaluationRecord] = []
        inconc_cases: list[dict[str, Any]] = []

        for ds_name in target_datasets:
            ds_props: list[PropertySoundnessRecord] = []
            ds_cands: list[CandidateEvaluationRecord] = []
            for r in results:
                if r.dataset != ds_name:
                    continue
                ds_props.extend(r.property_records)
                ds_cands.extend(r.candidate_records)
                if r.status == "infrastructure_error" or r.unsupported_or_inconclusive_reasons:
                    inconc_cases.append(
                        {
                            "dataset": ds_name,
                            "task_id": r.task_id,
                            "status": r.status,
                            "reasons": r.unsupported_or_inconclusive_reasons,
                        }
                    )
            result_a_by_ds[ds_name] = compute_result_a(ds_name, ds_props)
            result_b_by_ds[ds_name] = compute_result_b(
                ds_name, ds_cands, samples_supplied=samples_supplied
            )
            all_prop_records.extend(ds_props)
            all_cand_records.extend(ds_cands)

        completed_count = sum(1 for r in results if r.status == "completed")
        errored_count = sum(1 for r in results if r.status == "infrastructure_error")
        total_available = sum(len(loaded.problems) for loaded in loaded_datasets.values())
        is_partial = errored_count > 0 or len(results) < total_available
        incomplete_reason: str | None = None
        if errored_count > 0:
            incomplete_reason = (
                f"{errored_count} problem(s) failed due to infrastructure/provider errors."
            )
        elif len(results) < total_available:
            incomplete_reason = (
                f"Bounded run: {len(results)} of {total_available} available problem(s) evaluated."
            )

        completed_at = utc_now().isoformat()
        return BenchmarkExperimentReport(
            experiment_id=config.experiment_id,
            started_at=started_at,
            completed_at=completed_at,
            reproducibility={
                "pythonVersion": platform.python_version(),
                "platform": platform.platform(),
                "packages": _package_versions(),
                "llmProvider": config.llm_provider,
                "llmModel": config.llm_model,
                "promptVersion": config.prompt_version,
                "workerImage": config.worker_image,
                "hypothesisSeed": config.hypothesis_seed,
                "guarantees": {
                    "metricAggregation": "deterministic",
                    "executionWithSavedProperties": "reproducible_within_sandbox_timeout",
                    "llmPropertyGeneration": "nondeterministic_repeatable_configuration",
                },
            },
            config=config,
            datasets={k: v.metadata for k, v in loaded_datasets.items()},
            malformed_dataset_records={
                k: v.malformed_records for k, v in loaded_datasets.items() if v.malformed_records
            },
            is_partial=is_partial,
            incomplete_reason=incomplete_reason,
            problems_requested=len(selected),
            problems_completed=completed_count,
            problems_errored=errored_count,
            result_a_by_dataset=result_a_by_ds,
            result_a_combined=compute_result_a("combined", all_prop_records),
            result_b_by_dataset=result_b_by_ds,
            result_b_combined=compute_result_b(
                "combined", all_cand_records, samples_supplied=samples_supplied
            ),
            problem_results=results,
            unsupported_or_inconclusive_cases=inconc_cases,
            scientific_limitations=[
                "Finite Hypothesis testing and finite mutation checks provide experimental "
                "evidence, not formal proof.",
                "Benchmark reference implementations are treated as experimental ground truth, "
                "not infallible specifications.",
                "LLM property generation is nondeterministic across runs even with "
                "identical settings.",
                "Candidate-level Result B deduplicates by "
                "(dataset, problem_id, candidate_source_hash); distinct defects within one "
                "candidate are collapsed in the primary count while preserved in "
                "property_evidences.",
            ],
        )
