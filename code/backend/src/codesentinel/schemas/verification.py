"""Pydantic v2 request and response schemas for Phase 7 end-to-end verification."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from codesentinel.schemas.analysis import SyntaxValidationResult
from codesentinel.schemas.executions import (
    CounterexampleResponse,
    DiscoveredDefectResponse,
    ExecutionConfigInput,
    ExecutionResultItem,
    OracleSourceInput,
)
from codesentinel.schemas.properties import GeneratedPropertyResponse
from codesentinel.schemas.response import AstSummary, PipelineStage
from codesentinel.schemas.validation import PropertyValidationHistoryItem


class _VerificationModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class VerificationRunRequest(_VerificationModel):
    """Request body for POST /api/v1/verification/run."""

    project_name: str = Field(
        alias="projectName",
        default="python_verification",
        min_length=1,
        max_length=200,
    )
    source_code: str = Field(
        alias="sourceCode",
        description="Python source code to verify.",
    )
    language: str = Field(
        default="python",
        description="Programming language (must be 'python').",
    )
    file_name: str | None = Field(alias="fileName", default=None, max_length=255)
    submitted_at: datetime | None = Field(alias="submittedAt", default=None)
    function_names: list[str] | None = Field(
        alias="functionNames",
        default=None,
        max_length=20,
    )
    execution_config: ExecutionConfigInput = Field(
        alias="executionConfig",
        default_factory=ExecutionConfigInput,
    )
    oracle_source: OracleSourceInput | None = Field(
        alias="oracleSource",
        default=None,
    )
    idempotency_key: str | None = Field(
        alias="idempotencyKey",
        default=None,
        max_length=128,
        description="Optional client idempotency key to avoid duplicate runs on retries.",
    )


OverallVerificationOutcome = Literal[
    "completed",
    "completed_with_findings",
    "partially_completed",
    "inconclusive",
    "failed",
    "syntax_invalid",
]


class VerificationSummary(_VerificationModel):
    """Aggregate summary of a verification run (never claims formal proof)."""

    total_properties_generated: int = Field(alias="totalPropertiesGenerated", ge=0)
    structurally_valid_count: int = Field(alias="structurallyValidCount", ge=0)
    experimentally_validated_count: int = Field(alias="experimentallyValidatedCount", ge=0)
    rejected_count: int = Field(alias="rejectedCount", ge=0)
    executions_passed: int = Field(alias="executionsPassed", ge=0)
    executions_failed: int = Field(alias="executionsFailed", ge=0)
    executions_unsupported_or_error: int = Field(alias="executionsUnsupportedOrError", ge=0)
    defects_found: int = Field(alias="defectsFound", ge=0)
    counterexamples_found: int = Field(alias="counterexamplesFound", ge=0)
    scientific_disclaimer: str = Field(
        alias="scientificDisclaimer",
        default=(
            "Experimental verification results reflect finite Hypothesis testing and static "
            "validation only; passing tests do not constitute formal proof of correctness."
        ),
    )


class VerificationPipelineReport(_VerificationModel):
    """Complete verification report returned by /api/v1/verification/run and /{run_id}."""

    run_id: str = Field(alias="runId")
    project_name: str = Field(alias="projectName")
    language: Literal["python"] = "python"
    source_hash: str = Field(alias="sourceHash")
    created_at: str = Field(alias="createdAt")
    completed_at: str | None = Field(alias="completedAt", default=None)
    status: str
    overall_outcome: OverallVerificationOutcome = Field(alias="overallOutcome")
    current_stage: str | None = Field(alias="currentStage", default=None)
    is_mock: bool = Field(alias="isMock", default=False)
    stages: list[PipelineStage] = Field(default_factory=list)
    syntax_validation: SyntaxValidationResult | None = Field(alias="syntaxValidation", default=None)
    ast: AstSummary | None = None
    properties: list[GeneratedPropertyResponse] = Field(default_factory=list)
    validations: list[PropertyValidationHistoryItem] = Field(default_factory=list)
    executions: list[ExecutionResultItem] = Field(default_factory=list)
    defects: list[DiscoveredDefectResponse] = Field(default_factory=list)
    counterexamples: list[CounterexampleResponse] = Field(default_factory=list)
    unsupported_or_inconclusive: list[str] = Field(
        alias="unsupportedOrInconclusive", default_factory=list
    )
    warnings: list[str] = Field(default_factory=list)
    error_message: str | None = Field(alias="errorMessage", default=None)
    summary: VerificationSummary
    provenance: dict[str, Any] = Field(default_factory=dict)
