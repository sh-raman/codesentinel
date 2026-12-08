"""
Execution API routes for CodeSentinel AI (Phase 6).

Exposes:
- POST /api/v1/executions/run
- GET  /api/v1/executions/{execution_id}
- GET  /api/v1/executions/run/{verification_run_id}
- GET  /api/v1/executions/{execution_id}/counterexamples
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.session import get_db_session
from codesentinel.execution.worker_client import DockerWorkerClient, WorkerClient
from codesentinel.pipeline.test_execution_service import (
    ExecutionPreconditionError,
    ExecutionPropertyNotFoundError,
    ExecutionPropertyOwnershipError,
    ExecutionRecordNotFoundError,
    ExecutionRunNotFoundError,
    TestExecutionService,
)
from codesentinel.schemas.executions import (
    ExecutionBatchResponse,
    ExecutionCounterexamplesResponse,
    ExecutionHistoryResponse,
    ExecutionResultItem,
    ExecutionRunRequest,
)

router = APIRouter()


def get_worker_client() -> WorkerClient:
    """FastAPI dependency returning the isolated DockerWorkerClient (overridable in tests)."""
    return DockerWorkerClient()


@router.post(
    "/executions/run",
    response_model=ExecutionBatchResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute Hypothesis property-based tests in an isolated worker container",
)
async def run_property_executions(
    payload: ExecutionRunRequest,
    db: AsyncSession = Depends(get_db_session),
    worker: WorkerClient = Depends(get_worker_client),
) -> ExecutionBatchResponse:
    service = TestExecutionService(worker_client=worker)
    try:
        return await service.execute_for_run(
            db,
            verification_run_id=payload.verification_run_id,
            property_ids=payload.property_ids,
            execution_config=payload.execution_config,
            oracle_source=payload.oracle_source,
        )
    except (ExecutionRunNotFoundError, ExecutionPropertyNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "resource_not_found", "message": str(exc)},
        ) from exc
    except ExecutionPropertyOwnershipError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": "property_ownership_mismatch", "message": str(exc)},
        ) from exc
    except ExecutionPreconditionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "execution_precondition_failed", "message": str(exc)},
        ) from exc


@router.get(
    "/executions/{execution_id}",
    response_model=ExecutionResultItem,
    status_code=status.HTTP_200_OK,
    summary="Retrieve a single test execution record",
)
async def get_execution_detail(
    execution_id: str,
    db: AsyncSession = Depends(get_db_session),
    worker: WorkerClient = Depends(get_worker_client),
) -> ExecutionResultItem:
    service = TestExecutionService(worker_client=worker)
    try:
        return await service.get_execution(db, execution_id=execution_id)
    except ExecutionRecordNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "execution_not_found", "message": str(exc)},
        ) from exc


@router.get(
    "/executions/run/{verification_run_id}",
    response_model=ExecutionHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve paginated execution history for a verification run",
)
async def list_run_executions(
    verification_run_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db_session),
    worker: WorkerClient = Depends(get_worker_client),
) -> ExecutionHistoryResponse:
    service = TestExecutionService(worker_client=worker)
    try:
        return await service.list_for_run(
            db, verification_run_id=verification_run_id, limit=limit, offset=offset
        )
    except ExecutionRunNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "verification_run_not_found", "message": str(exc)},
        ) from exc


@router.get(
    "/executions/{execution_id}/counterexamples",
    response_model=ExecutionCounterexamplesResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve persisted counterexamples for a test execution",
)
async def get_execution_counterexamples(
    execution_id: str,
    db: AsyncSession = Depends(get_db_session),
    worker: WorkerClient = Depends(get_worker_client),
) -> ExecutionCounterexamplesResponse:
    service = TestExecutionService(worker_client=worker)
    try:
        return await service.get_counterexamples(db, execution_id=execution_id)
    except ExecutionRecordNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "execution_not_found", "message": str(exc)},
        ) from exc
