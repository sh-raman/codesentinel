"""Shared domain models, enums, and contracts for Phase 5 property validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ValidatorOutcomeStatus(StrEnum):
    """Outcome of an individual validator execution."""

    PASSED = "passed"
    WARNING = "warning"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"
    PENDING = "pending"
    NOT_APPLICABLE = "not_applicable"


class FindingSeverity(StrEnum):
    """Severity levels for individual validation findings."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AssumptionClassification(StrEnum):
    """Classification of an LLM-stated assumption against static evidence."""

    SUPPORTED = "supported"
    PARTIALLY_SUPPORTED = "partially_supported"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"
    CONTRADICTED = "contradicted"


class TestabilityClassification(StrEnum):
    """Controlled classification of whether a property can be tested in Phase 6."""

    __test__ = False

    DIRECTLY_TESTABLE = "directly_testable"
    TESTABLE_WITH_PRECONDITIONS = "testable_with_preconditions"
    REQUIRES_REFERENCE_ORACLE = "requires_reference_oracle"
    REQUIRES_EXTERNAL_FIXTURE = "requires_external_fixture"
    REQUIRES_RUNTIME_OBSERVATION = "requires_runtime_observation"
    NOT_CURRENTLY_TESTABLE = "not_currently_testable"
    INSUFFICIENT_INFORMATION = "insufficient_information"


@dataclass(frozen=True)
class ReferenceOracleSpec:
    """Optional independent oracle metadata supplied by a user or teacher."""

    oracle_type: str  # specification | reference_implementation | expected_dataset | contract
    source: str
    description: str | None = None
    is_independent: bool = True


@dataclass(frozen=True)
class SiblingPropertySummary:
    """Lightweight representation of another property on the same run for consistency checks."""

    property_id: str
    function_name: str | None
    category: str
    description: str
    expected_behavior: str
    preconditions: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ValidationFinding:
    """Explainable finding produced by a validator."""

    finding_id: str
    validator_name: str
    severity: FindingSeverity
    result: ValidatorOutcomeStatus
    explanation: str
    evidence: str | None = None
    source_location: str | None = None
    recommended_action: str | None = None


@dataclass(frozen=True)
class AssumptionAssessment:
    """Classification result for a single LLM assumption."""

    assumption: str
    classification: AssumptionClassification
    reason: str


@dataclass(frozen=True)
class MutationCandidate:
    """Syntactically validated mutation candidate (not executed in Phase 5)."""

    operator: str
    description: str
    line_number: int
    mutated_syntax_valid: bool
    status: str = "pending_isolated_execution"


@dataclass(frozen=True)
class ValidationContext:
    """Complete input context passed to every validator."""

    property_id: str
    verification_run_id: str
    function_name: str | None
    code_location: str | None
    category: str
    description: str
    preconditions: list[str]
    expected_behavior: str
    formal_representation: str | None
    explanation: str
    assumptions: list[str]
    source_evidence: list[str]
    current_status: str
    source_code: str
    ast_payload: dict[str, Any]
    sibling_properties: list[SiblingPropertySummary] = field(default_factory=list)
    reference_oracle: ReferenceOracleSpec | None = None


@dataclass(frozen=True)
class ValidatorResult:
    """Normalized output returned by a single PropertyValidator."""

    validator_name: str
    validator_version: str
    applicable: bool
    status: ValidatorOutcomeStatus
    findings: list[ValidationFinding] = field(default_factory=list)
    supporting_evidence: list[str] = field(default_factory=list)
    unsupported_assumptions: list[str] = field(default_factory=list)
    assumption_assessments: list[AssumptionAssessment] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
