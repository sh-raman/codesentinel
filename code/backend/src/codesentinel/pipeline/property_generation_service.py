"""
Provider-independent semantic property generation service.

Coordinates:
1. Loading an analyzed VerificationRun and its SourceProgram.
2. Building bounded function-level contexts from Phase 3 AST data.
3. Invoking the configured LLMProvider with versioned injection-hardened prompts.
4. Validating untrusted LLM JSON output via strict Pydantic schemas.
5. Persisting candidate SemanticPropertyRecord rows and provenance atomically.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.config import settings
from codesentinel.database.base import utc_now
from codesentinel.database.models.semantic_property import SemanticPropertyRecord
from codesentinel.database.repositories import (
    PipelineStageRepository,
    SemanticPropertyRepository,
    VerificationRunRepository,
)
from codesentinel.llm.base import LLMGenerationRequest, LLMProvider
from codesentinel.llm.errors import LLMError
from codesentinel.llm.prompts import (
    PROMPT_VERSION,
    SYSTEM_INSTRUCTION,
    build_property_generation_prompt,
)
from codesentinel.llm.schemas import (
    LLMPropertyGenerationPayload,
    parse_and_validate_llm_output,
)
from codesentinel.pipeline.context_builder import build_function_contexts
from codesentinel.schemas.properties import (
    FunctionGenerationOutcome,
    GeneratedPropertyResponse,
    PropertyGenerationResponse,
)

logger = logging.getLogger(__name__)


class RunNotFoundError(ValueError):
    """Raised when the requested verificationRunId does not exist."""


class AnalysisNotCompletedError(ValueError):
    """Raised when the run has not completed syntax validation and AST analysis."""


def _record_to_response(record: SemanticPropertyRecord) -> GeneratedPropertyResponse:
    meta: dict[str, Any] = record.property_metadata or {}
    preconditions_list = meta.get("preconditionsList")
    if not isinstance(preconditions_list, list):
        preconditions_list = [record.preconditions] if record.preconditions else []

    return GeneratedPropertyResponse(
        id=record.id,
        verification_run_id=record.run_id,
        function_name=record.function_name or "<unknown>",
        code_location=record.code_location,
        category=record.category,
        description=record.description,
        preconditions=preconditions_list,
        expected_behavior=record.expected_behavior,
        formal_representation=record.formal_representation,
        explanation=record.explanation,
        assumptions=meta.get("assumptions") or [],
        source_evidence=meta.get("sourceEvidence") or [],
        confidence=meta.get("confidence"),
        status="candidate",
        provider=meta.get("provider") or record.generation_source,
        model=meta.get("model") or "unknown",
        prompt_version=meta.get("promptVersion") or PROMPT_VERSION,
        generation_attempt=int(meta.get("generationAttempt") or 1),
        generated_at=meta.get("generatedAt") or record.created_at.isoformat(),
    )


class PropertyGenerationService:
    """Orchestrates candidate semantic property generation and persistence."""

    def __init__(
        self,
        provider: LLMProvider,
        *,
        max_functions: int | None = None,
        max_context_chars: int | None = None,
        max_properties_per_function: int | None = None,
        max_output_tokens: int | None = None,
    ) -> None:
        self._provider = provider
        self._max_functions = (
            max_functions if max_functions is not None else settings.llm_max_functions_per_request
        )
        self._max_context_chars = (
            max_context_chars if max_context_chars is not None else settings.llm_max_context_chars
        )
        self._max_properties_per_function = (
            max_properties_per_function
            if max_properties_per_function is not None
            else settings.llm_max_properties_per_function
        )
        self._max_output_tokens = (
            max_output_tokens if max_output_tokens is not None else settings.llm_max_output_tokens
        )

    async def generate_for_run(
        self,
        session: AsyncSession,
        *,
        verification_run_id: str,
        function_names: list[str] | None = None,
        regenerate: bool = False,
    ) -> PropertyGenerationResponse:
        """Generate and persist candidate properties for an analyzed verification run."""
        run_repo = VerificationRunRepository(session)
        prop_repo = SemanticPropertyRepository(session)
        stage_repo = PipelineStageRepository(session)

        run = await run_repo.get_with_full_evidence(verification_run_id)
        if run is None:
            msg = f"Verification run '{verification_run_id}' was not found."
            raise RunNotFoundError(msg)

        if run.status != "passed" or not run.ast_summary_json:
            msg = (
                f"Verification run '{verification_run_id}' has not completed syntax "
                f"validation and AST analysis (current status='{run.status}')."
            )
            raise AnalysisNotCompletedError(msg)

        contexts, context_warnings = build_function_contexts(
            source_code=run.source_program.source_code,
            ast_payload=run.ast_summary_json,
            requested_function_names=function_names,
            max_functions=self._max_functions,
            max_context_chars=self._max_context_chars,
        )

        existing_props = await prop_repo.list_by_run(verification_run_id)
        existing_by_fn: dict[str, list[SemanticPropertyRecord]] = {}
        for rec in existing_props:
            if rec.function_name:
                existing_by_fn.setdefault(rec.function_name, []).append(rec)

        existing_stages = await stage_repo.list_by_run(verification_run_id)
        prior_gen_attempts = sum(1 for s in existing_stages if s.stage_id == "property_generation")
        stage_attempt = prior_gen_attempts + 1

        persisted_responses: list[GeneratedPropertyResponse] = []
        function_outcomes: list[FunctionGenerationOutcome] = []
        all_limitations: list[str] = []
        warnings: list[str] = list(context_warnings)

        first_provider_error: LLMError | None = None
        any_new_call = False
        any_success = False
        now_dt = utc_now()
        now_iso = now_dt.isoformat()

        for ctx in contexts:
            prior_for_fn = existing_by_fn.get(ctx.function_name, [])
            if prior_for_fn and not regenerate:
                any_success = True
                persisted_responses.extend(_record_to_response(r) for r in prior_for_fn)
                function_outcomes.append(
                    FunctionGenerationOutcome(
                        function_name=ctx.function_name,
                        status="reused_existing",
                        property_count=len(prior_for_fn),
                        reused_existing=True,
                    )
                )
                continue

            any_new_call = True
            max_fn_attempt = max(
                (
                    int((r.property_metadata or {}).get("generationAttempt") or 1)
                    for r in prior_for_fn
                ),
                default=0,
            )
            fn_attempt = max_fn_attempt + 1

            prompt = build_property_generation_prompt(
                ctx, max_properties=self._max_properties_per_function
            )
            llm_req = LLMGenerationRequest(
                system_instruction=SYSTEM_INSTRUCTION,
                user_prompt=prompt,
                response_schema=LLMPropertyGenerationPayload,
                max_output_tokens=self._max_output_tokens,
            )

            try:
                llm_resp = await self._provider.generate_structured(llm_req)
                validated = parse_and_validate_llm_output(
                    llm_resp.raw_text,
                    max_properties=self._max_properties_per_function,
                    provider=llm_resp.provider,
                )
            except LLMError as exc:
                logger.warning(
                    "Property generation failed for run=%s function=%s error=%s",
                    verification_run_id,
                    ctx.function_name,
                    type(exc).__name__,
                )
                if first_provider_error is None:
                    first_provider_error = exc
                function_outcomes.append(
                    FunctionGenerationOutcome(
                        function_name=ctx.function_name,
                        status="failed",
                        property_count=0,
                        reused_existing=False,
                        error=str(exc),
                    )
                )
                continue

            any_success = True
            code_loc = f"lines {ctx.start_line}-{ctx.end_line}"
            usage_dict = (
                {
                    "promptTokens": llm_resp.usage.prompt_tokens,
                    "candidatesTokens": llm_resp.usage.candidates_tokens,
                    "totalTokens": llm_resp.usage.total_tokens,
                }
                if llm_resp.usage is not None
                else None
            )

            created_records: list[SemanticPropertyRecord] = []
            for item in validated.properties:
                precond_str = json.dumps(item.preconditions) if item.preconditions else None
                metadata: dict[str, Any] = {
                    "provider": llm_resp.provider,
                    "model": llm_resp.model,
                    "promptVersion": PROMPT_VERSION,
                    "generationAttempt": fn_attempt,
                    "confidence": item.confidence,
                    "assumptions": item.assumptions,
                    "sourceEvidence": item.source_evidence,
                    "preconditionsList": item.preconditions,
                    "generatedAt": now_iso,
                    "usage": usage_dict,
                }
                record = await prop_repo.create(
                    run_id=verification_run_id,
                    function_name=ctx.function_name,
                    code_location=code_loc,
                    category=item.category.value,
                    description=item.description,
                    preconditions=precond_str,
                    expected_behavior=item.expected_behavior,
                    formal_representation=item.formal_representation,
                    generation_source=llm_resp.provider,
                    explanation=item.explanation,
                    current_status="candidate",
                    property_metadata=metadata,
                )
                created_records.append(record)

            persisted_responses.extend(_record_to_response(r) for r in created_records)
            all_limitations.extend(validated.limitations)
            function_outcomes.append(
                FunctionGenerationOutcome(
                    function_name=ctx.function_name,
                    status="completed",
                    property_count=len(created_records),
                    reused_existing=False,
                    limitations=validated.limitations,
                    uncertainty_notes=validated.uncertainty_notes,
                )
            )

        if not any_success and first_provider_error is not None:
            await session.rollback()
            raise first_provider_error

        any_failed = any(o.status == "failed" for o in function_outcomes)
        gen_status = "partial_failure" if any_failed else "completed"

        try:
            if any_new_call:
                await stage_repo.create(
                    run_id=verification_run_id,
                    stage_id="property_generation",
                    attempt_number=stage_attempt,
                    status="completed",
                    message=(
                        f"Generated {len(persisted_responses)} candidate properties "
                        f"via {self._provider.provider_name}/{self._provider.model_name}."
                    ),
                    started_at=now_dt,
                    execution_metadata={
                        "provider": self._provider.provider_name,
                        "model": self._provider.model_name,
                        "promptVersion": PROMPT_VERSION,
                        "generationStatus": gen_status,
                    },
                )
                await run_repo.update_status(
                    run,
                    status=run.status,
                    current_stage="property_generation",
                )
            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception("Database persistence failed during property generation.")
            raise

        return PropertyGenerationResponse(
            verification_run_id=verification_run_id,
            generation_status=gen_status,
            provider=self._provider.provider_name,
            model=self._provider.model_name,
            prompt_version=PROMPT_VERSION,
            generated_count=len(persisted_responses),
            properties=persisted_responses,
            function_outcomes=function_outcomes,
            warnings=warnings,
            limitations=list(dict.fromkeys(all_limitations)),
            generated_at=now_iso,
        )
