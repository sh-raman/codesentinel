"""
Pydantic v2 response schemas for Python syntax validation and AST analysis.

All models inherit camelCase JSON alias serialization to stay consistent with
the frontend TypeScript contracts. Note that `colOffset` and `endColOffset`
preserve Python AST's UTF-8 byte offsets rather than character indices.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from codesentinel.schemas.response import AstSummary


class _AnalysisModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class SourceLocation(_AnalysisModel):
    """AST source-position metadata (columns are UTF-8 byte offsets)."""

    lineno: int
    col_offset: int = Field(alias="colOffset")
    end_lineno: int | None = Field(alias="endLineno", default=None)
    end_col_offset: int | None = Field(alias="endColOffset", default=None)


class SyntaxErrorDetail(_AnalysisModel):
    """Structured syntax error diagnostic."""

    error_type: str = Field(alias="errorType")
    message: str
    lineno: int | None = None
    col_offset: int | None = Field(alias="colOffset", default=None)
    end_lineno: int | None = Field(alias="endLineno", default=None)
    end_offset: int | None = Field(alias="endOffset", default=None)
    text: str | None = None


class SyntaxValidationResult(_AnalysisModel):
    """Structured outcome of static syntax validation."""

    is_valid: bool = Field(alias="isValid")
    language: Literal["python"] = "python"
    error_count: int = Field(alias="errorCount", ge=0)
    errors: list[SyntaxErrorDetail] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    validation_duration_ms: float = Field(alias="validationDurationMs", ge=0.0)


class ProgramSummary(_AnalysisModel):
    """Aggregate structural metrics extracted from Python source."""

    total_lines: int = Field(alias="totalLines", ge=0)
    non_empty_lines: int = Field(alias="nonEmptyLines", ge=0)
    comment_lines: int = Field(alias="commentLines", ge=0)
    function_count: int = Field(alias="functionCount", ge=0)
    async_function_count: int = Field(alias="asyncFunctionCount", ge=0)
    class_count: int = Field(alias="classCount", ge=0)
    import_count: int = Field(alias="importCount", ge=0)
    function_call_count: int = Field(alias="functionCallCount", ge=0)
    conditional_count: int = Field(alias="conditionalCount", ge=0)
    loop_count: int = Field(alias="loopCount", ge=0)
    return_count: int = Field(alias="returnCount", ge=0)
    exception_block_count: int = Field(alias="exceptionBlockCount", ge=0)


class ParameterInfo(_AnalysisModel):
    """Static representation of a function parameter."""

    name: str
    kind: str
    has_default: bool = Field(alias="hasDefault", default=False)
    default_repr: str | None = Field(alias="defaultRepr", default=None)
    annotation: str | None = None


class FunctionInfo(_AnalysisModel):
    """Extracted function or async function definition."""

    name: str
    is_async: bool = Field(alias="isAsync")
    parameters: list[ParameterInfo] = Field(default_factory=list)
    return_annotation: str | None = Field(alias="returnAnnotation", default=None)
    decorators: list[str] = Field(default_factory=list)
    docstring: str | None = None
    location: SourceLocation
    nesting_depth: int = Field(alias="nestingDepth", ge=0)
    parent_function: str | None = Field(alias="parentFunction", default=None)
    parent_class: str | None = Field(alias="parentClass", default=None)


class ClassInfo(_AnalysisModel):
    """Extracted class definition."""

    name: str
    bases: list[str] = Field(default_factory=list)
    decorators: list[str] = Field(default_factory=list)
    docstring: str | None = None
    methods: list[str] = Field(default_factory=list)
    location: SourceLocation
    nesting_depth: int = Field(alias="nestingDepth", ge=0)
    parent_class: str | None = Field(alias="parentClass", default=None)


class ImportAliasInfo(_AnalysisModel):
    """Imported symbol name and optional alias."""

    name: str
    alias: str | None = None


class ImportInfo(_AnalysisModel):
    """Extracted static import statement."""

    kind: Literal["import", "from_import"]
    module: str | None = None
    names: list[ImportAliasInfo] = Field(default_factory=list)
    level: int = Field(ge=0)
    location: SourceLocation


class ControlFlowInfo(_AnalysisModel):
    """Extracted control-flow node."""

    kind: str
    location: SourceLocation
    enclosing_function: str | None = Field(alias="enclosingFunction", default=None)


class FunctionCallInfo(_AnalysisModel):
    """Extracted static call site."""

    callee: str
    callee_name: str | None = Field(alias="calleeName", default=None)
    positional_arg_count: int = Field(alias="positionalArgCount", ge=0)
    keyword_arg_names: list[str] = Field(alias="keywordArgNames", default_factory=list)
    location: SourceLocation
    enclosing_function: str | None = Field(alias="enclosingFunction", default=None)


class ReturnStatementInfo(_AnalysisModel):
    """Extracted return statement."""

    kind: Literal["bare_return", "return_none", "return_value"]
    value_repr: str | None = Field(alias="valueRepr", default=None)
    location: SourceLocation
    enclosing_function: str | None = Field(alias="enclosingFunction", default=None)


class AnalysisMetadata(_AnalysisModel):
    """Metadata describing the static analyzer run."""

    analyzer_version: str = Field(alias="analyzerVersion")
    python_version: str = Field(alias="pythonVersion")
    analyzed_at: str = Field(alias="analyzedAt")


class AnalysisResponse(_AnalysisModel):
    """Complete response returned by POST /api/v1/analyze."""

    run_id: str | None = Field(alias="runId", default=None)
    analysis_status: Literal["completed", "syntax_invalid"] = Field(alias="analysisStatus")
    syntax_validation: SyntaxValidationResult = Field(alias="syntaxValidation")
    ast: AstSummary | None = None
    program_summary: ProgramSummary | None = Field(alias="programSummary", default=None)
    functions: list[FunctionInfo] = Field(default_factory=list)
    classes: list[ClassInfo] = Field(default_factory=list)
    imports: list[ImportInfo] = Field(default_factory=list)
    control_flow: list[ControlFlowInfo] = Field(alias="controlFlow", default_factory=list)
    function_calls: list[FunctionCallInfo] = Field(alias="functionCalls", default_factory=list)
    return_statements: list[ReturnStatementInfo] = Field(
        alias="returnStatements", default_factory=list
    )
    analysis_metadata: AnalysisMetadata = Field(alias="analysisMetadata")
