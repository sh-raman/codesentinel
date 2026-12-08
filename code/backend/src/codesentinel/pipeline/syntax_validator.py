"""
Python syntax validation service (static only — never executes user code).

Uses Python's built-in `ast.parse()` to validate syntax and capture
structured diagnostic locations (line, UTF-8 byte column offset, end line/col).
"""

from __future__ import annotations

import ast
import time
from dataclasses import dataclass, field


@dataclass(frozen=True)
class SyntaxErrorDiagnostic:
    """Structured syntax error extracted from Python's parser."""

    error_type: str
    message: str
    lineno: int | None = None
    col_offset: int | None = None
    end_lineno: int | None = None
    end_offset: int | None = None
    text: str | None = None


@dataclass(frozen=True)
class SyntaxValidationOutcome:
    """Result of static Python syntax validation."""

    is_valid: bool
    language: str
    error_count: int
    errors: list[SyntaxErrorDiagnostic] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    validation_duration_ms: float = 0.0
    parsed_tree: ast.Module | None = None


def validate_python_syntax(source_code: str) -> SyntaxValidationOutcome:
    """Validate Python syntax using `ast.parse` without executing the code.

    Returns a `SyntaxValidationOutcome` containing `parsed_tree` when valid so
    downstream AST analysis does not need to parse the same source twice.
    """
    start = time.perf_counter()

    try:
        tree = ast.parse(source_code, filename="<submitted>", mode="exec")
        duration_ms = round((time.perf_counter() - start) * 1000, 3)
        return SyntaxValidationOutcome(
            is_valid=True,
            language="python",
            error_count=0,
            errors=[],
            warnings=[],
            validation_duration_ms=duration_ms,
            parsed_tree=tree,
        )
    except SyntaxError as exc:
        duration_ms = round((time.perf_counter() - start) * 1000, 3)
        snippet = exc.text.rstrip("\r\n")[:200] if isinstance(exc.text, str) else None
        diagnostic = SyntaxErrorDiagnostic(
            error_type=type(exc).__name__,
            message=exc.msg or "Invalid Python syntax.",
            lineno=exc.lineno,
            col_offset=exc.offset,
            end_lineno=getattr(exc, "end_lineno", None),
            end_offset=getattr(exc, "end_offset", None),
            text=snippet,
        )
        return SyntaxValidationOutcome(
            is_valid=False,
            language="python",
            error_count=1,
            errors=[diagnostic],
            warnings=[],
            validation_duration_ms=duration_ms,
            parsed_tree=None,
        )
    except ValueError as exc:
        # e.g., source code containing null bytes
        duration_ms = round((time.perf_counter() - start) * 1000, 3)
        diagnostic = SyntaxErrorDiagnostic(
            error_type=type(exc).__name__,
            message=str(exc) or "Invalid source input for Python parser.",
        )
        return SyntaxValidationOutcome(
            is_valid=False,
            language="python",
            error_count=1,
            errors=[diagnostic],
            warnings=[],
            validation_duration_ms=duration_ms,
            parsed_tree=None,
        )
