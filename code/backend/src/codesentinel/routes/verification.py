"""
End-to-end verification pipeline API routes (Phase 7).

Exposes:
- POST /api/v1/verification/run
- GET  /api/v1/verification/{run_id}
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.session import get_db_session
from codesentinel.execution.worker_client import WorkerClient
from codesentinel.llm.base import LLMProvider
from codesentinel.pipeline.analysis_service import (
    InputValidationError,
    SourceSizeExceededError,
)
from codesentinel.pipeline.verification_orchestrator import (
    VerificationOrchestrationService,
    VerificationRunNotFoundError,
)
from codesentinel.routes.executions import get_worker_client
from codesentinel.routes.properties import get_llm_provider
from codesentinel.schemas.verification import (
    VerificationPipelineReport,
    VerificationRunRequest,
)

router = APIRouter()


@router.post(
    "/verification/run",
    response_model=VerificationPipelineReport,
    status_code=status.HTTP_200_OK,
    summary="Execute the end-to-end CodeSentinel AI verification pipeline",
    description=(
        "Coordinates static syntax/AST analysis, candidate semantic property generation, "
        "general-purpose property validation, isolated Hypothesis & mutation execution, "
        "and structured verification report persistence."
    ),
)
async def run_verification_pipeline(
    payload: VerificationRunRequest,
    db: AsyncSession = Depends(get_db_session),
    provider: LLMProvider = Depends(get_llm_provider),
    worker: WorkerClient = Depends(get_worker_client),
) -> VerificationPipelineReport:
    """Thin HTTP adapter delegating end-to-end orchestration."""
    service = VerificationOrchestrationService(provider=provider, worker_client=worker)
    try:
        return await service.run_verification(db, request=payload)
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


@router.get(
    "/verification/{run_id}",
    response_model=VerificationPipelineReport,
    status_code=status.HTTP_200_OK,
    summary="Retrieve persisted verification run status and complete report",
)
async def get_verification_report(
    run_id: str,
    db: AsyncSession = Depends(get_db_session),
    provider: LLMProvider = Depends(get_llm_provider),
    worker: WorkerClient = Depends(get_worker_client),
) -> VerificationPipelineReport:
    """Retrieve a persisted VerificationPipelineReport by run_id."""
    service = VerificationOrchestrationService(provider=provider, worker_client=worker)
    try:
        return await service.get_report(db, run_id=run_id)
    except VerificationRunNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "verification_run_not_found", "message": str(exc)},
        ) from exc
