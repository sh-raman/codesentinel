"""
Property validation API routes for CodeSentinel AI.

Exposes:
- POST /api/v1/properties/validate
- GET  /api/v1/properties/{property_id}/validations
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.session import get_db_session
from codesentinel.pipeline.property_validation_service import (
    NoPropertiesToValidateError,
    PropertyNotFoundError,
    PropertyOwnershipError,
    PropertyValidationService,
    ValidationAnalysisMissingError,
    ValidationRunNotFoundError,
)
from codesentinel.schemas.validation import (
    PropertyValidationBatchResponse,
    PropertyValidationHistoryResponse,
    PropertyValidationRequest,
)

router = APIRouter()


@router.post(
    "/properties/validate",
    response_model=PropertyValidationBatchResponse,
    status_code=status.HTTP_200_OK,
    summary="Validate candidate semantic properties against static AST & evidence",
    description=(
        "Evaluates candidate properties using the general-purpose validation engine "
        "(structural, source evidence, assumptions, consistency, testability, oracle "
        "availability, and mutation planning). Appends validation history without "
        "executing submitted Python code."
    ),
)
async def validate_properties(
    payload: PropertyValidationRequest,
    db: AsyncSession = Depends(get_db_session),
) -> PropertyValidationBatchResponse:
    """Thin HTTP adapter delegating property validation to PropertyValidationService."""
    service = PropertyValidationService()
    try:
        return await service.validate_for_run(
            db,
            verification_run_id=payload.verification_run_id,
            property_ids=payload.property_ids,
            reference_oracle=payload.reference_oracle,
        )
    except (ValidationRunNotFoundError, PropertyNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "resource_not_found", "message": str(exc)},
        ) from exc
    except PropertyOwnershipError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": "property_ownership_mismatch", "message": str(exc)},
        ) from exc
    except (ValidationAnalysisMissingError, NoPropertiesToValidateError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "validation_precondition_failed", "message": str(exc)},
        ) from exc


@router.get(
    "/properties/{property_id}/validations",
    response_model=PropertyValidationHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve append-only validation history for a semantic property",
)
async def get_property_validation_history(
    property_id: str,
    db: AsyncSession = Depends(get_db_session),
) -> PropertyValidationHistoryResponse:
    """Return chronological validation history for a property."""
    service = PropertyValidationService()
    try:
        return await service.get_validation_history(db, property_id=property_id)
    except PropertyNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "property_not_found", "message": str(exc)},
        ) from exc
