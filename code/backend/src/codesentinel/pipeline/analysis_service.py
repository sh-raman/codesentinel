"""
Analysis orchestration service coordinating input validation, syntax validation,
AST analysis, and atomic database persistence.

This module is independent of FastAPI so it can be unit-tested directly.
"""

from __future__ import annotations

import logging
import platform
from dataclasses import asdict
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.config import settings
from codesentinel.database.base import utc_now
from codesentinel.database.repositories import (
    PipelineStageRepository,
    SourceProgramRepository,
    VerificationRunRepository,
)
from codesentinel.pipeline.ast_analyzer import (
    ANALYZER_VERSION,
    AstAnalysisResult,
    analyze_python_ast,
)
from codesentinel.pipeline.syntax_validator import (
    SyntaxValidationOutcome,
    validate_python_syntax,
)
from codesentinel.schemas.analysis import (
    AnalysisMetadata,
    AnalysisResponse,
    ClassInfo,
    ControlFlowInfo,
    FunctionCallInfo,
    FunctionInfo,
    ImportAliasInfo,
    ImportInfo,
    ParameterInfo,
    ProgramSummary,
    ReturnStatementInfo,
    SourceLocation,
    SyntaxErrorDetail,
    SyntaxValidationResult,
)
from codesentinel.schemas.response import AstSummary

logger = logging.getLogger(__name__)


class InputValidationError(ValueError):
    """Raised when submitted source input fails pre-parse validation."""


class EmptySourceError(InputValidationError):
    """Raised when source code is empty or whitespace-only."""


class UnsupportedLanguageError(InputValidationError):
    """Raised when language is not 'python'."""


class SourceSizeExceededError(InputValidationError):
    """Raised when source code exceeds the configured maximum length."""


def validate_source_input(
    source_code: object,
    language: str,
    *,
    max_source_length: int | None = None,
) -> None:
    """Validate submitted source input before parsing without truncating it."""
    if not isinstance(source_code, str):
        msg = "Source code must be a string."
        raise InputValidationError(msg)

    if language != "python":
        msg = f"Unsupported language '{language}'. Only 'python' is supported."
        raise UnsupportedLanguageError(msg)

    if not source_code or not source_code.strip():
        msg = "Source code must not be empty or whitespace-only."
        raise EmptySourceError(msg)

    limit = max_source_length if max_source_length is not None else settings.max_source_length
    if len(source_code) > limit:
        msg = (
            f"Source code length ({len(source_code)} characters) exceeds the "
            f"maximum allowed limit of {limit} characters."
        )
        raise SourceSizeExceededError(msg)


def _build_syntax_schema(outcome: SyntaxValidationOutcome) -> SyntaxValidationResult:
    return SyntaxValidationResult(
        is_valid=outcome.is_valid,
        language="python",
        error_count=outcome.error_count,
        errors=[
            SyntaxErrorDetail(
                error_type=e.error_type,
                message=e.message,
                lineno=e.lineno,
                col_offset=e.col_offset,
                end_lineno=e.end_lineno,
                end_offset=e.end_offset,
                text=e.text,
            )
            for e in outcome.errors
        ],
        warnings=list(outcome.warnings),
        validation_duration_ms=outcome.validation_duration_ms,
    )


def _to_loc(loc) -> SourceLocation:
    return SourceLocation(
        lineno=loc.lineno,
        col_offset=loc.col_offset,
        end_lineno=loc.end_lineno,
        end_col_offset=loc.end_col_offset,
    )


def _build_analysis_response(
    syntax_outcome: SyntaxValidationOutcome,
    ast_result: AstAnalysisResult | None,
    *,
    run_id: str | None = None,
) -> AnalysisResponse:
    analyzed_at = utc_now().isoformat()
    metadata = AnalysisMetadata(
        analyzer_version=ANALYZER_VERSION,
        python_version=platform.python_version(),
        analyzed_at=analyzed_at,
    )
    syntax_schema = _build_syntax_schema(syntax_outcome)

    if not syntax_outcome.is_valid or ast_result is None:
        return AnalysisResponse(
            run_id=run_id,
            analysis_status="syntax_invalid",
            syntax_validation=syntax_schema,
            ast=None,
            program_summary=None,
            analysis_metadata=metadata,
        )

    frontend_summary = ast_result.to_frontend_ast_summary()
    ast_summary = AstSummary.model_validate(frontend_summary)
    ps = ast_result.program_summary

    return AnalysisResponse(
        run_id=run_id,
        analysis_status="completed",
        syntax_validation=syntax_schema,
        ast=ast_summary,
        program_summary=ProgramSummary(
            total_lines=ps.total_lines,
            non_empty_lines=ps.non_empty_lines,
            comment_lines=ps.comment_lines,
            function_count=ps.function_count,
            async_function_count=ps.async_function_count,
            class_count=ps.class_count,
            import_count=ps.import_count,
            function_call_count=ps.function_call_count,
            conditional_count=ps.conditional_count,
            loop_count=ps.loop_count,
            return_count=ps.return_count,
            exception_block_count=ps.exception_block_count,
        ),
        functions=[
            FunctionInfo(
                name=f.name,
                is_async=f.is_async,
                parameters=[
                    ParameterInfo(
                        name=p.name,
                        kind=p.kind,
                        has_default=p.has_default,
                        default_repr=p.default_repr,
                        annotation=p.annotation,
                    )
                    for p in f.parameters
                ],
                return_annotation=f.return_annotation,
                decorators=f.decorators,
                docstring=f.docstring,
                location=_to_loc(f.location),
                nesting_depth=f.nesting_depth,
                parent_function=f.parent_function,
                parent_class=f.parent_class,
            )
            for f in ast_result.functions
        ],
        classes=[
            ClassInfo(
                name=c.name,
                bases=c.bases,
                decorators=c.decorators,
                docstring=c.docstring,
                methods=c.methods,
                location=_to_loc(c.location),
                nesting_depth=c.nesting_depth,
                parent_class=c.parent_class,
            )
            for c in ast_result.classes
        ],
        imports=[
            ImportInfo(
                kind=i.kind,  # type: ignore[arg-type]
                module=i.module,
                names=[ImportAliasInfo(name=a.name, alias=a.alias) for a in i.names],
                level=i.level,
                location=_to_loc(i.location),
            )
            for i in ast_result.imports
        ],
        control_flow=[
            ControlFlowInfo(
                kind=cf.kind,
                location=_to_loc(cf.location),
                enclosing_function=cf.enclosing_function,
            )
            for cf in ast_result.control_flow
        ],
        function_calls=[
            FunctionCallInfo(
                callee=fc.callee,
                callee_name=fc.callee_name,
                positional_arg_count=fc.positional_arg_count,
                keyword_arg_names=fc.keyword_arg_names,
                location=_to_loc(fc.location),
                enclosing_function=fc.enclosing_function,
            )
            for fc in ast_result.function_calls
        ],
        return_statements=[
            ReturnStatementInfo(
                kind=rs.kind,  # type: ignore[arg-type]
                value_repr=rs.value_repr,
                location=_to_loc(rs.location),
                enclosing_function=rs.enclosing_function,
            )
            for rs in ast_result.return_statements
        ],
        analysis_metadata=metadata,
    )


class AnalysisService:
    """Coordinates static input validation, syntax validation, AST analysis, and persistence."""

    def __init__(self, *, max_source_length: int | None = None) -> None:
        self.max_source_length = max_source_length

    def analyze_source(
        self,
        source_code: str,
        *,
        language: str = "python",
    ) -> AnalysisResponse:
        """Run input validation, syntax validation, and AST analysis without DB persistence."""
        validate_source_input(
            source_code,
            language,
            max_source_length=self.max_source_length,
        )

        syntax_outcome = validate_python_syntax(source_code)
        if not syntax_outcome.is_valid or syntax_outcome.parsed_tree is None:
            return _build_analysis_response(syntax_outcome, None)

        ast_result = analyze_python_ast(syntax_outcome.parsed_tree, source_code)
        return _build_analysis_response(syntax_outcome, ast_result)

    async def analyze_and_persist(
        self,
        session: AsyncSession,
        *,
        source_code: str,
        language: str = "python",
        project_name: str | None = None,
        file_name: str | None = None,
    ) -> AnalysisResponse:
        """Analyze source code and persist run, source, stages, and AST evidence atomically."""
        validate_source_input(
            source_code,
            language,
            max_source_length=self.max_source_length,
        )

        syntax_outcome = validate_python_syntax(source_code)
        ast_result: AstAnalysisResult | None = None
        if syntax_outcome.is_valid and syntax_outcome.parsed_tree is not None:
            ast_result = analyze_python_ast(syntax_outcome.parsed_tree, source_code)

        response_preview = _build_analysis_response(syntax_outcome, ast_result)

        resolved_project = project_name
        if not resolved_project:
            if response_preview.ast is not None:
                resolved_project = response_preview.ast.function_name
            else:
                resolved_project = "python_analysis"

        prog_repo = SourceProgramRepository(session)
        run_repo = VerificationRunRepository(session)
        stage_repo = PipelineStageRepository(session)

        try:
            now = utc_now()
            prog = await prog_repo.create(
                source_code=source_code,
                language="python",
                file_name=file_name,
            )

            run = await run_repo.create(
                project_name=resolved_project,
                source_program_id=prog.id,
                language="python",
                status="running",
                current_stage="submission",
                submitted_at=now,
                execution_metadata={
                    "mode": "static_analysis",
                    "analyzerVersion": ANALYZER_VERSION,
                    "pythonVersion": platform.python_version(),
                },
            )

            await stage_repo.create(
                run_id=run.id,
                stage_id="submission",
                status="completed",
                message="Source input validated and stored.",
                started_at=now,
            )

            if syntax_outcome.is_valid and ast_result is not None:
                await stage_repo.create(
                    run_id=run.id,
                    stage_id="syntax_validation",
                    status="completed",
                    message="Python syntax validation passed.",
                    started_at=now,
                    execution_metadata={"durationMs": syntax_outcome.validation_duration_ms},
                )
                await stage_repo.create(
                    run_id=run.id,
                    stage_id="ast_analysis",
                    status="completed",
                    message="Static AST structural analysis completed.",
                    started_at=now,
                )

                ast_payload: dict[str, Any] = response_preview.model_dump(
                    by_alias=True,
                    exclude={"run_id", "syntax_validation"},
                )
                await run_repo.update_status(
                    run,
                    status="passed",
                    current_stage="ast_analysis",
                    ast_summary_json=ast_payload,
                    completed_at=utc_now(),
                )
            else:
                first_err = syntax_outcome.errors[0] if syntax_outcome.errors else None
                err_msg = first_err.message if first_err else "Python syntax validation failed."
                await stage_repo.create(
                    run_id=run.id,
                    stage_id="syntax_validation",
                    status="failed",
                    message="Python syntax validation failed.",
                    started_at=now,
                    execution_metadata={
                        "durationMs": syntax_outcome.validation_duration_ms,
                        "errors": [asdict(e) for e in syntax_outcome.errors],
                    },
                )
                await stage_repo.create(
                    run_id=run.id,
                    stage_id="ast_analysis",
                    status="skipped",
                    message="Skipped because syntax validation failed.",
                )
                await run_repo.update_status(
                    run,
                    status="failed",
                    current_stage="syntax_validation",
                    error_message=err_msg,
                    completed_at=utc_now(),
                )

            await session.commit()
            logger.info("Persisted analysis run %s with status=%s", run.id, run.status)
            return response_preview.model_copy(update={"run_id": run.id})
        except Exception:
            await session.rollback()
            logger.exception("Failed to persist analysis run; transaction rolled back.")
            raise
