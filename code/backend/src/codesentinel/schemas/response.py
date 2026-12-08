"""
Response schemas — Backend Phase 1.

These Pydantic v2 models define the response contracts the frontend expects.
They are aligned with the TypeScript interfaces in:
  code/frontend/src/types/verification.ts

Naming convention:
  - Python fields use snake_case internally.
  - JSON output uses camelCase (via alias + model_config) to match the frontend.
  - Use model.model_dump(by_alias=True) or response_model with FastAPI
    for correct serialisation.

Serialisation note:
  FastAPI uses model_dump(by_alias=True) automatically when a response_model
  is set, so camelCase aliases are sent to the frontend without manual work.

Frontend alignment:
  Every field name, type, and enum value in this file must match the TypeScript
  types exactly. If a TypeScript field is optional (?), the Python field uses
  Optional[...] with a default of None.

Phase 1 scope:
  These are CONTRACT DEFINITIONS only. No actual verification pipeline exists yet.
  The VerificationReport schema is defined here so the frontend integration can be
  tested end-to-end when the pipeline is implemented in later phases.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# ── Shared configuration ──────────────────────────────────────────────────────


class _CamelCaseModel(BaseModel):
    """Base model that serialises field aliases (camelCase) to JSON by default."""

    model_config = ConfigDict(
        populate_by_name=True,
        # Serialise by alias so FastAPI sends camelCase JSON.
        # FastAPI >= 0.115 respects this automatically for response_model.
    )


# ── Enumerations ──────────────────────────────────────────────────────────────


class PropertyValidationStatus(StrEnum):
    """
    Lifecycle status of a semantic property.

    Aligns with TypeScript:
        type PropertyValidationStatus =
            | 'candidate'
            | 'structurally_valid'
            | 'experimentally_validated'
            | 'rejected';
    """

    CANDIDATE = "candidate"
    STRUCTURALLY_VALID = "structurally_valid"
    EXPERIMENTALLY_VALIDATED = "experimentally_validated"
    REJECTED = "rejected"


class VerificationStatus(StrEnum):
    """
    Overall outcome of a verification run.

    Aligns with TypeScript:
        type VerificationStatus = 'passed' | 'failed' | 'error' | 'running' | 'pending';
    """

    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    RUNNING = "running"
    PENDING = "pending"


class PipelineStageId(StrEnum):
    """
    Identifiers for the seven pipeline stages.

    Aligns with TypeScript:
        type PipelineStageId =
            | 'submission' | 'syntax_validation' | 'ast_analysis'
            | 'property_generation' | 'property_validation'
            | 'property_testing' | 'report_generation';
    """

    SUBMISSION = "submission"
    SYNTAX_VALIDATION = "syntax_validation"
    AST_ANALYSIS = "ast_analysis"
    PROPERTY_GENERATION = "property_generation"
    PROPERTY_VALIDATION = "property_validation"
    PROPERTY_TESTING = "property_testing"
    REPORT_GENERATION = "report_generation"


class StageStatus(StrEnum):
    """
    Execution status of an individual pipeline stage.

    Aligns with TypeScript:
        type StageStatus = 'pending' | 'running' | 'completed' | 'failed' | 'skipped';
    """

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


# ── Domain schemas ────────────────────────────────────────────────────────────


class AstSummary(_CamelCaseModel):
    """
    Structural summary extracted from Python AST analysis.

    Aligns with TypeScript:
        interface AstSummary {
            functionName: string;
            arguments: string[];
            returnStatements: number;
            conditionals: number;
            loops: number;
            imports: string[];
        }
    """

    function_name: str = Field(alias="functionName", description="Name of the analysed function.")
    arguments: list[str] = Field(description="Names of the function's formal parameters.")
    return_statements: int = Field(
        alias="returnStatements",
        ge=0,
        description="Number of return statements found.",
    )
    conditionals: int = Field(ge=0, description="Number of if/elif/else blocks found.")
    loops: int = Field(ge=0, description="Number of for/while loops found.")
    imports: list[str] = Field(description="Module names imported by the submitted code.")


class SemanticProperty(_CamelCaseModel):
    """
    A single LLM-generated semantic property with validation results.

    Aligns with TypeScript:
        interface SemanticProperty {
            id: string;
            description: string;
            category: string;
            preconditions?: string;
            expectedBehavior: string;
            status: PropertyValidationStatus;
            explanation: string;
            structuralValid: boolean;
            referenceOracleValid?: boolean;
            executionValid: boolean;
            validationExplanation: string;
        }
    """

    id: str = Field(description="Unique identifier for this property (e.g., 'prop_001').")
    description: str = Field(description="Human-readable description of the property.")
    category: str = Field(
        description="Property category (e.g., 'arithmetic', 'boundary', 'type_safety')."
    )
    preconditions: str | None = Field(
        default=None,
        description="Optional preconditions that must hold for the property to apply.",
    )
    expected_behavior: str = Field(
        alias="expectedBehavior",
        description="The expected observable behaviour that the property asserts.",
    )
    status: PropertyValidationStatus = Field(
        default=PropertyValidationStatus.CANDIDATE,
        description="Current lifecycle status of this property.",
    )
    explanation: str = Field(description="Explanation of why this property was generated.")
    structural_valid: bool = Field(
        alias="structuralValid",
        description="Whether the property passed the structural validity check.",
    )
    reference_oracle_valid: bool | None = Field(
        alias="referenceOracleValid",
        default=None,
        description="Whether the original function satisfies this property (oracle check).",
    )
    execution_valid: bool = Field(
        alias="executionValid",
        description="Whether the property was confirmed through execution-based validation.",
    )
    validation_explanation: str = Field(
        alias="validationExplanation",
        description="Explanation of the validation outcome.",
    )


class TestExecutionSummary(_CamelCaseModel):
    """
    Summary of Hypothesis property-based test execution.

    Aligns with TypeScript:
        interface TestExecutionSummary {
            totalExecuted: number;
            passed: number;
            failed: number;
            executionErrors: number;
            messages: string[];
        }
    """

    __test__ = False  # Prevent pytest from collecting this schema as a test class

    total_executed: int = Field(alias="totalExecuted", ge=0)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    execution_errors: int = Field(alias="executionErrors", ge=0)
    messages: list[str] = Field(
        default_factory=list,
        description="Human-readable messages from the test run.",
    )


class DiscoveredDefect(_CamelCaseModel):
    """
    A potential software defect discovered through property-based testing.

    Aligns with TypeScript:
        interface DiscoveredDefect {
            id: string;
            summary: string;
            relatedPropertyId: string;
            failureMessage: string;
            counterexample?: string;
            isSimulated: boolean;
        }
    """

    id: str = Field(description="Unique defect identifier.")
    summary: str = Field(description="Short human-readable defect summary.")
    related_property_id: str = Field(
        alias="relatedPropertyId",
        description="ID of the semantic property that discovered this defect.",
    )
    failure_message: str = Field(
        alias="failureMessage",
        description="The assertion failure or exception message.",
    )
    counterexample: str | None = Field(
        default=None,
        description="The input values that caused the failure (if captured).",
    )
    is_simulated: bool = Field(
        alias="isSimulated",
        default=False,
        description=(
            "True if this defect was produced by a simulation rather than real execution. "
            "Must be False for all defects generated by the real pipeline."
        ),
    )


class PipelineStage(_CamelCaseModel):
    """
    Status record for a single pipeline stage.

    Aligns with TypeScript:
        interface PipelineStage {
            id: PipelineStageId;
            label: string;
            status: StageStatus;
            message?: string;
        }
    """

    id: PipelineStageId
    label: str = Field(description="Human-readable stage label.")
    status: StageStatus = Field(default=StageStatus.PENDING)
    message: str | None = Field(default=None, description="Optional status message or error.")


class VerificationReport(_CamelCaseModel):
    """
    Full verification report returned after a pipeline run completes.

    Aligns with TypeScript:
        interface VerificationReport {
            runId: string;
            projectName: string;
            language: 'python';
            createdAt: string;
            status: VerificationStatus;
            isMock: boolean;
            sourceCode: string;
            ast: AstSummary;
            properties: SemanticProperty[];
            testExecution: TestExecutionSummary;
            defects: DiscoveredDefect[];
        }

    Important:
        isMock must ALWAYS be False for reports produced by the real pipeline.
        It is True only in the frontend's mock simulation layer.
    """

    run_id: str = Field(alias="runId", description="Unique run identifier.")
    project_name: str = Field(alias="projectName")
    language: Literal["python"] = Field(default="python")
    created_at: str = Field(
        alias="createdAt",
        description="ISO 8601 timestamp of when this run was created.",
    )
    status: VerificationStatus
    is_mock: bool = Field(
        alias="isMock",
        default=False,
        description="Always False for real pipeline results.",
    )
    source_code: str = Field(alias="sourceCode")
    ast: AstSummary
    properties: list[SemanticProperty] = Field(default_factory=list)
    test_execution: TestExecutionSummary = Field(alias="testExecution")
    defects: list[DiscoveredDefect] = Field(default_factory=list)


# ── Infrastructure schemas ────────────────────────────────────────────────────


class HealthResponse(BaseModel):
    """
    Health check response schema.

    Does NOT expose: file paths, database credentials, internal configuration,
    stack traces, or any secrets.
    """

    status: Literal["ok", "degraded"] = Field(
        description="'ok' if all checks pass, 'degraded' if any subsystem is unavailable."
    )
    app_name: str = Field(alias="appName", description="Application name.")
    version: str = Field(description="Application version string.")
    environment: str = Field(
        description="Deployment environment (development / staging / production)."
    )
    timestamp: str = Field(description="ISO 8601 UTC timestamp of when this response was produced.")
    database_status: str = Field(
        alias="databaseStatus",
        description="'ok', 'unavailable', or 'not_checked'.",
    )

    model_config = ConfigDict(populate_by_name=True)


class ErrorResponse(BaseModel):
    """Standard error response body."""

    error: str = Field(description="Machine-readable error code.")
    message: str = Field(description="Human-readable error description.")
    details: dict | None = Field(
        default=None,
        description="Optional structured details (e.g., validation field errors).",
    )
