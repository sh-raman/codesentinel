"""Tests for static AST analysis, tokenize comment counting, and non-execution."""

from __future__ import annotations

from pathlib import Path

from codesentinel.pipeline.ast_analyzer import analyze_python_ast
from codesentinel.pipeline.syntax_validator import validate_python_syntax


def _analyze(code: str):
    syntax = validate_python_syntax(code)
    assert syntax.is_valid and syntax.parsed_tree is not None
    return analyze_python_ast(syntax.parsed_tree, code)


def test_function_extraction_parameters_decorators_and_nesting() -> None:
    code = (
        "@staticmethod\n"
        "def compute(a: int, /, b: str = 'x', *args: int, flag: bool = True, **kw: str) -> int:\n"
        '    """Compute something."""\n'
        "    async def inner(y: int) -> int:\n"
        "        return y + 1\n"
        "    return 42\n"
    )
    result = _analyze(code)
    assert result.program_summary.function_count == 2
    assert result.program_summary.async_function_count == 1

    outer = result.functions[0]
    assert outer.name == "compute"
    assert outer.is_async is False
    assert outer.decorators == ["staticmethod"]
    assert outer.docstring == "Compute something."
    assert outer.return_annotation == "int"
    assert outer.nesting_depth == 0
    assert outer.location.lineno == 2

    kinds = [(p.name, p.kind, p.has_default, p.default_repr) for p in outer.parameters]
    assert kinds == [
        ("a", "positional_only", False, None),
        ("b", "positional_or_keyword", True, "'x'"),
        ("args", "var_positional", False, None),
        ("flag", "keyword_only", True, "True"),
        ("kw", "var_keyword", False, None),
    ]

    inner = result.functions[1]
    assert inner.name == "inner"
    assert inner.is_async is True
    assert inner.parent_function == "compute"
    assert inner.nesting_depth == 1


def test_class_extraction_inheritance_methods_and_nesting() -> None:
    code = (
        "@dataclass\n"
        "class Outer(BaseA, BaseB):\n"
        '    """Outer doc."""\n'
        "    class Inner:\n"
        "        def ping(self):\n"
        "            return None\n"
        "    def run(self):\n"
        "        return\n"
    )
    result = _analyze(code)
    assert result.program_summary.class_count == 2
    outer, inner = result.classes
    assert outer.name == "Outer"
    assert outer.bases == ["BaseA", "BaseB"]
    assert outer.decorators == ["dataclass"]
    assert outer.docstring == "Outer doc."
    assert outer.methods == ["run"]
    assert inner.name == "Inner"
    assert inner.parent_class == "Outer"
    assert inner.methods == ["ping"]


def test_import_extraction_and_non_loading() -> None:
    code = (
        "import nonexistent_module_xyz as nm\n"
        "from os import path as os_path\n"
        "from ..utils import helper\n"
    )
    result = _analyze(code)
    assert result.program_summary.import_count == 3
    imp1, imp2, imp3 = result.imports
    assert imp1.kind == "import"
    assert imp1.names[0].name == "nonexistent_module_xyz"
    assert imp1.names[0].alias == "nm"
    assert imp2.kind == "from_import"
    assert imp2.module == "os"
    assert imp2.names[0].alias == "os_path"
    assert imp3.level == 2
    assert imp3.module == "utils"


def test_control_flow_calls_returns_and_comments() -> None:
    code = (
        "# Top-level comment\n"
        "async def process(items):\n"
        "    if not items:\n"
        "        return\n"
        "    elif len(items) == 1:\n"
        "        return None\n"
        "    for item in items:  # inline comment\n"
        "        if item < 0:\n"
        "            continue\n"
        "        if item > 100:\n"
        "            break\n"
        "    while False:\n"
        "        pass\n"
        "    try:\n"
        "        with open('x') as f:\n"
        "            f.read()\n"
        "    except OSError:\n"
        "        raise ValueError('fail')\n"
        "    match len(items):\n"
        "        case 2:\n"
        "            return sum(items, start=0)\n"
    )
    result = _analyze(code)
    assert result.program_summary.comment_lines == 2
    cf_kinds = [cf.kind for cf in result.control_flow]
    expected_kinds = (
        "if",
        "elif",
        "for",
        "while",
        "try",
        "with",
        "raise",
        "break",
        "continue",
        "match",
    )
    for expected in expected_kinds:
        assert expected in cf_kinds

    ret_kinds = [r.kind for r in result.return_statements]
    assert ret_kinds == ["bare_return", "return_none", "return_value"]
    assert result.return_statements[2].value_repr == "sum(items, start=0)"

    call_names = [c.callee_name for c in result.function_calls]
    assert "len" in call_names
    assert "open" in call_names
    assert "read" in call_names
    assert "sum" in call_names


def test_security_submitted_code_is_never_executed(tmp_path: Path) -> None:
    """Verify side-effecting code (file write, default expr, decorator) is never executed."""
    marker = tmp_path / "should_not_exist.txt"
    malicious_code = (
        f"def side_effect(x=(open({str(marker)!r}, 'w').write('boom'))):\n"
        f"    open({str(marker)!r}, 'w').write('boom2')\n"
        f"    return x\n"
        f"side_effect()\n"
    )
    result = _analyze(malicious_code)
    assert result.program_summary.function_count == 1
    assert not marker.exists()
