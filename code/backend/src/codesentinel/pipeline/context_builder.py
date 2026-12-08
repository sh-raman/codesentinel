"""
Bounded LLM context builder consuming Phase 3 persisted AST & source data.

Never re-parses AST if Phase 3 already persisted `ast_summary_json` and never
silently truncates a function body: if a function's context exceeds
`max_context_chars`, it raises `ContextTooLargeError` so the caller can report
a clear limitation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class ContextSelectionError(ValueError):
    """Raised when requested functions cannot be selected from AST analysis."""


class ContextTooLargeError(ValueError):
    """Raised when a target function context exceeds the configured char limit."""


@dataclass(frozen=True)
class FunctionAnalysisContext:
    """Bounded, structured context for one target function."""

    function_name: str
    is_async: bool
    start_line: int
    end_line: int
    source_slice: str
    parameters: list[dict[str, Any]] = field(default_factory=list)
    return_annotation: str | None = None
    decorators: list[str] = field(default_factory=list)
    docstring: str | None = None
    parent_class: str | None = None
    imports: list[dict[str, Any]] = field(default_factory=list)
    control_flow: list[dict[str, Any]] = field(default_factory=list)
    function_calls: list[dict[str, Any]] = field(default_factory=list)
    return_statements: list[dict[str, Any]] = field(default_factory=list)


def _slice_lines(source_code: str, start_line: int, end_line: int | None) -> str:
    lines = source_code.splitlines()
    start_idx = max(0, start_line - 1)
    end_idx = min(len(lines), end_line if end_line is not None else start_line)
    return "\n".join(lines[start_idx:end_idx])


def build_function_contexts(
    *,
    source_code: str,
    ast_payload: dict[str, Any],
    requested_function_names: list[str] | None,
    max_functions: int,
    max_context_chars: int,
) -> tuple[list[FunctionAnalysisContext], list[str]]:
    """Select target functions from Phase 3 AST data and build bounded contexts.

    Returns (contexts, warnings).
    """
    functions: list[dict[str, Any]] = ast_payload.get("functions") or []
    if not functions:
        msg = "No functions were found in the analyzed Python program."
        raise ContextSelectionError(msg)

    warnings: list[str] = []
    if requested_function_names:
        by_name: dict[str, dict[str, Any]] = {}
        for fn in functions:
            # Prefer outer/first occurrence if duplicate names exist
            by_name.setdefault(fn["name"], fn)
        missing = [name for name in requested_function_names if name not in by_name]
        if missing:
            msg = f"Requested function(s) not found in AST analysis: {', '.join(missing)}"
            raise ContextSelectionError(msg)
        selected = [by_name[name] for name in dict.fromkeys(requested_function_names)]
    else:
        # Prefer top-level or class-method functions (nesting_depth <= 1), falling back to all
        eligible = [fn for fn in functions if fn.get("nestingDepth", 0) <= 1] or functions
        selected = eligible
        if len(selected) > max_functions:
            warnings.append(
                f"Program has {len(selected)} eligible functions; limited to {max_functions}."
            )
            selected = selected[:max_functions]

    if len(selected) > max_functions:
        msg = (
            f"Requested {len(selected)} functions, exceeding the maximum of "
            f"{max_functions} functions per generation request."
        )
        raise ContextSelectionError(msg)

    imports = ast_payload.get("imports") or []
    all_cf = ast_payload.get("controlFlow") or []
    all_calls = ast_payload.get("functionCalls") or []
    all_returns = ast_payload.get("returnStatements") or []

    contexts: list[FunctionAnalysisContext] = []
    for fn in selected:
        loc = fn.get("location") or {}
        start_line = int(loc.get("lineno", 1))
        end_line = int(loc.get("endLineno") or start_line)
        source_slice = _slice_lines(source_code, start_line, end_line)

        if len(source_slice) > max_context_chars:
            msg = (
                f"Function '{fn['name']}' source slice ({len(source_slice)} chars) exceeds "
                f"the configured context limit ({max_context_chars} chars)."
            )
            raise ContextTooLargeError(msg)

        fn_name = fn["name"]
        contexts.append(
            FunctionAnalysisContext(
                function_name=fn_name,
                is_async=bool(fn.get("isAsync", False)),
                start_line=start_line,
                end_line=end_line,
                source_slice=source_slice,
                parameters=fn.get("parameters") or [],
                return_annotation=fn.get("returnAnnotation"),
                decorators=fn.get("decorators") or [],
                docstring=fn.get("docstring"),
                parent_class=fn.get("parentClass"),
                imports=imports,
                control_flow=[c for c in all_cf if c.get("enclosingFunction") == fn_name],
                function_calls=[c for c in all_calls if c.get("enclosingFunction") == fn_name],
                return_statements=[r for r in all_returns if r.get("enclosingFunction") == fn_name],
            )
        )

    return contexts, warnings
