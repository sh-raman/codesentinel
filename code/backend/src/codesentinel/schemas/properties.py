"""Pydantic v2 request and response schemas for semantic property generation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _PropertyModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class PropertyGenerationRequest(_PropertyModel):
    """Request body for POST /api/v1/properties/generate."""

    verification_run_id: str = Field(
        alias="verificationRunId",
        min_length=1,
        max_length=64,
        description="UUID of an analyzed verification run.",
    )
    function_names: list[str] | None = Field(
        alias="functionNames",
        default=None,
        max_length=20,
        description="Optional list of function names to target. Defaults to eligible functions.",
    )
    regenerate: bool = Field(
        default=False,
        description=(
            "If False, existing candidate properties for a target function are reused. "
            "If True, a new generation attempt is appended without overwriting history."
        ),
    )


class GeneratedPropertyResponse(_PropertyModel):
    """Persisted candidate semantic property returned by the generation endpoint."""

    id: str
    verification_run_id: str = Field(alias="verificationRunId")
    function_name: str = Field(alias="functionName")
    code_location: str | None = Field(alias="codeLocation", default=None)
    category: str
    description: str
    preconditions: list[str] = Field(default_factory=list)
    expected_behavior: str = Field(alias="expectedBehavior")
    formal_representation: str | None = Field(alias="formalRepresentation", default=None)
    explanation: str
    assumptions: list[str] = Field(default_factory=list)
    source_evidence: list[str] = Field(alias="sourceEvidence", default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    status: Literal["candidate"] = "candidate"
    provider: str
    model: str
    prompt_version: str = Field(alias="promptVersion")
    generation_attempt: int = Field(alias="generationAttempt", ge=1)
    generated_at: str = Field(alias="generatedAt")


class FunctionGenerationOutcome(_PropertyModel):
    """Per-function generation outcome summary."""

    function_name: str = Field(alias="functionName")
    status: Literal["completed", "reused_existing", "failed"]
    property_count: int = Field(alias="propertyCount", ge=0)
    reused_existing: bool = Field(alias="reusedExisting", default=False)
    error: str | None = None
    limitations: list[str] = Field(default_factory=list)
    uncertainty_notes: list[str] = Field(alias="uncertaintyNotes", default_factory=list)


class PropertyGenerationResponse(_PropertyModel):
    """Response body returned by POST /api/v1/properties/generate."""

    verification_run_id: str = Field(alias="verificationRunId")
    generation_status: Literal["completed", "partial_failure", "failed"] = Field(
        alias="generationStatus"
    )
    provider: str
    model: str
    prompt_version: str = Field(alias="promptVersion")
    generated_count: int = Field(alias="generatedCount", ge=0)
    properties: list[GeneratedPropertyResponse] = Field(default_factory=list)
    function_outcomes: list[FunctionGenerationOutcome] = Field(
        alias="functionOutcomes", default_factory=list
    )
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    generated_at: str = Field(alias="generatedAt")
