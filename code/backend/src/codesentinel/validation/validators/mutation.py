"""General-purpose mutation-validation planning & syntactic verification."""

from __future__ import annotations

import ast
import copy

from codesentinel.validation.analyzers.evidence_analyzer import resolve_function_evidence
from codesentinel.validation.models import (
    MutationCandidate,
    ValidationContext,
    ValidatorOutcomeStatus,
    ValidatorResult,
)

_COMPARE_SWAPS: dict[type[ast.cmpop], ast.cmpop] = {
    ast.Lt: ast.LtE(),
    ast.LtE: ast.Lt(),
    ast.Gt: ast.GtE(),
    ast.GtE: ast.Gt(),
    ast.Eq: ast.NotEq(),
    ast.NotEq: ast.Eq(),
}

_BINOP_SWAPS: dict[type[ast.operator], ast.operator] = {
    ast.Add: ast.Sub(),
    ast.Sub: ast.Add(),
    ast.Mult: ast.FloorDiv(),
}


def _build_mutated_source(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
    target_path: list[int],
    mutator,
    operator_name: str,
    description: str,
    line_offset: int,
) -> MutationCandidate | None:
    """Apply a single AST mutation to a deep copy and verify syntax via `ast.parse`."""
    cloned = copy.deepcopy(func_node)
    nodes = list(ast.walk(cloned))
    idx = target_path[0]
    if idx >= len(nodes):
        return None
    mutator(nodes[idx])
    try:
        mutated_src = ast.unparse(cloned)
        ast.parse(mutated_src, mode="exec")
        syntax_ok = True
    except SyntaxError:
        syntax_ok = False

    return MutationCandidate(
        operator=operator_name,
        description=description,
        line_number=line_offset + getattr(nodes[idx], "lineno", 1) - 1,
        mutated_syntax_valid=syntax_ok,
        status="pending_isolated_execution" if syntax_ok else "invalid_syntax",
    )


class MutationValidator:
    """Identifies applicable AST mutations without executing submitted code."""

    name = "mutation"
    version = "1.0.0"
    max_candidates = 6

    def is_applicable(self, context: ValidationContext) -> bool:
        return (
            resolve_function_evidence(
                context.ast_payload, context.source_code, context.function_name
            )
            is not None
        )

    def validate(self, context: ValidationContext) -> ValidatorResult:
        fn_ev = resolve_function_evidence(
            context.ast_payload, context.source_code, context.function_name
        )
        if fn_ev is None or not fn_ev.source_slice.strip():
            return ValidatorResult(
                validator_name=self.name,
                validator_version=self.version,
                applicable=False,
                status=ValidatorOutcomeStatus.NOT_APPLICABLE,
                limitations=["Target function source slice is unavailable for mutation analysis."],
            )

        try:
            slice_tree = ast.parse(fn_ev.source_slice, mode="exec")
        except SyntaxError:
            return ValidatorResult(
                validator_name=self.name,
                validator_version=self.version,
                applicable=False,
                status=ValidatorOutcomeStatus.NOT_APPLICABLE,
                limitations=["Target function slice could not be parsed independently."],
            )

        func_node = next(
            (n for n in slice_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))),
            None,
        )
        if func_node is None:
            return ValidatorResult(
                validator_name=self.name,
                validator_version=self.version,
                applicable=False,
                status=ValidatorOutcomeStatus.NOT_APPLICABLE,
                limitations=["No function definition found in target slice."],
            )

        candidates: list[MutationCandidate] = []
        all_nodes = list(ast.walk(func_node))

        for idx, node in enumerate(all_nodes):
            if len(candidates) >= self.max_candidates:
                break
            if isinstance(node, ast.Compare) and node.ops:
                op_type = type(node.ops[0])
                if op_type in _COMPARE_SWAPS:
                    swap_op = _COMPARE_SWAPS[op_type]
                    cand = _build_mutated_source(
                        func_node,
                        [idx],
                        lambda n, op=swap_op: n.ops.__setitem__(0, op),
                        "comparison_operator_change",
                        f"Swap comparison operator {op_type.__name__} -> {type(swap_op).__name__}",
                        fn_ev.start_line,
                    )
                    if cand is not None:
                        candidates.append(cand)
            elif isinstance(node, ast.BinOp) and type(node.op) in _BINOP_SWAPS:
                op_type = type(node.op)
                swap_op = _BINOP_SWAPS[op_type]
                cand = _build_mutated_source(
                    func_node,
                    [idx],
                    lambda n, op=swap_op: setattr(n, "op", op),
                    "arithmetic_operator_change",
                    f"Swap arithmetic operator {op_type.__name__} -> {type(swap_op).__name__}",
                    fn_ev.start_line,
                )
                if cand is not None:
                    candidates.append(cand)
            elif isinstance(node, ast.BoolOp):
                new_op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
                cand = _build_mutated_source(
                    func_node,
                    [idx],
                    lambda n, op=new_op: setattr(n, "op", op),
                    "boolean_operator_change",
                    f"Swap boolean operator {type(node.op).__name__} -> {type(new_op).__name__}",
                    fn_ev.start_line,
                )
                if cand is not None:
                    candidates.append(cand)

        if not candidates:
            return ValidatorResult(
                validator_name=self.name,
                validator_version=self.version,
                applicable=False,
                status=ValidatorOutcomeStatus.NOT_APPLICABLE,
                limitations=[
                    "No applicable comparison, arithmetic, or boolean mutation operators found."
                ],
                metadata={"candidateCount": 0, "candidates": []},
            )

        return ValidatorResult(
            validator_name=self.name,
            validator_version=self.version,
            applicable=True,
            status=ValidatorOutcomeStatus.PENDING,
            supporting_evidence=[
                f"Prepared {len(candidates)} syntactically valid mutation candidate(s); "
                "original source remains unchanged."
            ],
            limitations=[
                "Runtime mutation execution (killed vs surviving) is pending isolated "
                "execution worker (Phase 6)."
            ],
            metadata={
                "candidateCount": len(candidates),
                "candidates": [
                    {
                        "operator": c.operator,
                        "description": c.description,
                        "lineNumber": c.line_number,
                        "mutatedSyntaxValid": c.mutated_syntax_valid,
                        "status": c.status,
                    }
                    for c in candidates
                ],
            },
        )
