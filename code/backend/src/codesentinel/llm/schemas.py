"""
Strict Pydantic v2 schemas for validating untrusted LLM-generated property output.

Every model uses `extra="forbid"` so unexpected fields cannot silently slip
through. Confidence is strictly bounded to [0.0, 1.0] and represents only a
model-reported estimate — never validation or proof.
"""

from __future__ import annotations

import json
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from codesentinel.llm.errors import LLMInvalidResponseError


class PropertyCategory(StrEnum):
    """Supported semantic property categories."""

    PRECONDITION = "precondition"
    POSTCONDITION = "postcondition"
    INVARIANT = "invariant"
    BOUNDARY = "boundary"
    INPUT_OUTPUT = "input_output"
    METAMORPHIC = "metamorphic"


class LLMGeneratedPropertyItem(BaseModel):
    """Validated candidate property returned by an LLM provider."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    function_name: str = Field(alias="functionName", min_length=1, max_length=200)
    category: PropertyCategory
    description: str = Field(min_length=5, max_length=2000)
    preconditions: list[str] = Field(default_factory=list, max_length=20)
    expected_behavior: str = Field(alias="expectedBehavior", min_length=3, max_length=2000)
    formal_representation: str | None = Field(
        alias="formalRepresentation", default=None, max_length=2000
    )
    explanation: str = Field(min_length=5, max_length=3000)
    assumptions: list[str] = Field(default_factory=list, max_length=20)
    source_evidence: list[str] = Field(alias="sourceEvidence", default_factory=list, max_length=20)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    status: Literal["candidate"] = "candidate"


class LLMPropertyGenerationPayload(BaseModel):
    """Top-level JSON schema expected from the LLM provider."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    properties: list[LLMGeneratedPropertyItem] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list, max_length=20)
    uncertainty_notes: list[str] = Field(
        alias="uncertaintyNotes", default_factory=list, max_length=20
    )


def parse_and_validate_llm_output(
    raw_text: str,
    *,
    max_properties: int,
    provider: str | None = None,
) -> LLMPropertyGenerationPayload:
    """Parse raw JSON text from an LLM and validate it strictly with Pydantic."""
    if not raw_text or not raw_text.strip():
        msg = "LLM returned an empty response."
        raise LLMInvalidResponseError(msg, provider=provider)

    stripped = raw_text.strip()
    if stripped.startswith("```"):
        # Strip optional markdown code fences if a provider includes them
        lines = stripped.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            stripped = "\n".join(lines[1:-1]).strip()

    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError as exc:
        msg = f"LLM output is not valid JSON: {exc.msg}"
        raise LLMInvalidResponseError(msg, provider=provider) from exc

    if not isinstance(parsed, dict):
        msg = "LLM output JSON root must be an object."
        raise LLMInvalidResponseError(msg, provider=provider)

    try:
        payload = LLMPropertyGenerationPayload.model_validate(parsed)
    except ValidationError as exc:
        msg = f"LLM output failed schema validation ({exc.error_count()} error(s))."
        raise LLMInvalidResponseError(msg, provider=provider) from exc

    if len(payload.properties) > max_properties:
        msg = (
            f"LLM returned {len(payload.properties)} properties, exceeding the "
            f"per-function limit of {max_properties}."
        )
        raise LLMInvalidResponseError(msg, provider=provider)

    return payload
