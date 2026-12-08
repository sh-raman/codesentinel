"""
General-purpose property validation engine.

Coordinates registered PropertyValidator layers in order, aggregates explainable
findings and limitations, and determines static status (`structurally_valid` or
`rejected`). Never marks a property `experimentally_validated` without runtime
execution evidence (Phase 6).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from codesentinel.validation.models import (
    AssumptionAssessment,
    TestabilityClassification,
    ValidationContext,
    ValidationFinding,
    ValidatorOutcomeStatus,
    ValidatorResult,
)
from codesentinel.validation.registry import ValidatorRegistry
from codesentinel.validation.validators.assumption import AssumptionValidator
from codesentinel.validation.validators.consistency import ConsistencyValidator
from codesentinel.validation.validators.mutation import MutationValidator
from codesentinel.validation.validators.reference_oracle import ReferenceOracleValidator
from codesentinel.validation.validators.source_evidence import SourceEvidenceValidator
from codesentinel.validation.validators.structural import StructuralValidator
from codesentinel.validation.validators.testability import TestabilityValidator

ENGINE_VERSION = "1.0.0"


def build_default_registry() -> ValidatorRegistry:
    """Create the default ordered registry of general-purpose validators."""
    registry = ValidatorRegistry()
    registry.register(StructuralValidator())
    registry.register(SourceEvidenceValidator())
    registry.register(AssumptionValidator())
    registry.register(ConsistencyValidator())
    registry.register(TestabilityValidator())
    registry.register(ReferenceOracleValidator())
    registry.register(MutationValidator())
    return registry


@dataclass(frozen=True)
class PropertyValidationEvaluation:
    """Complete explainable evaluation produced by PropertyValidationEngine."""

    property_id: str
    verification_run_id: str
    overall_status: str  # structurally_valid | rejected
    structural_valid: bool
    reference_oracle_valid: bool | None
    execution_valid: bool
    validation_summary: dict[str, str]
    findings: list[ValidationFinding] = field(default_factory=list)
    supporting_evidence: list[str] = field(default_factory=list)
    unsupported_assumptions: list[str] = field(default_factory=list)
    assumption_assessments: list[AssumptionAssessment] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    testability: str = TestabilityClassification.INSUFFICIENT_INFORMATION.value
    mutation_plan: dict[str, Any] = field(default_factory=dict)
    experimental_validation: dict[str, str] = field(default_factory=dict)
    validator_results: list[ValidatorResult] = field(default_factory=list)
    rejection_reason: str | None = None


class PropertyValidationEngine:
    """Executes registered validators and synthesizes an explainable result."""

    def __init__(self, registry: ValidatorRegistry | None = None) -> None:
        self._registry = registry or build_default_registry()

    def evaluate(self, context: ValidationContext) -> PropertyValidationEvaluation:
        results: list[ValidatorResult] = []
        summary: dict[str, str] = {}
        findings: list[ValidationFinding] = []
        supporting: list[str] = []
        unsupported: list[str] = []
        assessments: list[AssumptionAssessment] = []
        limitations: list[str] = []

        testability_cls = TestabilityClassification.INSUFFICIENT_INFORMATION.value
        mutation_plan: dict[str, Any] = {}
        oracle_valid: bool | None = None

        for validator in self._registry.get_validators():
            if not validator.is_applicable(context):
                res = ValidatorResult(
                    validator_name=validator.name,
                    validator_version=validator.version,
                    applicable=False,
                    status=ValidatorOutcomeStatus.NOT_APPLICABLE,
                )
            else:
                res = validator.validate(context)

            results.append(res)
            findings.extend(res.findings)
            supporting.extend(res.supporting_evidence)
            unsupported.extend(res.unsupported_assumptions)
            assessments.extend(res.assumption_assessments)
            limitations.extend(res.limitations)

            if validator.name == "testability":
                testability_cls = str(
                    res.metadata.get("classification")
                    or TestabilityClassification.INSUFFICIENT_INFORMATION.value
                )
                summary["testability"] = testability_cls
            else:
                summary[validator.name] = res.status.value

            if validator.name == "reference_oracle":
                oracle_valid = res.metadata.get("referenceOracleValid")
            if validator.name == "mutation":
                mutation_plan = dict(res.metadata)

        # Determine overall static status
        failed_results = [r for r in results if r.status == ValidatorOutcomeStatus.FAILED]
        structural_res = next((r for r in results if r.validator_name == "structural"), None)
        structural_valid = (
            structural_res is not None and structural_res.status != ValidatorOutcomeStatus.FAILED
        )

        if failed_results:
            overall_status = "rejected"
            failed_msgs = [
                f.explanation for f in findings if f.result == ValidatorOutcomeStatus.FAILED
            ]
            rejection_reason = (
                "; ".join(failed_msgs)
                if failed_msgs
                else "Failed required static validation checks."
            )
        else:
            overall_status = "structurally_valid"
            rejection_reason = None

        return PropertyValidationEvaluation(
            property_id=context.property_id,
            verification_run_id=context.verification_run_id,
            overall_status=overall_status,
            structural_valid=structural_valid,
            reference_oracle_valid=oracle_valid,
            execution_valid=False,  # Runtime execution is strictly Phase 6
            validation_summary=summary,
            findings=findings,
            supporting_evidence=list(dict.fromkeys(supporting)),
            unsupported_assumptions=list(dict.fromkeys(unsupported)),
            assumption_assessments=assessments,
            limitations=list(dict.fromkeys(limitations)),
            testability=testability_cls,
            mutation_plan=mutation_plan,
            experimental_validation={
                "status": "not_performed",
                "reason": "Isolated runtime execution is not yet available (Phase 6).",
            },
            validator_results=results,
            rejection_reason=rejection_reason,
        )
