"""Tests for static Python input validation and syntax validation."""

from __future__ import annotations

import pytest

from codesentinel.pipeline.analysis_service import (
    EmptySourceError,
    SourceSizeExceededError,
    UnsupportedLanguageError,
    validate_source_input,
)
from codesentinel.pipeline.syntax_validator import validate_python_syntax


def test_valid_simple_function() -> None:
    res = validate_python_syntax("def add(a, b):\n    return a + b\n")
    assert res.is_valid is True
    assert res.error_count == 0
    assert res.errors == []
    assert res.warnings == []
    assert res.parsed_tree is not None


def test_valid_multi_function_class_and_async() -> None:
    code = (
        "class Greeter:\n"
        "    def greet(self, name: str) -> str:\n"
        "        return f'Hi {name}'\n\n"
        "async def fetch(url: str):\n"
        "    return url\n"
    )
    res = validate_python_syntax(code)
    assert res.is_valid is True
    assert res.error_count == 0


def test_invalid_syntax_reports_line_and_column() -> None:
    res = validate_python_syntax("def broken(a, b)\n    return a + b\n")
    assert res.is_valid is False
    assert res.error_count == 1
    assert res.parsed_tree is None
    err = res.errors[0]
    assert err.error_type == "SyntaxError"
    assert err.lineno == 1
    assert err.col_offset is not None


def test_unexpected_indentation_detected() -> None:
    res = validate_python_syntax("x = 1\n    y = 2\n")
    assert res.is_valid is False
    assert res.errors[0].error_type == "IndentationError"
    assert res.errors[0].lineno == 2


def test_incomplete_expression_detected() -> None:
    res = validate_python_syntax("result = (1 + 2\n")
    assert res.is_valid is False
    assert res.errors[0].error_type == "SyntaxError"


def test_unicode_source_code_valid() -> None:
    res = validate_python_syntax("def greet():\n    return 'Hello, नमस्ते!'\n")
    assert res.is_valid is True


def test_null_byte_input_handled_safely() -> None:
    res = validate_python_syntax("x = 1\x00")
    assert res.is_valid is False
    assert res.error_count == 1
    assert res.errors[0].error_type in {"SyntaxError", "ValueError"}


def test_input_validation_rejects_empty_whitespace_language_and_oversized() -> None:
    with pytest.raises(EmptySourceError):
        validate_source_input("", "python")

    with pytest.raises(EmptySourceError):
        validate_source_input("   \n\t  ", "python")

    with pytest.raises(UnsupportedLanguageError):
        validate_source_input("console.log(1);", "javascript")

    with pytest.raises(SourceSizeExceededError):
        validate_source_input("x = 1\n" * 20, "python", max_source_length=50)
