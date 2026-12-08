"""
General-purpose mutation execution against the isolated WorkerClient.

Preserves original source code unchanged, generates syntactically valid
mutated copies in memory, and executes them in disposable containers.
"""

from __future__ import annotations

import ast
import copy
import hashlib
from dataclasses import dataclass
from typing import Any

from codesentinel.database.base import new_uuid
from codesentinel.execution.resource_limits import (
    MutationOutcomeStatus,
    WorkerResourceLimits,
)
from codesentinel.execution.worker_client import WorkerClient, WorkerExecutionError
from codesentinel.execution.worker_protocol import WorkerExecutionRequest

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


@dataclass(frozen=True)
class MutationExecutionOutcome:
    """Outcome of executing a single mutated program variant."""

    operator: str
    description: str
    line_number: int
    status: MutationOutcomeStatus
    source_hash: str = ""
    detail: str | None = None


def generate_mutated_sources(
    source_code: str,
    function_name: str,
    *,
    max_mutations: int = 5,
) -> list[tuple[str, str, int, str]]:
    """Generate (operator, description, line_number, mutated_full_source) tuples."""
    try:
        module_tree = ast.parse(source_code, mode="exec")
    except SyntaxError:
        return []

    target_idx = next(
        (
            i
            for i, node in enumerate(module_tree.body)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == function_name
        ),
        None,
    )
    if target_idx is None:
        return []

    func_node = module_tree.body[target_idx]
    all_nodes = list(ast.walk(func_node))
    results: list[tuple[str, str, int, str]] = []

    for idx, node in enumerate(all_nodes):
        if len(results) >= max_mutations:
            break

        op_name: str | None = None
        desc: str | None = None
        mutator: Any = None

        if isinstance(node, ast.Compare) and node.ops and type(node.ops[0]) in _COMPARE_SWAPS:
            orig = type(node.ops[0])
            swap = _COMPARE_SWAPS[orig]
            op_name = "comparison_operator_change"
            desc = f"Swap {orig.__name__} -> {type(swap).__name__}"
            mutator = lambda n, op=swap: n.ops.__setitem__(0, op)  # noqa: E731
        elif isinstance(node, ast.BinOp) and type(node.op) in _BINOP_SWAPS:
            orig = type(node.op)
            swap = _BINOP_SWAPS[orig]
            op_name = "arithmetic_operator_change"
            desc = f"Swap {orig.__name__} -> {type(swap).__name__}"
            mutator = lambda n, op=swap: setattr(n, "op", op)  # noqa: E731
        elif isinstance(node, ast.BoolOp):
            new_op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            op_name = "boolean_operator_change"
            desc = f"Swap {type(node.op).__name__} -> {type(new_op).__name__}"
            mutator = lambda n, op=new_op: setattr(n, "op", op)  # noqa: E731

        if mutator is None or op_name is None or desc is None:
            continue

        cloned_mod = copy.deepcopy(module_tree)
        cloned_fn = cloned_mod.body[target_idx]
        cloned_nodes = list(ast.walk(cloned_fn))
        if idx >= len(cloned_nodes):
            continue
        mutator(cloned_nodes[idx])

        try:
            mutated_source = ast.unparse(cloned_mod)
            ast.parse(mutated_source, mode="exec")
        except SyntaxError:
            continue

        line_no = getattr(node, "lineno", 1)
        results.append((op_name, desc, line_no, mutated_source))

    return results


async def execute_mutations(
    *,
    worker_client: WorkerClient,
    verification_run_id: str,
    source_code: str,
    function_name: str,
    harness_code: str,
    limits: WorkerResourceLimits,
    source_hash: str = "",
    max_mutations: int = 5,
) -> list[MutationExecutionOutcome]:
    """Execute generated mutations inside disposable isolated workers."""
    mutants = generate_mutated_sources(source_code, function_name, max_mutations=max_mutations)
    if not mutants:
        return []

    outcomes: list[MutationExecutionOutcome] = []
    for op_name, desc, line_no, mutated_src in mutants:
        mutant_hash = hashlib.sha256(mutated_src.encode("utf-8")).hexdigest()
        try:
            canonical_orig = ast.unparse(ast.parse(source_code, mode="exec"))
        except SyntaxError:
            canonical_orig = source_code

        if mutated_src == canonical_orig:
            outcomes.append(
                MutationExecutionOutcome(
                    operator=op_name,
                    description=desc,
                    line_number=line_no,
                    status=MutationOutcomeStatus.EQUIVALENT_SUSPECTED,
                    source_hash=mutant_hash,
                    detail="Mutant is syntactically identical to original source.",
                )
            )
            continue

        req = WorkerExecutionRequest(
            execution_id=new_uuid(),
            verification_run_id=verification_run_id,
            source_code=mutated_src,
            harness_code=harness_code,
        )
        try:
            resp = await worker_client.execute(req, limits=limits)
        except WorkerExecutionError as exc:
            outcomes.append(
                MutationExecutionOutcome(
                    operator=op_name,
                    description=desc,
                    line_number=line_no,
                    status=MutationOutcomeStatus.INCONCLUSIVE,
                    source_hash=mutant_hash,
                    detail=str(exc),
                )
            )
            continue

        if resp.timed_out or resp.resource_limit_exceeded or resp.worker_status != "completed":
            status = MutationOutcomeStatus.INCONCLUSIVE
        elif resp.test_status == "failed":
            status = MutationOutcomeStatus.KILLED
        elif resp.test_status == "passed" and resp.tests_executed >= 1:
            status = MutationOutcomeStatus.SURVIVED
        else:
            status = MutationOutcomeStatus.INCONCLUSIVE

        outcomes.append(
            MutationExecutionOutcome(
                operator=op_name,
                description=desc,
                line_number=line_no,
                status=status,
                source_hash=mutant_hash,
                detail=resp.failure_category,
            )
        )

    return outcomes
