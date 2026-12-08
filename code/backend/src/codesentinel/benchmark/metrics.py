"""Exact synopsis-aligned Result A and Result B metric calculations."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from codesentinel.benchmark.datasets import DatasetName


class RatioMetric(BaseModel):
    """Exact fraction with numerator, denominator, and N/A-safe percentage."""

    numerator: int = Field(ge=0)
    denominator: int = Field(ge=0)
    percentage: float | None = None
    display: str
    note: str | None = None

    @classmethod
    def from_counts(
        cls,
        numerator: int,
        denominator: int,
        *,
        na_reason: str = "Denominator is zero.",
    ) -> RatioMetric:
        if denominator <= 0:
            return cls(
                numerator=numerator,
                denominator=denominator,
                percentage=None,
                display=f"N/A ({numerator}/0)",
                note=na_reason,
            )
        pct = round((numerator / denominator) * 100.0, 2)
        return cls(
            numerator=numerator,
            denominator=denominator,
            percentage=pct,
            display=f"{pct:.2f}% ({numerator}/{denominator})",
        )


SoundnessBucket = Literal[
    "sound",
    "over_constrained",
    "under_constrained",
    "structurally_rejected",
    "unsupported",
    "inconclusive",
    "not_evaluated",
]


class PropertySoundnessRecord(BaseModel):
    """Per-property evidence record for Result A."""

    dataset: DatasetName
    problem_id: str
    property_id: str
    function_name: str
    formal_expression: str
    validation_status: str
    property_soundness: str
    soundness_bucket: SoundnessBucket
    reference_examples_executed: int = Field(ge=0, default=0)
    reference_examples_failed: int = Field(ge=0, default=0)
    reference_false_positive_rate: RatioMetric
    mutants_generated: int = Field(ge=0, default=0)
    mutants_evaluated: int = Field(ge=0, default=0)
    mutants_killed: int = Field(ge=0, default=0)
    mutants_survived: int = Field(ge=0, default=0)
    mutants_equivalent_suspected: int = Field(ge=0, default=0)
    mutants_inconclusive_or_unsupported: int = Field(ge=0, default=0)
    mutation_kill_rate: RatioMetric
    detail: str = ""


class ResultASummary(BaseModel):
    """Result A aggregation for a single dataset or combined benchmark."""

    scope: str
    total_generated_properties: int = Field(ge=0)
    evaluated_properties: int = Field(ge=0)
    sound_count: int = Field(ge=0)
    over_constrained_count: int = Field(ge=0)
    under_constrained_count: int = Field(ge=0)
    structurally_rejected_count: int = Field(ge=0)
    unsupported_count: int = Field(ge=0)
    inconclusive_count: int = Field(ge=0)
    not_evaluated_count: int = Field(ge=0)
    sound_rate: RatioMetric
    over_constrained_rate: RatioMetric
    under_constrained_rate: RatioMetric
    evaluation_coverage: RatioMetric


class MarginalDefectEvidence(BaseModel):
    """Traceable property-level + counterexample-level evidence for Result B."""

    dataset: DatasetName
    problem_id: str
    candidate_id: str
    candidate_source_hash: str
    property_id: str
    counterexample_input: object = None
    reference_result: object = None
    candidate_result: object = None
    evalplus_detected: bool
    codesentinel_detected: bool
    classification: str
    evidence_provenance: str


class CandidateEvaluationRecord(BaseModel):
    """Candidate-level deduplicated record keyed by (dataset, problem_id, candidate_source_hash)."""

    dataset: DatasetName
    problem_id: str
    candidate_id: str
    candidate_source_hash: str
    detected_by_original_tests: bool
    detected_by_evalplus: bool
    detected_by_codesentinel: bool
    false_positive_by_codesentinel: bool
    inconclusive: bool = False
    inconclusive_reason: str | None = None
    classification: Literal[
        "detected_by_both",
        "detected_only_by_codesentinel",
        "detected_only_by_evalplus",
        "missed_by_both",
        "inconclusive",
    ]
    property_evidences: list[MarginalDefectEvidence] = Field(default_factory=list)


class ResultBSummary(BaseModel):
    """Result B aggregation comparing CodeSentinel validated PBT vs. EvalPlus."""

    scope: str
    available: bool
    unavailable_reason: str | None = None
    deduplication_key: str = "(dataset, problem_id, candidate_source_hash)"
    total_candidate_submissions: int = Field(ge=0, default=0)
    deduplicated_candidates: int = Field(ge=0, default=0)
    inconclusive_candidates: int = Field(ge=0, default=0)
    detected_by_original_tests_count: int = Field(ge=0, default=0)
    detected_by_evalplus_count: int = Field(ge=0, default=0)
    detected_by_codesentinel_count: int = Field(ge=0, default=0)
    detected_by_both_count: int = Field(ge=0, default=0)
    marginal_defects_only_codesentinel_count: int = Field(ge=0, default=0)
    detected_only_by_evalplus_count: int = Field(ge=0, default=0)
    missed_by_both_count: int = Field(ge=0, default=0)
    true_positive_candidates: int = Field(ge=0, default=0)
    false_positive_candidates: int = Field(ge=0, default=0)
    true_negative_candidates: int = Field(ge=0, default=0)
    false_discovery_proportion: RatioMetric = Field(
        default_factory=lambda: RatioMetric.from_counts(0, 0, na_reason="No candidate samples.")
    )
    false_positive_rate: RatioMetric = Field(
        default_factory=lambda: RatioMetric.from_counts(0, 0, na_reason="No candidate samples.")
    )


def map_soundness_bucket(
    *,
    validation_status: str,
    property_soundness: str,
    execution_status: str | None = None,
) -> SoundnessBucket:
    """Map pipeline property/execution statuses to exact Result A buckets."""
    if validation_status == "rejected":
        return "structurally_rejected"
    if property_soundness == "validated_against_reference":
        return "sound"
    if property_soundness == "potentially_over_constrained":
        return "over_constrained"
    if property_soundness == "potentially_under_constrained":
        return "under_constrained"
    if property_soundness == "inconclusive":
        return "inconclusive"
    if execution_status in {"unsupported", "timeout", "error", "resource_limit_exceeded"}:
        return "unsupported" if execution_status == "unsupported" else "inconclusive"
    return "not_evaluated"


def compute_result_a(scope: str, records: list[PropertySoundnessRecord]) -> ResultASummary:
    """Compute Result A using the synopsis-approved evaluated-property denominator."""
    sound = sum(1 for r in records if r.soundness_bucket == "sound")
    over_c = sum(1 for r in records if r.soundness_bucket == "over_constrained")
    under_c = sum(1 for r in records if r.soundness_bucket == "under_constrained")
    rejected = sum(1 for r in records if r.soundness_bucket == "structurally_rejected")
    unsupported = sum(1 for r in records if r.soundness_bucket == "unsupported")
    inconclusive = sum(1 for r in records if r.soundness_bucket == "inconclusive")
    not_eval = sum(1 for r in records if r.soundness_bucket == "not_evaluated")

    total = len(records)
    evaluated = sound + over_c + under_c

    return ResultASummary(
        scope=scope,
        total_generated_properties=total,
        evaluated_properties=evaluated,
        sound_count=sound,
        over_constrained_count=over_c,
        under_constrained_count=under_c,
        structurally_rejected_count=rejected,
        unsupported_count=unsupported,
        inconclusive_count=inconclusive,
        not_evaluated_count=not_eval,
        sound_rate=RatioMetric.from_counts(
            sound, evaluated, na_reason="No evaluated properties available."
        ),
        over_constrained_rate=RatioMetric.from_counts(
            over_c, evaluated, na_reason="No evaluated properties available."
        ),
        under_constrained_rate=RatioMetric.from_counts(
            under_c, evaluated, na_reason="No evaluated properties available."
        ),
        evaluation_coverage=RatioMetric.from_counts(
            evaluated, total, na_reason="No properties were generated."
        ),
    )


def deduplicate_candidate_records(
    records: list[CandidateEvaluationRecord],
) -> list[CandidateEvaluationRecord]:
    """Deduplicate candidate evaluations by (dataset, problem_id, candidate_source_hash)."""
    merged: dict[tuple[str, str, str], CandidateEvaluationRecord] = {}
    for rec in records:
        key = (rec.dataset, rec.problem_id, rec.candidate_source_hash)
        if key not in merged:
            merged[key] = rec.model_copy(deep=True)
            continue
        existing = merged[key]
        existing.detected_by_original_tests = (
            existing.detected_by_original_tests or rec.detected_by_original_tests
        )
        existing.detected_by_evalplus = existing.detected_by_evalplus or rec.detected_by_evalplus
        existing.detected_by_codesentinel = (
            existing.detected_by_codesentinel or rec.detected_by_codesentinel
        )
        existing.false_positive_by_codesentinel = (
            existing.false_positive_by_codesentinel or rec.false_positive_by_codesentinel
        )
        existing.inconclusive = existing.inconclusive and rec.inconclusive
        existing.property_evidences.extend(rec.property_evidences)
        if existing.inconclusive:
            existing.classification = "inconclusive"
        elif existing.detected_by_evalplus and existing.detected_by_codesentinel:
            existing.classification = "detected_by_both"
        elif existing.detected_by_codesentinel and not existing.detected_by_evalplus:
            existing.classification = "detected_only_by_codesentinel"
        elif existing.detected_by_evalplus and not existing.detected_by_codesentinel:
            existing.classification = "detected_only_by_evalplus"
        else:
            existing.classification = "missed_by_both"
    return list(merged.values())


def compute_result_b(
    scope: str,
    records: list[CandidateEvaluationRecord],
    *,
    samples_supplied: bool,
) -> ResultBSummary:
    """Compute Result B with candidate-level deduplication and FDP/FPR separation."""
    if not samples_supplied:
        return ResultBSummary(
            scope=scope,
            available=False,
            unavailable_reason="No external candidate samples (--samples) were supplied.",
        )

    deduped = deduplicate_candidate_records(records)
    inconclusive = [r for r in deduped if r.inconclusive]
    conclusive = [r for r in deduped if not r.inconclusive]

    orig_count = sum(1 for r in conclusive if r.detected_by_original_tests)
    ep_count = sum(1 for r in conclusive if r.detected_by_evalplus)
    cs_count = sum(1 for r in conclusive if r.detected_by_codesentinel)
    both_count = sum(1 for r in conclusive if r.classification == "detected_by_both")
    marginal_count = sum(
        1 for r in conclusive if r.classification == "detected_only_by_codesentinel"
    )
    only_ep_count = sum(1 for r in conclusive if r.classification == "detected_only_by_evalplus")
    missed_count = sum(1 for r in conclusive if r.classification == "missed_by_both")

    tp = cs_count
    fp = sum(1 for r in conclusive if r.false_positive_by_codesentinel)
    # True negatives: candidates passing EvalPlus and not falsely flagged by CodeSentinel
    tn = sum(
        1
        for r in conclusive
        if (not r.detected_by_evalplus)
        and (not r.detected_by_codesentinel)
        and (not r.false_positive_by_codesentinel)
    )

    return ResultBSummary(
        scope=scope,
        available=True,
        total_candidate_submissions=len(records),
        deduplicated_candidates=len(deduped),
        inconclusive_candidates=len(inconclusive),
        detected_by_original_tests_count=orig_count,
        detected_by_evalplus_count=ep_count,
        detected_by_codesentinel_count=cs_count,
        detected_by_both_count=both_count,
        marginal_defects_only_codesentinel_count=marginal_count,
        detected_only_by_evalplus_count=only_ep_count,
        missed_by_both_count=missed_count,
        true_positive_candidates=tp,
        false_positive_candidates=fp,
        true_negative_candidates=tn,
        false_discovery_proportion=RatioMetric.from_counts(
            fp,
            tp + fp,
            na_reason="No CodeSentinel positive detections (TP + FP == 0).",
        ),
        false_positive_rate=RatioMetric.from_counts(
            fp,
            fp + tn,
            na_reason="No negative baseline candidates (FP + TN == 0).",
        ),
    )
