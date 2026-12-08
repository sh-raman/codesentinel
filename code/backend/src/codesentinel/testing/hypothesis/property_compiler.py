"""
Safe property compiler translating validated formal representations into trusted
Python assertion expressions without `eval()` or `exec()` on the API host.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

PROPERTY_COMPILER_VERSION = "1.1.0"

_MAX_AST_NODES = 100
_MAX_AST_DEPTH = 12
_FORBIDDEN_ATTR_PREFIXES = ("_", "gi_", "cr_", "ag_", "f_", "func_", "im_")
_FORBIDDEN_ATTR_NAMES = frozenset({"mro", "subclasses"})

_SAFE_BUILTINS = frozenset(
    {
        "abs",
        "all",
        "any",
        "bool",
        "dict",
        "float",
        "int",
        "isinstance",
        "len",
        "list",
        "max",
        "min",
        "round",
        "set",
        "sorted",
        "str",
        "sum",
        "tuple",
    }
)

_RESULT_ALIASES = frozenset({"result", "res", "ret", "output", "out"})

_SAFE_EXCEPTIONS = frozenset(
    {
        "ArithmeticError",
        "AssertionError",
        "IndexError",
        "KeyError",
        "LookupError",
        "OverflowError",
        "RuntimeError",
        "TypeError",
        "ValueError",
        "ZeroDivisionError",
    }
)

_ALLOWED_AST_NODES = (
    ast.Expression,
    ast.Compare,
    ast.BoolOp,
    ast.BinOp,
    ast.UnaryOp,
    ast.IfExp,
    ast.Call,
    ast.Attribute,
    ast.Subscript,
    ast.Slice,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.Constant,
    ast.List,
    ast.Tuple,
    ast.Set,
    ast.Dict,
    ast.ListComp,
    ast.GeneratorExp,
    ast.comprehension,
    ast.And,
    ast.Or,
    ast.Not,
    ast.UAdd,
    ast.USub,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.Is,
    ast.IsNot,
    ast.In,
    ast.NotIn,
)


@dataclass(frozen=True)
class CompiledProperty:
    """Result of compiling a property's formalRepresentation."""

    compilable: bool
    assertion_expr: str | None = None
    compiler_version: str = PROPERTY_COMPILER_VERSION
    reason: str | None = None
    expected_exception: str | None = None
    exception_condition_expr: str | None = None


class _ResultNormalizer(ast.NodeTransformer):
    """Rewrites return-value aliases (result/res/ret/output/out) to `_result`."""

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id in _RESULT_ALIASES:
            return ast.copy_location(ast.Name(id="_result", ctx=node.ctx), node)
        return node


def _max_ast_depth(node: ast.AST, depth: int = 0) -> int:
    children = list(ast.iter_child_nodes(node))
    if not children:
        return depth
    return max(_max_ast_depth(child, depth + 1) for child in children)


def _find_unknown_scoped_name(node: ast.AST, allowed_names: frozenset[str]) -> str | None:
    """Return the first unbound identifier in `node`, respecting comprehension scopes."""
    if isinstance(node, (ast.ListComp, ast.GeneratorExp)):
        local_allowed = set(allowed_names)
        for gen in node.generators:
            unknown = _find_unknown_scoped_name(gen.iter, frozenset(local_allowed))
            if unknown is not None:
                return unknown
            local_allowed |= {
                n.id
                for n in ast.walk(gen.target)
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
            }
            for if_clause in gen.ifs:
                unknown = _find_unknown_scoped_name(if_clause, frozenset(local_allowed))
                if unknown is not None:
                    return unknown
        return _find_unknown_scoped_name(node.elt, frozenset(local_allowed))

    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
        if node.id not in allowed_names:
            return node.id
        return None

    for child in ast.iter_child_nodes(node):
        unknown = _find_unknown_scoped_name(child, allowed_names)
        if unknown is not None:
            return unknown
    return None


def _validate_and_compile_expr(
    expr_text: str,
    *,
    allowed_names: set[str],
    function_name: str,
) -> CompiledProperty:
    if len(expr_text) > 1000:
        return CompiledProperty(
            compilable=False,
            reason="Expression exceeds 1000-character compiler limit.",
        )

    try:
        tree = ast.parse(expr_text, filename="<formal_property>", mode="eval")
    except SyntaxError as exc:
        return CompiledProperty(
            compilable=False,
            reason=f"Expression has invalid syntax: {exc.msg}",
        )

    nodes = list(ast.walk(tree))
    if len(nodes) > _MAX_AST_NODES:
        return CompiledProperty(
            compilable=False,
            reason=f"Expression exceeds {_MAX_AST_NODES} AST nodes.",
        )
    if _max_ast_depth(tree) > _MAX_AST_DEPTH:
        return CompiledProperty(
            compilable=False,
            reason=f"Expression exceeds maximum AST depth of {_MAX_AST_DEPTH}.",
        )

    for node in nodes:
        if not isinstance(node, _ALLOWED_AST_NODES):
            return CompiledProperty(
                compilable=False,
                reason=f"Disallowed AST construct '{type(node).__name__}' in expression.",
            )
        if isinstance(node, (ast.ListComp, ast.GeneratorExp)) and (
            len(node.generators) > 1 or (node.generators and len(node.generators[0].ifs) > 2)
        ):
            return CompiledProperty(
                compilable=False,
                reason="Nested or overly complex comprehensions are not permitted.",
            )
        if isinstance(node, ast.Attribute) and (
            node.attr.startswith(_FORBIDDEN_ATTR_PREFIXES) or node.attr in _FORBIDDEN_ATTR_NAMES
        ):
            return CompiledProperty(
                compilable=False,
                reason=f"Disallowed internal attribute '{node.attr}'.",
            )
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in (
                _SAFE_BUILTINS | {function_name}
            ):
                return CompiledProperty(
                    compilable=False,
                    reason="Only safe built-in calls or target calls are permitted.",
                )

    unknown_name = _find_unknown_scoped_name(tree.body, frozenset(allowed_names))
    if unknown_name is not None:
        return CompiledProperty(
            compilable=False,
            reason=f"Unknown identifier '{unknown_name}' in expression.",
        )

    normalized = _ResultNormalizer().visit(tree)
    ast.fix_missing_locations(normalized)
    return CompiledProperty(
        compilable=True,
        assertion_expr=ast.unparse(normalized.body),
    )


def compile_formal_property(
    formal_representation: str | None,
    *,
    parameter_names: list[str],
    function_name: str,
) -> CompiledProperty:
    """Validate and compile a formal property expression against a strict AST whitelist."""
    if not formal_representation or not formal_representation.strip():
        return CompiledProperty(
            compilable=False,
            reason=(
                "No formalRepresentation provided; natural-language-only properties "
                "cannot be safely compiled."
            ),
        )

    allowed_names = (
        set(parameter_names)
        | _RESULT_ALIASES
        | _SAFE_BUILTINS
        | {function_name, "True", "False", "None"}
    )
    stripped = formal_representation.strip()
    if stripped.startswith("raises("):
        return _compile_raises_expr(
            stripped,
            parameter_names=parameter_names,
            function_name=function_name,
        )

    return _validate_and_compile_expr(
        stripped,
        allowed_names=allowed_names,
        function_name=function_name,
    )


def _compile_raises_expr(
    expr_text: str,
    *,
    parameter_names: list[str],
    function_name: str,
) -> CompiledProperty:
    """Compile a structured `raises(ExcType)` or `raises(ExcType, condition)` contract."""
    if len(expr_text) > 1000:
        return CompiledProperty(
            compilable=False,
            reason="Expression exceeds 1000-character compiler limit.",
        )
    try:
        tree = ast.parse(expr_text, filename="<formal_property>", mode="eval")
    except SyntaxError as exc:
        return CompiledProperty(
            compilable=False,
            reason=f"Expression has invalid syntax: {exc.msg}",
        )

    call = tree.body
    if (
        not isinstance(call, ast.Call)
        or not isinstance(call.func, ast.Name)
        or call.func.id != "raises"
        or call.keywords
        or not (1 <= len(call.args) <= 2)
    ):
        return CompiledProperty(
            compilable=False,
            reason=(
                "Expected-exception contract must be `raises(ExceptionType)` or "
                "`raises(ExceptionType, condition)`."
            ),
        )

    exc_node = call.args[0]
    if not isinstance(exc_node, ast.Name) or exc_node.id not in _SAFE_EXCEPTIONS:
        exc_label = exc_node.id if isinstance(exc_node, ast.Name) else type(exc_node).__name__
        return CompiledProperty(
            compilable=False,
            reason=f"Unsupported expected exception type '{exc_label}'.",
        )

    cond_expr: str | None = None
    if len(call.args) == 2:
        cond_text = ast.unparse(call.args[1])
        cond_allowed = set(parameter_names) | _SAFE_BUILTINS | {"True", "False", "None"}
        compiled_cond = _validate_and_compile_expr(
            cond_text,
            allowed_names=cond_allowed,
            function_name=function_name,
        )
        if not compiled_cond.compilable or compiled_cond.assertion_expr is None:
            return CompiledProperty(
                compilable=False,
                reason=f"Invalid exception precondition: {compiled_cond.reason}",
            )
        cond_expr = compiled_cond.assertion_expr

    return CompiledProperty(
        compilable=True,
        assertion_expr=None,
        expected_exception=exc_node.id,
        exception_condition_expr=cond_expr,
    )


def compile_preconditions(
    preconditions: list[str],
    *,
    parameter_names: list[str],
    function_name: str,
) -> tuple[list[str], list[str]]:
    """Compile formal precondition expressions into `assume(...)` guards.

    Natural-language preconditions that cannot be parsed as safe Python
    expressions are returned in `non_compilable` so callers can record them
    as limitations rather than silently dropping them.
    """
    allowed_names = set(parameter_names) | _SAFE_BUILTINS | {"True", "False", "None"}
    compiled_exprs: list[str] = []
    non_compilable: list[str] = []

    for pre in preconditions:
        text = pre.strip()
        if not text:
            continue
        res = _validate_and_compile_expr(
            text,
            allowed_names=allowed_names,
            function_name=function_name,
        )
        if res.compilable and res.assertion_expr:
            compiled_exprs.append(res.assertion_expr)
        else:
            non_compilable.append(text)

    return compiled_exprs, non_compilable
