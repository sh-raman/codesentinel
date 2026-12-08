"""
Algorithm-agnostic AST and lexical evidence helpers.

Inspects Phase 3 AST payloads and submitted Python source slices without
ever executing, evaluating, or importing user-submitted code.
"""

from __future__ import annotations

import ast
import builtins
import re
from dataclasses import dataclass
from typing import Any

_LINE_RANGE_RE = re.compile(r"\blines?\s+(\d+)(?:\s*[-\u2013]\s*(\d+))?", re.IGNORECASE)
_BACKTICK_IDENT_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)`")

# Standard Python builtins + common property-notation symbols allowed in formal expressions
_ALLOWED_FORMAL_NAMES: frozenset[str] = frozenset(dir(builtins)) | {
    "result",
    "res",
    "ret",
    "output",
    "out",
    "raises",
    "self",
    "cls",
    "None",
    "True",
    "False",
}

# Calls/imports that indicate non-determinism, I/O, or external state
_IO_OR_STATE_INDICATORS: frozenset[str] = frozenset(
    {
        "open",
        "print",
        "input",
        "read",
        "write",
        "random",
        "randint",
        "choice",
        "shuffle",
        "time",
        "sleep",
        "now",
        "today",
        "utcnow",
        "getenv",
        "environ",
        "requests",
        "httpx",
        "urlopen",
        "sqlite3",
        "connect",
        "execute",
    }
)


@dataclass(frozen=True)
class FunctionEvidence:
    """Resolved Phase 3 AST evidence for a target function."""

    name: str
    is_async: bool
    start_line: int
    end_line: int
    parameter_names: list[str]
    annotated_parameters: list[str]
    has_return_annotation: bool
    docstring: str | None
    parent_class: str | None
    return_statements: list[dict[str, Any]]
    control_flow: list[dict[str, Any]]
    function_calls: list[dict[str, Any]]
    source_slice: str


def resolve_function_evidence(
    ast_payload: dict[str, Any],
    source_code: str,
    function_name: str | None,
) -> FunctionEvidence | None:
    """Resolve a target function's Phase 3 AST metadata and source slice."""
    if not function_name:
        return None
    functions: list[dict[str, Any]] = ast_payload.get("functions") or []
    match = next((fn for fn in functions if fn.get("name") == function_name), None)
    if match is None:
        return None

    loc = match.get("location") or {}
    start_line = int(loc.get("lineno") or 1)
    end_line = int(loc.get("endLineno") or start_line)
    lines = source_code.splitlines()
    source_slice = "\n".join(lines[max(0, start_line - 1) : min(len(lines), end_line)])

    params: list[dict[str, Any]] = match.get("parameters") or []
    param_names = [str(p["name"]) for p in params if p.get("name")]
    annotated_params = [str(p["name"]) for p in params if p.get("name") and p.get("annotation")]

    all_returns = ast_payload.get("returnStatements") or []
    all_cf = ast_payload.get("controlFlow") or []
    all_calls = ast_payload.get("functionCalls") or []

    return FunctionEvidence(
        name=function_name,
        is_async=bool(match.get("isAsync", False)),
        start_line=start_line,
        end_line=end_line,
        parameter_names=param_names,
        annotated_parameters=annotated_params,
        has_return_annotation=bool(match.get("returnAnnotation")),
        docstring=match.get("docstring"),
        parent_class=match.get("parentClass"),
        return_statements=[r for r in all_returns if r.get("enclosingFunction") == function_name],
        control_flow=[c for c in all_cf if c.get("enclosingFunction") == function_name],
        function_calls=[c for c in all_calls if c.get("enclosingFunction") == function_name],
        source_slice=source_slice,
    )


def extract_line_ranges(text: str | None) -> list[tuple[int, int]]:
    """Extract (start, end) 1-based line ranges referenced in text."""
    if not text:
        return []
    ranges: list[tuple[int, int]] = []
    for m in _LINE_RANGE_RE.finditer(text):
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else start
        ranges.append((start, end))
    return ranges


def _collect_target_names(target: ast.AST) -> set[str]:
    """Collect variable names bound by a comprehension target."""
    return {
        node.id
        for node in ast.walk(target)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }


def _collect_free_names(
    node: ast.AST,
    bound_names: frozenset[str],
    out: set[str],
) -> None:
    """Collect unbound `ast.Name` load references while respecting comprehension scopes."""
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        local_bound = set(bound_names)
        for gen in node.generators:
            _collect_free_names(gen.iter, frozenset(local_bound), out)
            local_bound |= _collect_target_names(gen.target)
            for if_clause in gen.ifs:
                _collect_free_names(if_clause, frozenset(local_bound), out)
        if isinstance(node, ast.DictComp):
            _collect_free_names(node.key, frozenset(local_bound), out)
            _collect_free_names(node.value, frozenset(local_bound), out)
        else:
            _collect_free_names(node.elt, frozenset(local_bound), out)
        return

    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
        if node.id not in bound_names:
            out.add(node.id)
        return

    for child in ast.iter_child_nodes(node):
        _collect_free_names(child, bound_names, out)


def check_formal_expression(expr: str) -> tuple[bool, set[str], str | None]:
    """Parse a formal expression safely with `ast.parse(..., mode='eval')`.

    Returns (is_valid_syntax, free_referenced_names, error_message).
    """
    try:
        tree = ast.parse(expr.strip(), filename="<formal_expr>", mode="eval")
    except SyntaxError as exc:
        return False, set(), exc.msg or "Invalid formal expression syntax"

    names: set[str] = set()
    _collect_free_names(tree.body, frozenset(), names)
    return True, names, None


def extract_backtick_identifiers(text: str) -> set[str]:
    """Extract backtick-quoted identifiers like `x` or `total` from prose."""
    return set(_BACKTICK_IDENT_RE.findall(text))


def detect_runtime_dependencies(
    fn_evidence: FunctionEvidence, ast_payload: dict[str, Any]
) -> list[str]:
    """Identify I/O, randomness, time, or external-state indicators in a function."""
    indicators: list[str] = []
    for call in fn_evidence.function_calls:
        callee_name = str(call.get("calleeName") or "").lower()
        callee = str(call.get("callee") or "").lower()
        if callee_name in _IO_OR_STATE_INDICATORS or any(
            ind in callee for ind in _IO_OR_STATE_INDICATORS
        ):
            indicators.append(str(call.get("callee") or callee_name))

    for imp in ast_payload.get("imports") or []:
        mod = str(imp.get("module") or "").lower()
        names = [str(n.get("name") or "").lower() for n in (imp.get("names") or [])]
        if mod in _IO_OR_STATE_INDICATORS or any(n in _IO_OR_STATE_INDICATORS for n in names):
            indicators.append(mod or ",".join(names))

    return list(dict.fromkeys(indicators))


def allowed_formal_names(fn_evidence: FunctionEvidence, ast_payload: dict[str, Any]) -> set[str]:
    """Build the set of identifiers legitimately in scope for a formal property."""
    allowed = set(_ALLOWED_FORMAL_NAMES)
    allowed.add(fn_evidence.name)
    allowed.update(fn_evidence.parameter_names)
    for fn in ast_payload.get("functions") or []:
        if fn.get("name"):
            allowed.add(str(fn["name"]))
    for imp in ast_payload.get("imports") or []:
        for alias in imp.get("names") or []:
            if alias.get("alias"):
                allowed.add(str(alias["alias"]))
            elif alias.get("name"):
                allowed.add(str(alias["name"]).split(".")[0])
    return allowed
