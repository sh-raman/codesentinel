"""
Property generation API route for CodeSentinel AI.

Exposes POST /api/v1/properties/generate for generating candidate semantic
properties from an already-analyzed verification run.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.session import get_db_session
from codesentinel.llm.base import LLMProvider
from codesentinel.llm.errors import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMError,
    LLMInvalidResponseError,
    LLMProviderUnavailableError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from codesentinel.llm.factory import create_llm_provider
from codesentinel.pipeline.context_builder import ContextSelectionError, ContextTooLargeError
from codesentinel.pipeline.property_generation_service import (
    AnalysisNotCompletedError,
    PropertyGenerationService,
    RunNotFoundError,
)
from codesentinel.schemas.properties import (
    PropertyGenerationRequest,
    PropertyGenerationResponse,
)

router = APIRouter()


def get_llm_provider() -> LLMProvider:
    """FastAPI dependency returning the configured LLM provider (overridable in tests)."""
    return create_llm_provider()


@router.post(
    "/properties/generate",
    response_model=PropertyGenerationResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate candidate semantic properties via configured LLM",
    description=(
        "Uses Phase 3 static AST analysis and bounded function source slices to "
        "generate candidate semantic properties. Every generated property begins "
        "with status='candidate' and is persisted for Phase 5 validation."
    ),
)
async def generate_properties(
    payload: PropertyGenerationRequest,
    db: AsyncSession = Depends(get_db_session),
    provider: LLMProvider = Depends(get_llm_provider),
) -> PropertyGenerationResponse:
    """Thin HTTP adapter delegating property generation to PropertyGenerationService."""
    service = PropertyGenerationService(provider=provider)
    try:
        return await service.generate_for_run(
            db,
            verification_run_id=payload.verification_run_id,
            function_names=payload.function_names,
            regenerate=payload.regenerate,
        )
    except RunNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "verification_run_not_found", "message": str(exc)},
        ) from exc
    except AnalysisNotCompletedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "analysis_not_completed", "message": str(exc)},
        ) from exc
    except (ContextSelectionError, ContextTooLargeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": "context_selection_error", "message": str(exc)},
        ) from exc
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": "llm_configuration_error", "message": str(exc)},
        ) from exc
    except LLMAuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"error": "llm_authentication_error", "message": str(exc)},
        ) from exc
    except LLMRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"error": "llm_rate_limit", "message": str(exc)},
        ) from exc
    except LLMTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"error": "llm_timeout", "message": str(exc)},
        ) from exc
    except LLMInvalidResponseError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"error": "llm_invalid_response", "message": str(exc)},
        ) from exc
    except (LLMProviderUnavailableError, LLMError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": "llm_provider_unavailable", "message": str(exc)},
        ) from exc
