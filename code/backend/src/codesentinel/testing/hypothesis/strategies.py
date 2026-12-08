"""
General-purpose Hypothesis strategy builder from Phase 3 AST parameter metadata.

Parses type annotations statically via `ast.parse(..., mode='eval')` — never
evaluates annotations. Explicitly reports unsupported or ambiguous types.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class StrategySpec:
    """Mapped Hypothesis strategy for a single function parameter."""

    parameter_name: str
    annotation: str | None
    strategy_expr: str | None
    method: str  # annotation_mapped | unannotated_primitive_fallback | unsupported
    supported: bool
    assumptions: list[str] = field(default_factory=list)
    limitation: str | None = None


def _map_annotation_ast(node: ast.AST, *, depth: int = 0) -> tuple[str | None, list[str]]:
    """Map an annotation AST node to a bounded Hypothesis strategy expression."""
    if depth > 4:
        return None, ["Nested type annotation exceeds maximum depth of 4."]

    if isinstance(node, ast.Name):
        mapping: dict[str, tuple[str | None, list[str]]] = {
            "int": (
                "st.integers(min_value=-1000, max_value=1000)",
                ["Integer strategy bounded to [-1000, 1000]."],
            ),
            "float": (
                "st.floats(min_value=-1000.0, max_value=1000.0, "
                "allow_nan=False, allow_infinity=False)",
                ["Float strategy bounded to [-1000.0, 1000.0] excluding NaN/Inf."],
            ),
            "bool": ("st.booleans()", []),
            "str": ("st.text(max_size=30)", ["String strategy bounded to max_size=30."]),
            "bytes": ("st.binary(max_size=30)", ["Bytes strategy bounded to max_size=30."]),
            "list": (
                "st.lists(st.integers(min_value=-100, max_value=100), max_size=15)",
                ["Unparameterized list mapped to list[int] with max_size=15."],
            ),
            "set": (
                "st.sets(st.integers(min_value=-100, max_value=100), max_size=15)",
                ["Unparameterized set mapped to set[int] with max_size=15."],
            ),
            "dict": (
                "st.dictionaries(st.text(max_size=10), "
                "st.integers(min_value=-100, max_value=100), max_size=10)",
                ["Unparameterized dict mapped to dict[str, int] with max_size=10."],
            ),
            "tuple": (
                "st.lists(st.integers(min_value=-100, max_value=100), max_size=10).map(tuple)",
                ["Unparameterized tuple mapped to tuple[int, ...] with max_size=10."],
            ),
            "Any": (None, ["Parameter annotated as 'Any' has no concrete strategy."]),
        }
        if node.id in mapping:
            return mapping[node.id]
        return None, [f"Unsupported custom or unknown type annotation '{node.id}'."]

    if isinstance(node, ast.Constant) and node.value is None:
        return "st.none()", []

    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        left_expr, left_notes = _map_annotation_ast(node.left, depth=depth + 1)
        right_expr, right_notes = _map_annotation_ast(node.right, depth=depth + 1)
        if left_expr and right_expr:
            return f"st.one_of({left_expr}, {right_expr})", left_notes + right_notes
        return None, left_notes + right_notes

    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
        container = node.value.id
        sl = node.slice
        if container in {"list", "List", "Sequence"}:
            inner, notes = _map_annotation_ast(sl, depth=depth + 1)
            if inner:
                return f"st.lists({inner}, max_size=15)", notes
            return None, notes
        if container in {"set", "Set"}:
            inner, notes = _map_annotation_ast(sl, depth=depth + 1)
            if inner:
                return f"st.sets({inner}, max_size=15)", notes
            return None, notes
        if container in {"dict", "Dict"} and isinstance(sl, ast.Tuple) and len(sl.elts) == 2:
            k_expr, k_notes = _map_annotation_ast(sl.elts[0], depth=depth + 1)
            v_expr, v_notes = _map_annotation_ast(sl.elts[1], depth=depth + 1)
            if k_expr and v_expr:
                return f"st.dictionaries({k_expr}, {v_expr}, max_size=10)", k_notes + v_notes
            return None, k_notes + v_notes
        if container in {"tuple", "Tuple"}:
            if isinstance(sl, ast.Tuple):
                if (
                    len(sl.elts) == 2
                    and isinstance(sl.elts[1], ast.Constant)
                    and sl.elts[1].value is Ellipsis
                ):
                    elem, notes = _map_annotation_ast(sl.elts[0], depth=depth + 1)
                    if elem:
                        return f"st.lists({elem}, max_size=15).map(tuple)", notes
                    return None, notes
                elems: list[str] = []
                notes_all: list[str] = []
                for elt in sl.elts:
                    e_expr, e_notes = _map_annotation_ast(elt, depth=depth + 1)
                    notes_all.extend(e_notes)
                    if not e_expr:
                        return None, notes_all
                    elems.append(e_expr)
                return f"st.tuples({', '.join(elems)})", notes_all
        if container == "Optional":
            inner, notes = _map_annotation_ast(sl, depth=depth + 1)
            if inner:
                return f"st.one_of(st.none(), {inner})", notes
            return None, notes
        if container == "Union" and isinstance(sl, ast.Tuple):
            opts: list[str] = []
            notes_all = []
            for elt in sl.elts:
                o_expr, o_notes = _map_annotation_ast(elt, depth=depth + 1)
                notes_all.extend(o_notes)
                if not o_expr:
                    return None, notes_all
                opts.append(o_expr)
            return f"st.one_of({', '.join(opts)})", notes_all

    return None, [f"Unsupported annotation form: {ast.unparse(node)}."]


def build_strategies_for_function(
    parameters: list[dict[str, Any]],
) -> tuple[list[StrategySpec], bool, list[str]]:
    """Build Hypothesis strategies for a function's parameters.

    Returns (specs, all_supported, limitations).
    """
    specs: list[StrategySpec] = []
    limitations: list[str] = []

    for param in parameters:
        name = str(param.get("name") or "")
        kind = str(param.get("kind") or "positional_or_keyword")
        annotation = param.get("annotation")

        if kind in {"var_positional", "var_keyword"}:
            msg = (
                f"Variadic parameter '{name}' ({kind}) is not supported for automatic "
                "strategy generation."
            )
            limitations.append(msg)
            specs.append(
                StrategySpec(
                    parameter_name=name,
                    annotation=annotation,
                    strategy_expr=None,
                    method="unsupported",
                    supported=False,
                    limitation=msg,
                )
            )
            continue

        if annotation:
            try:
                ann_ast = ast.parse(str(annotation), mode="eval").body
            except SyntaxError:
                msg = f"Parameter '{name}' has unparseable type annotation '{annotation}'."
                limitations.append(msg)
                specs.append(
                    StrategySpec(
                        parameter_name=name,
                        annotation=annotation,
                        strategy_expr=None,
                        method="unsupported",
                        supported=False,
                        limitation=msg,
                    )
                )
                continue

            expr, notes = _map_annotation_ast(ann_ast)
            if expr is None:
                msg = notes[0] if notes else f"Unsupported annotation '{annotation}'."
                limitations.append(msg)
                specs.append(
                    StrategySpec(
                        parameter_name=name,
                        annotation=annotation,
                        strategy_expr=None,
                        method="unsupported",
                        supported=False,
                        limitation=msg,
                    )
                )
            else:
                specs.append(
                    StrategySpec(
                        parameter_name=name,
                        annotation=annotation,
                        strategy_expr=expr,
                        method="annotation_mapped",
                        supported=True,
                        assumptions=notes,
                    )
                )
        else:
            # Controlled unannotated fallback: bounded integers (explicitly recorded)
            specs.append(
                StrategySpec(
                    parameter_name=name,
                    annotation=None,
                    strategy_expr="st.integers(min_value=-100, max_value=100)",
                    method="unannotated_primitive_fallback",
                    supported=True,
                    assumptions=[
                        f"Parameter '{name}' has no type annotation; inferred bounded "
                        "integers [-100, 100]."
                    ],
                )
            )

    all_supported = all(s.supported for s in specs)
    return specs, all_supported, limitations
