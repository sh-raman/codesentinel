"""
Analysis API route for CodeSentinel AI.

Exposes POST /api/v1/analyze for static Python syntax validation, AST structural
extraction, and atomic persistence of analysis evidence.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.session import get_db_session
from codesentinel.pipeline.analysis_service import (
    AnalysisService,
    InputValidationError,
    SourceSizeExceededError,
)
from codesentinel.schemas.analysis import AnalysisResponse
from codesentinel.schemas.request import AnalyzeRequest

router = APIRouter()


@router.post(
    "/analyze",
    response_model=AnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Validate Python syntax and extract AST structure",
    description=(
        "Performs static Python syntax validation and AST structural extraction "
        "without executing submitted code. Syntax-invalid code returns HTTP 200 "
        "with analysisStatus='syntax_invalid' and structured diagnostics."
    ),
)
async def analyze_python_code(
    payload: AnalyzeRequest,
    db: AsyncSession = Depends(get_db_session),
) -> AnalysisResponse:
    """Thin HTTP adapter delegating static analysis and persistence to AnalysisService."""
    service = AnalysisService()
    try:
        return await service.analyze_and_persist(
            db,
            source_code=payload.source_code,
            language=payload.language,
            project_name=payload.project_name,
            file_name=payload.file_name,
        )
    except SourceSizeExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail={"error": "source_size_exceeded", "message": str(exc)},
        ) from exc
    except InputValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": "input_validation_error", "message": str(exc)},
        ) from exc
