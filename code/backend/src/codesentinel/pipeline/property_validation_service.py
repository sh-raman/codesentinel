"""
Service layer coordinating Phase 5 property validation and append-only persistence.

Independent of FastAPI so it can be called directly in unit/integration tests.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.base import utc_now
from codesentinel.database.models.semantic_property import SemanticPropertyRecord
from codesentinel.database.repositories import (
    PipelineStageRepository,
    PropertyValidationRepository,
    SemanticPropertyRepository,
    VerificationRunRepository,
)
from codesentinel.schemas.validation import (
    AssumptionAssessmentSchema,
    ExperimentalValidationSchema,
    PropertyValidationBatchResponse,
    PropertyValidationHistoryItem,
    PropertyValidationHistoryResponse,
    PropertyValidationResultItem,
    ReferenceOracleInput,
    ValidationFindingSchema,
)
from codesentinel.validation.engine import ENGINE_VERSION, PropertyValidationEngine
from codesentinel.validation.models import (
    ReferenceOracleSpec,
    SiblingPropertySummary,
    ValidationContext,
)

logger = logging.getLogger(__name__)

VALIDATION_METHOD = "static_validation_suite"


class ValidationRunNotFoundError(ValueError):
    """Raised when the verification run does not exist."""


class ValidationAnalysisMissingError(ValueError):
    """Raised when source code or AST analysis is unavailable for the run."""


class PropertyNotFoundError(ValueError):
    """Raised when a requested property ID does not exist."""


class PropertyOwnershipError(ValueError):
    """Raised when a property belongs to a different verification run."""


class NoPropertiesToValidateError(ValueError):
    """Raised when no eligible properties exist for validation."""


def _parse_preconditions(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except json.JSONDecodeError:
        pass
    return [raw]


def _to_sibling(rec: SemanticPropertyRecord) -> SiblingPropertySummary:
    return SiblingPropertySummary(
        property_id=rec.id,
        function_name=rec.function_name,
        category=rec.category,
        description=rec.description,
        expected_behavior=rec.expected_behavior,
        preconditions=_parse_preconditions(rec.preconditions),
    )


class PropertyValidationService:
    """Coordinates general-purpose validation and append-only persistence."""

    def __init__(self, engine: PropertyValidationEngine | None = None) -> None:
        self._engine = engine or PropertyValidationEngine()

    async def validate_for_run(
        self,
        session: AsyncSession,
        *,
        verification_run_id: str,
        property_ids: list[str] | None = None,
        reference_oracle: ReferenceOracleInput | None = None,
    ) -> PropertyValidationBatchResponse:
        """Validate selected or all properties for a run and persist append-only evidence."""
        run_repo = VerificationRunRepository(session)
        prop_repo = SemanticPropertyRepository(session)
        val_repo = PropertyValidationRepository(session)
        stage_repo = PipelineStageRepository(session)

        run = await run_repo.get_with_full_evidence(verification_run_id)
        if run is None:
            msg = f"Verification run '{verification_run_id}' was not found."
            raise ValidationRunNotFoundError(msg)

        if not run.source_program or not run.source_program.source_code or not run.ast_summary_json:
            msg = f"Source program or AST analysis is unavailable for run '{verification_run_id}'."
            raise ValidationAnalysisMissingError(msg)

        all_run_props = await prop_repo.list_by_run(verification_run_id)
        by_id = {p.id: p for p in all_run_props}

        if property_ids is not None:
            if not property_ids:
                msg = "propertyIds must not be empty when provided."
                raise NoPropertiesToValidateError(msg)
            targets: list[SemanticPropertyRecord] = []
            for pid in dict.fromkeys(property_ids):
                if pid in by_id:
                    targets.append(by_id[pid])
                    continue
                other = await prop_repo.get_by_id(pid)
                if other is not None:
                    msg = (
                        f"Property '{pid}' does not belong to verification run "
                        f"'{verification_run_id}'."
                    )
                    raise PropertyOwnershipError(msg)
                msg = f"Semantic property '{pid}' was not found."
                raise PropertyNotFoundError(msg)
        else:
            targets = all_run_props
            if not targets:
                msg = f"No candidate properties found for verification run '{verification_run_id}'."
                raise NoPropertiesToValidateError(msg)

        oracle_spec = (
            ReferenceOracleSpec(
                oracle_type=reference_oracle.oracle_type,
                source=reference_oracle.source,
                description=reference_oracle.description,
                is_independent=reference_oracle.is_independent,
            )
            if reference_oracle is not None
            else None
        )

        siblings = [_to_sibling(p) for p in all_run_props]
        results: list[PropertyValidationResultItem] = []
        structurally_valid_count = 0
        rejected_count = 0
        now_dt = utc_now()

        try:
            for prop in targets:
                meta: dict[str, Any] = prop.property_metadata or {}
                ctx = ValidationContext(
                    property_id=prop.id,
                    verification_run_id=verification_run_id,
                    function_name=prop.function_name,
                    code_location=prop.code_location,
                    category=prop.category,
                    description=prop.description,
                    preconditions=_parse_preconditions(prop.preconditions),
                    expected_behavior=prop.expected_behavior,
                    formal_representation=prop.formal_representation,
                    explanation=prop.explanation,
                    assumptions=[str(a) for a in (meta.get("assumptions") or [])],
                    source_evidence=[str(e) for e in (meta.get("sourceEvidence") or [])],
                    current_status=prop.current_status,
                    source_code=run.source_program.source_code,
                    ast_payload=run.ast_summary_json,
                    sibling_properties=siblings,
                    reference_oracle=oracle_spec,
                )

                evaluation = self._engine.evaluate(ctx)

                history = await val_repo.list_history(prop.id)
                next_attempt = max((h.attempt_number for h in history), default=0) + 1

                evidence_summary = (
                    "; ".join(evaluation.supporting_evidence)
                    if evaluation.supporting_evidence
                    else "Evaluated static validation layers; see diagnostic_info for details."
                )
                diagnostic_payload: dict[str, Any] = {
                    "engineVersion": ENGINE_VERSION,
                    "validationSummary": evaluation.validation_summary,
                    "findings": [asdict(f) for f in evaluation.findings],
                    "supportingEvidence": evaluation.supporting_evidence,
                    "unsupportedAssumptions": evaluation.unsupported_assumptions,
                    "assumptionAssessments": [asdict(a) for a in evaluation.assumption_assessments],
                    "limitations": evaluation.limitations,
                    "testability": evaluation.testability,
                    "mutationPlan": evaluation.mutation_plan,
                    "experimentalValidation": evaluation.experimental_validation,
                }

                val_record = await val_repo.create(
                    property_id=prop.id,
                    attempt_number=next_attempt,
                    validation_method=VALIDATION_METHOD,
                    resulting_status=evaluation.overall_status,
                    structural_valid=evaluation.structural_valid,
                    reference_oracle_valid=evaluation.reference_oracle_valid,
                    execution_valid=False,
                    evidence=evidence_summary,
                    rejection_reason=evaluation.rejection_reason,
                    diagnostic_info=diagnostic_payload,
                )

                await prop_repo.update_status(prop, current_status=evaluation.overall_status)

                if evaluation.overall_status == "structurally_valid":
                    structurally_valid_count += 1
                else:
                    rejected_count += 1

                results.append(
                    PropertyValidationResultItem(
                        validation_id=val_record.id,
                        property_id=prop.id,
                        verification_run_id=verification_run_id,
                        attempt_number=next_attempt,
                        overall_status=evaluation.overall_status,
                        structural_valid=evaluation.structural_valid,
                        reference_oracle_valid=evaluation.reference_oracle_valid,
                        execution_valid=False,
                        validation_summary=evaluation.validation_summary,
                        findings=[
                            ValidationFindingSchema(
                                finding_id=f.finding_id,
                                validator_name=f.validator_name,
                                severity=f.severity.value,
                                result=f.result.value,
                                explanation=f.explanation,
                                evidence=f.evidence,
                                source_location=f.source_location,
                                recommended_action=f.recommended_action,
                            )
                            for f in evaluation.findings
                        ],
                        supporting_evidence=evaluation.supporting_evidence,
                        unsupported_assumptions=evaluation.unsupported_assumptions,
                        assumption_assessments=[
                            AssumptionAssessmentSchema(
                                assumption=a.assumption,
                                classification=a.classification.value,
                                reason=a.reason,
                            )
                            for a in evaluation.assumption_assessments
                        ],
                        limitations=evaluation.limitations,
                        mutation_plan=evaluation.mutation_plan,
                        experimental_validation=ExperimentalValidationSchema(
                            **evaluation.experimental_validation
                        ),
                        rejection_reason=evaluation.rejection_reason,
                        validated_at=val_record.validated_at.isoformat(),
                    )
                )

            existing_stages = await stage_repo.list_by_run(verification_run_id)
            val_stage_attempt = (
                sum(1 for s in existing_stages if s.stage_id == "property_validation") + 1
            )
            await stage_repo.create(
                run_id=verification_run_id,
                stage_id="property_validation",
                attempt_number=val_stage_attempt,
                status="completed",
                message=(
                    f"Validated {len(results)} properties: {structurally_valid_count} "
                    f"structurally_valid, {rejected_count} rejected."
                ),
                started_at=now_dt,
                execution_metadata={
                    "engineVersion": ENGINE_VERSION,
                    "structurallyValidCount": structurally_valid_count,
                    "rejectedCount": rejected_count,
                },
            )
            await run_repo.update_status(
                run,
                status=run.status,
                current_stage="property_validation",
            )
            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception("Validation persistence failed; transaction rolled back.")
            raise

        return PropertyValidationBatchResponse(
            verification_run_id=verification_run_id,
            validated_count=len(results),
            structurally_valid_count=structurally_valid_count,
            rejected_count=rejected_count,
            results=results,
        )

    async def get_validation_history(
        self, session: AsyncSession, *, property_id: str
    ) -> PropertyValidationHistoryResponse:
        """Retrieve append-only validation history for a property."""
        prop_repo = SemanticPropertyRepository(session)
        val_repo = PropertyValidationRepository(session)

        prop = await prop_repo.get_by_id(property_id)
        if prop is None:
            msg = f"Semantic property '{property_id}' was not found."
            raise PropertyNotFoundError(msg)

        records = await val_repo.list_history(property_id)
        return PropertyValidationHistoryResponse(
            property_id=prop.id,
            current_status=prop.current_status,
            history_count=len(records),
            validations=[
                PropertyValidationHistoryItem(
                    validation_id=r.id,
                    property_id=r.property_id,
                    attempt_number=r.attempt_number,
                    validation_method=r.validation_method,
                    resulting_status=r.resulting_status,
                    structural_valid=r.structural_valid,
                    reference_oracle_valid=r.reference_oracle_valid,
                    execution_valid=r.execution_valid,
                    evidence=r.evidence,
                    rejection_reason=r.rejection_reason,
                    diagnostic_info=r.diagnostic_info,
                    validated_at=r.validated_at.isoformat(),
                )
                for r in records
            ],
        )
