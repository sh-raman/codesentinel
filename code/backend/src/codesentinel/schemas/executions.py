"""Pydantic v2 request and response schemas for Phase 6 property-based executions."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from codesentinel.config import settings


class _ExecSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class ExecutionConfigInput(_ExecSchema):
    """Configurable bounded execution settings for Hypothesis and worker container."""

    max_examples: int = Field(
        alias="maxExamples",
        default=settings.hypothesis_default_max_examples,
        ge=1,
        le=settings.hypothesis_max_examples_cap,
    )
    deadline_ms: int = Field(
        alias="deadlineMs",
        default=settings.hypothesis_default_deadline_ms,
        ge=50,
        le=5000,
    )
    max_execution_seconds: int = Field(
        alias="maxExecutionSeconds",
        default=settings.worker_timeout_seconds,
        ge=1,
        le=60,
    )
    run_mutations: bool = Field(alias="runMutations", default=False)


class OracleSourceInput(_ExecSchema):
    """Optional independent reference oracle implementation for isolated execution."""

    oracle_type: Literal["reference_implementation", "specification", "contract"] = Field(
        alias="oracleType"
    )
    source: str = Field(min_length=1, max_length=200)
    reference_code: str | None = Field(alias="referenceCode", default=None, max_length=20_000)


class ExecutionRunRequest(_ExecSchema):
    """Request body for POST /api/v1/executions/run."""

    verification_run_id: str = Field(alias="verificationRunId", min_length=1, max_length=64)
    property_ids: list[str] | None = Field(alias="propertyIds", default=None, max_length=50)
    execution_config: ExecutionConfigInput = Field(
        alias="executionConfig", default_factory=ExecutionConfigInput
    )
    oracle_source: OracleSourceInput | None = Field(alias="oracleSource", default=None)


class CounterexampleResponse(_ExecSchema):
    """Persisted JSON counterexample response."""

    id: str
    verification_run_id: str = Field(alias="verificationRunId")
    property_id: str = Field(alias="propertyId")
    test_execution_id: str = Field(alias="testExecutionId")
    defect_id: str | None = Field(alias="defectId", default=None)
    serialized_input: Any = Field(alias="serializedInput")
    expected_behavior: str | None = Field(alias="expectedBehavior", default=None)
    actual_behavior: str | None = Field(alias="actualBehavior", default=None)
    failure_explanation: str = Field(alias="failureExplanation")
    reproduction_metadata: dict[str, Any] | None = Field(alias="reproductionMetadata", default=None)
    discovered_at: str = Field(alias="discoveredAt")


class DiscoveredDefectResponse(_ExecSchema):
    """Persisted potential defect response."""

    id: str
    verification_run_id: str = Field(alias="verificationRunId")
    property_id: str | None = Field(alias="propertyId", default=None)
    test_execution_id: str | None = Field(alias="testExecutionId", default=None)
    defect_category: str = Field(alias="defectCategory")
    summary: str
    description: str
    severity: str
    resolution_status: str = Field(alias="resolutionStatus")
    is_simulated: bool = Field(alias="isSimulated")
    discovered_at: str = Field(alias="discoveredAt")


class MutationOutcomeResponse(_ExecSchema):
    """Mutation execution summary item."""

    operator: str
    description: str
    line_number: int = Field(alias="lineNumber")
    status: str
    detail: str | None = None


class ExecutionResultItem(_ExecSchema):
    """Single property execution record returned by execution endpoints."""

    execution_id: str = Field(alias="executionId")
    verification_run_id: str = Field(alias="verificationRunId")
    property_id: str | None = Field(alias="propertyId", default=None)
    framework: str
    status: str
    detailed_status: str = Field(alias="detailedStatus")
    examples_executed: int = Field(alias="examplesExecuted", ge=0)
    examples_passed: int = Field(alias="examplesPassed", ge=0)
    examples_failed: int = Field(alias="examplesFailed", ge=0)
    examples_skipped: int = Field(alias="examplesSkipped", ge=0)
    execution_errors: int = Field(alias="executionErrors", ge=0)
    duration_ms: int | None = Field(alias="durationMs", default=None)
    failure_summary: str | None = Field(alias="failureSummary", default=None)
    execution_metadata: dict[str, Any] | None = Field(alias="executionMetadata", default=None)
    defects: list[DiscoveredDefectResponse] = Field(default_factory=list)
    counterexamples: list[CounterexampleResponse] = Field(default_factory=list)
    mutations: list[MutationOutcomeResponse] = Field(default_factory=list)
    executed_at: str = Field(alias="executedAt")


class ExecutionBatchResponse(_ExecSchema):
    """Response body for POST /api/v1/executions/run."""

    verification_run_id: str = Field(alias="verificationRunId")
    executed_count: int = Field(alias="executedCount", ge=0)
    passed_count: int = Field(alias="passedCount", ge=0)
    failed_count: int = Field(alias="failedCount", ge=0)
    unsupported_or_error_count: int = Field(alias="unsupportedOrErrorCount", ge=0)
    executions: list[ExecutionResultItem] = Field(default_factory=list)


class ExecutionHistoryResponse(_ExecSchema):
    """Paginated execution history for a verification run."""

    verification_run_id: str = Field(alias="verificationRunId")
    count: int = Field(ge=0)
    executions: list[ExecutionResultItem] = Field(default_factory=list)


class ExecutionCounterexamplesResponse(_ExecSchema):
    """Counterexamples retrieved for a specific test execution."""

    execution_id: str = Field(alias="executionId")
    count: int = Field(ge=0)
    counterexamples: list[CounterexampleResponse] = Field(default_factory=list)
