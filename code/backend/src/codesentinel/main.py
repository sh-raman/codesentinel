"""
CodeSentinel AI — FastAPI application factory.

Entry point: codesentinel.main:app

The application is structured around versioned API routers.
All business logic lives in the pipeline/ and llm/ packages.
Routes are thin HTTP adapters only.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from codesentinel.config import settings
from codesentinel.database.session import check_database_connectivity
from codesentinel.routes import analyze, executions, health, properties, validation, verification

# ── Logging setup ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=getattr(logging, settings.log_level, logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


# ── Application lifespan ──────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown."""
    logger.info("CodeSentinel AI backend starting up.")
    logger.info("Environment : %s", settings.app_env)
    logger.info("Version     : %s", settings.app_version)
    logger.info("Database URL: %s", settings.database_url)

    # Verify database connectivity at startup; schema migrations are managed by Alembic.
    db_ok = await check_database_connectivity()
    if db_ok:
        logger.info("Database connectivity verified.")
    else:
        logger.warning(
            "Database connectivity check failed on startup. "
            "Run 'uv run alembic upgrade head' if the database is not yet initialised."
        )

    yield

    logger.info("CodeSentinel AI backend shutting down.")


# ── Application factory ────────────────────────────────────────────────────────
def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "CodeSentinel AI is an autonomous AI red-team for software verification. "
            "It investigates whether LLM-generated semantic properties for Python programs "
            "can be validated and used with property-based testing to identify potential defects. "
            "\n\n"
            "**Team ID:** MP2026CSE160  \n"
            "**Research prototype** — not for production use."
        ),
        docs_url="/docs" if settings.is_development else None,
        redoc_url="/redoc" if settings.is_development else None,
        lifespan=lifespan,
    )

    # ── CORS middleware ────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=False,  # No auth in Phase 1; keep False until auth is added
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    # ── Routers ───────────────────────────────────────────────────────────────
    app.include_router(health.router, tags=["Health"])
    app.include_router(health.router_v1, prefix="/api/v1", tags=["Health (v1)"])
    app.include_router(analyze.router, prefix="/api/v1", tags=["Analysis (v1)"])
    app.include_router(properties.router, prefix="/api/v1", tags=["Properties (v1)"])
    app.include_router(validation.router, prefix="/api/v1", tags=["Validation (v1)"])
    app.include_router(executions.router, prefix="/api/v1", tags=["Executions (v1)"])
    app.include_router(verification.router, prefix="/api/v1", tags=["Verification (v1)"])

    # ── Global exception handler ───────────────────────────────────────────────
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "error": "internal_server_error",
                "message": "An unexpected error occurred. Please try again later.",
            },
        )

    return app


# ── Module-level app instance (used by uvicorn) ───────────────────────────────
app = create_app()
