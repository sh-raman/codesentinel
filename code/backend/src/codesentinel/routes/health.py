"""
Health-check routes for CodeSentinel AI.

Two routers are exported:
- router      → mounted at /health (root-level, quick reachability check)
- router_v1   → mounted at /api/v1/health (versioned, includes DB status)

Neither endpoint exposes secrets, internal paths, or configuration values.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from codesentinel.config import settings
from codesentinel.database.session import check_database_connectivity
from codesentinel.schemas.response import HealthResponse

logger = logging.getLogger(__name__)

router = APIRouter()
router_v1 = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Application health check",
    description=(
        "Returns a simple liveness indicator. Use this to verify the backend process is running."
    ),
)
async def health_check() -> HealthResponse:
    """Lightweight health check — no database I/O."""
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC).isoformat(),
        database_status="not_checked",
    )


@router_v1.get(
    "/health",
    response_model=HealthResponse,
    summary="Versioned health check with database connectivity",
    description=(
        "Returns application health including a live database connectivity check. "
        "If the database is unreachable the response status will be 'degraded' "
        "and an HTTP 503 status code is returned."
    ),
)
async def health_check_v1() -> JSONResponse:
    """Versioned health check with real database connectivity probe."""
    db_ok = await check_database_connectivity()
    db_status = "ok" if db_ok else "unavailable"

    response_body = HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC).isoformat(),
        database_status=db_status,
    )

    http_status = 200 if db_ok else 503
    return JSONResponse(
        content=response_body.model_dump(by_alias=True),
        status_code=http_status,
    )
