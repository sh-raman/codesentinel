"""
Request schemas — Backend Phase 1.

These Pydantic v2 models define the request contracts the frontend will send.
They are aligned with the TypeScript interfaces in:
  code/frontend/src/types/verification.ts

Naming convention:
  - Python fields use snake_case internally.
  - JSON aliases use camelCase to match the existing frontend contract exactly.
  - model_config = ConfigDict(populate_by_name=True) allows both forms.

Frontend alignment notes:
  - VerificationRequest.language is currently fixed to "python" on the frontend.
    The backend accepts only "python" in Phase 1-2.
  - VerificationRequest.submitted_at is an ISO 8601 string on the frontend.
    The backend stores it as a datetime object for correct comparison/sorting.

Validation limits (Phase 1 - conservative prototype values):
  - project_name: 1-200 characters.
  - source_code: 1-50,000 characters (~1,250 lines at 40 chars/line).
  - Language is restricted to Literal["python"] until multi-language support is scoped.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class VerificationRequest(BaseModel):
    """
    Request to run the full verification pipeline on a Python program.

    Aligns with TypeScript:
        interface VerificationRequest {
            projectName: string;
            sourceCode: string;
            language: 'python';
            submittedAt: string;
        }
    """

    model_config = ConfigDict(populate_by_name=True)

    project_name: str = Field(
        alias="projectName",
        min_length=1,
        max_length=200,
        description="A human-readable identifier for the submitted program.",
        examples=["fibonacci_calculator"],
    )
    source_code: str = Field(
        alias="sourceCode",
        min_length=1,
        max_length=50_000,
        description="The Python source code to verify.",
    )
    language: Literal["python"] = Field(
        default="python",
        description="Programming language of the submitted source. Currently fixed to 'python'.",
    )
    submitted_at: datetime | None = Field(
        alias="submittedAt",
        default=None,
        description=(
            "ISO 8601 timestamp from the frontend. If omitted, the backend records "
            "the time the request was received."
        ),
    )


class AnalyzeRequest(BaseModel):
    """
    Request for syntax validation and AST analysis only.

    Used by POST /api/v1/analyze (Phase 3+).
    Source length and non-whitespace checks are enforced consistently by
    AnalysisService against `settings.max_source_length`.
    """

    model_config = ConfigDict(populate_by_name=True)

    source_code: str = Field(
        alias="sourceCode",
        description="Python source code to analyse.",
    )
    language: str = Field(
        default="python",
        description="Language of the submitted source (must be 'python').",
    )
    project_name: str | None = Field(
        alias="projectName",
        default=None,
        max_length=200,
        description="Optional project or function label for run traceability.",
    )
    file_name: str | None = Field(
        alias="fileName",
        default=None,
        max_length=255,
        description="Optional source file name.",
    )
