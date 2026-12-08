"""Pydantic v2 request and response schemas for Phase 5 property validation."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class _ValidationSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class ReferenceOracleInput(_ValidationSchema):
    """Optional independent reference oracle metadata supplied by the caller."""

    oracle_type: Literal[
        "specification", "reference_implementation", "expected_dataset", "contract"
    ] = Field(alias="oracleType")
    source: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=1000)
    is_independent: bool = Field(alias="isIndependent", default=True)


class PropertyValidationRequest(_ValidationSchema):
    """Request body for POST /api/v1/properties/validate."""

    verification_run_id: str = Field(
        alias="verificationRunId",
        min_length=1,
        max_length=64,
    )
    property_ids: list[str] | None = Field(
        alias="propertyIds",
        default=None,
        max_length=50,
        description="Optional list of property IDs belonging to the run. Omit to validate all.",
    )
    reference_oracle: ReferenceOracleInput | None = Field(
        alias="referenceOracle",
        default=None,
        description="Optional independent reference oracle metadata.",
    )


class ValidationFindingSchema(_ValidationSchema):
    """Serialized validation finding."""

    finding_id: str = Field(alias="findingId")
    validator_name: str = Field(alias="validatorName")
    severity: str
    result: str
    explanation: str
    evidence: str | None = None
    source_location: str | None = Field(alias="sourceLocation", default=None)
    recommended_action: str | None = Field(alias="recommendedAction", default=None)


class AssumptionAssessmentSchema(_ValidationSchema):
    """Serialized assumption classification."""

    assumption: str
    classification: str
    reason: str


class ExperimentalValidationSchema(_ValidationSchema):
    """Explicit indicator that runtime execution is deferred to Phase 6."""

    status: str
    reason: str


class PropertyValidationResultItem(_ValidationSchema):
    """Structured validation result for a single semantic property."""

    validation_id: str = Field(alias="validationId")
    property_id: str = Field(alias="propertyId")
    verification_run_id: str = Field(alias="verificationRunId")
    attempt_number: int = Field(alias="attemptNumber", ge=1)
    overall_status: str = Field(alias="overallStatus")
    structural_valid: bool = Field(alias="structuralValid")
    reference_oracle_valid: bool | None = Field(alias="referenceOracleValid", default=None)
    execution_valid: bool = Field(alias="executionValid", default=False)
    validation_summary: dict[str, str] = Field(alias="validationSummary")
    findings: list[ValidationFindingSchema] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(alias="supportingEvidence", default_factory=list)
    unsupported_assumptions: list[str] = Field(alias="unsupportedAssumptions", default_factory=list)
    assumption_assessments: list[AssumptionAssessmentSchema] = Field(
        alias="assumptionAssessments", default_factory=list
    )
    limitations: list[str] = Field(default_factory=list)
    mutation_plan: dict[str, Any] = Field(alias="mutationPlan", default_factory=dict)
    experimental_validation: ExperimentalValidationSchema = Field(alias="experimentalValidation")
    rejection_reason: str | None = Field(alias="rejectionReason", default=None)
    validated_at: str = Field(alias="validatedAt")


class PropertyValidationBatchResponse(_ValidationSchema):
    """Response body for POST /api/v1/properties/validate."""

    verification_run_id: str = Field(alias="verificationRunId")
    validated_count: int = Field(alias="validatedCount", ge=0)
    structurally_valid_count: int = Field(alias="structurallyValidCount", ge=0)
    rejected_count: int = Field(alias="rejectedCount", ge=0)
    results: list[PropertyValidationResultItem] = Field(default_factory=list)


class PropertyValidationHistoryItem(_ValidationSchema):
    """Append-only validation history record for property validation retrieval."""

    validation_id: str = Field(alias="validationId")
    property_id: str = Field(alias="propertyId")
    attempt_number: int = Field(alias="attemptNumber", ge=1)
    validation_method: str = Field(alias="validationMethod")
    resulting_status: str = Field(alias="resultingStatus")
    structural_valid: bool = Field(alias="structuralValid")
    reference_oracle_valid: bool | None = Field(alias="referenceOracleValid", default=None)
    execution_valid: bool = Field(alias="executionValid")
    evidence: str
    rejection_reason: str | None = Field(alias="rejectionReason", default=None)
    diagnostic_info: dict[str, Any] | None = Field(alias="diagnosticInfo", default=None)
    validated_at: str = Field(alias="validatedAt")


class PropertyValidationHistoryResponse(_ValidationSchema):
    """Response body for GET /api/v1/properties/{property_id}/validations."""

    property_id: str = Field(alias="propertyId")
    current_status: str = Field(alias="currentStatus")
    history_count: int = Field(alias="historyCount", ge=0)
    validations: list[PropertyValidationHistoryItem] = Field(default_factory=list)
