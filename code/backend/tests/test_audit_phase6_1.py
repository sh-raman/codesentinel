"""Phase 6.1 reliability, security, and live Docker generalization audit tests."""

from __future__ import annotations

import json

import pytest
from httpx import AsyncClient
from mock_llm_provider import MockLLMProvider
from test_execution_api import MockWorkerClient, _prepare_validated_run

from codesentinel.database.repositories import SemanticPropertyRepository
from codesentinel.execution.resource_limits import WorkerResourceLimits
from codesentinel.execution.worker_client import DockerWorkerClient, WorkerExecutionError
from codesentinel.execution.worker_protocol import (
    WorkerExecutionRequest,
    WorkerExecutionResponse,
)
from codesentinel.routes.executions import get_worker_client
from codesentinel.routes.properties import get_llm_provider
from codesentinel.testing.hypothesis.property_compiler import (
    compile_formal_property,
    compile_preconditions,
)
from codesentinel.testing.hypothesis.strategies import build_strategies_for_function
from codesentinel.testing.hypothesis.test_builder import build_hypothesis_harness


def test_compiler_blocks_internal_attrs_complexity_and_compiles_preconditions() -> None:
    for bad in (
        "res.gi_frame",
        "res.mro",
        "[x for x in [1] for y in [2]]",
        " + ".join(["a"] * 15),
    ):
        res = compile_formal_property(bad, parameter_names=["a"], function_name="fn")
        assert res.compilable is False

    compiled_pre, non_comp = compile_preconditions(
        ["a >= 0", "Input list must be sorted by business rules"],
        parameter_names=["a"],
        function_name="fn",
    )
    assert compiled_pre == ["a >= 0"]
    assert non_comp == ["Input list must be sorted by business rules"]


@pytest.mark.asyncio
async def test_status_transition_rejects_zero_examples_skipped_and_unvalidated(
    client: AsyncClient, isolated_db
) -> None:
    code = "def inc(x: int) -> int:\n    return x + 1\n"

    # 1. Zero executed examples must become inconclusive and NOT promote
    run_id, prop_id = await _prepare_validated_run(client, code, "inc", "res == x + 1")
    app = client._transport.app  # type: ignore[attr-defined]
    app.dependency_overrides[get_worker_client] = lambda: MockWorkerClient(
        [
            WorkerExecutionResponse(
                execution_id="ignored",
                worker_status="completed",
                test_status="passed",
                tests_executed=0,
                tests_passed=0,
                tests_failed=0,
                tests_skipped=0,
                duration_ms=1,
            )
        ]
    )
    try:
        r_zero = await client.post(
            "/api/v1/executions/run",
            json={"verificationRunId": run_id},
        )
    finally:
        app.dependency_overrides.clear()

    assert r_zero.status_code == 200
    assert r_zero.json()["executions"][0]["detailedStatus"] == "inconclusive"
    async with isolated_db() as session:
        prop = await SemanticPropertyRepository(session).get_by_id(prop_id)
        assert prop is not None and prop.current_status == "structurally_valid"

    # 2. Unvalidated 'candidate' property must be skipped (409 when no validated props exist)
    a_resp = await client.post(
        "/api/v1/analyze",
        json={"sourceCode": code, "language": "python", "projectName": "unval"},
    )
    unval_run_id = a_resp.json()["runId"]
    prop_json = json.dumps(
        {
            "properties": [
                {
                    "functionName": "inc",
                    "category": "postcondition",
                    "description": "Candidate not yet validated.",
                    "preconditions": [],
                    "expectedBehavior": "Returns x + 1",
                    "formalRepresentation": "res == x + 1",
                    "explanation": "Derived.",
                    "assumptions": [],
                    "sourceEvidence": [],
                    "confidence": 0.9,
                    "status": "candidate",
                }
            ],
            "limitations": [],
            "uncertaintyNotes": [],
        }
    )
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(responses=[prop_json])
    try:
        await client.post(
            "/api/v1/properties/generate",
            json={"verificationRunId": unval_run_id},
        )
    finally:
        app.dependency_overrides.clear()

    r_unval = await client.post(
        "/api/v1/executions/run",
        json={"verificationRunId": unval_run_id},
    )
    assert r_unval.status_code == 409


@pytest.mark.asyncio
async def test_docker_worker_client_rejects_mismatched_execution_id(monkeypatch) -> None:
    class FakeProc:
        returncode = 0

        async def communicate(self, input: bytes):
            payload = WorkerExecutionResponse(
                execution_id="wrong_id",
                worker_status="completed",
                test_status="passed",
                tests_executed=1,
                tests_passed=1,
                tests_failed=0,
                tests_skipped=0,
                duration_ms=1,
            ).model_dump_json(by_alias=True)
            return payload.encode("utf-8"), b""

    async def fake_exec(*args, **kwargs):
        return FakeProc()

    monkeypatch.setattr(
        "codesentinel.execution.worker_client.asyncio.create_subprocess_exec", fake_exec
    )
    client = DockerWorkerClient()
    with pytest.raises(WorkerExecutionError, match="mismatched executionId"):
        await client.execute(
            WorkerExecutionRequest(
                execution_id="expected_id",
                verification_run_id="r1",
                source_code="x = 1",
                harness_code="def run_harness(): return {}",
            )
        )


@pytest.mark.parametrize(
    (
        "case_name",
        "code",
        "fn_name",
        "params",
        "is_async",
        "formal_expr",
        "preconds",
        "expected_status",
    ),
    [
        (
            "recursive_fn",
            "def rec_sum(n: int) -> int:\n    return 0 if n <= 0 else n + rec_sum(n - 1)\n",
            "rec_sum",
            [{"name": "n", "kind": "positional_or_keyword", "annotation": "int"}],
            False,
            "res >= 0",
            ["n >= 0"],
            "passed",
        ),
        (
            "multi_param_precond",
            "def clamp(x: int, low: int, high: int) -> int:\n    return max(low, min(x, high))\n",
            "clamp",
            [
                {"name": "x", "kind": "positional_or_keyword", "annotation": "int"},
                {"name": "low", "kind": "positional_or_keyword", "annotation": "int"},
                {"name": "high", "kind": "positional_or_keyword", "annotation": "int"},
            ],
            False,
            "low <= res <= high",
            ["low <= high"],
            "passed",
        ),
        (
            "dict_processing",
            "def merge_dicts(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:\n"
            "    return {**a, **b}\n",
            "merge_dicts",
            [
                {"name": "a", "kind": "positional_or_keyword", "annotation": "dict[str, int]"},
                {"name": "b", "kind": "positional_or_keyword", "annotation": "dict[str, int]"},
            ],
            False,
            "len(res) >= len(b)",
            [],
            "passed",
        ),
        (
            "string_processing",
            "def repeat_s(s: str) -> str:\n    return s + s\n",
            "repeat_s",
            [{"name": "s", "kind": "positional_or_keyword", "annotation": "str"}],
            False,
            "len(res) == 2 * len(s)",
            [],
            "passed",
        ),
        (
            "async_fn",
            "async def async_double(x: int) -> int:\n    return x * 2\n",
            "async_double",
            [{"name": "x", "kind": "positional_or_keyword", "annotation": "int"}],
            True,
            "res == 2 * x",
            [],
            "passed",
        ),
        (
            "helper_and_nested",
            "def _helper(v: int) -> int:\n    return v * v\n"
            "def compute(x: int) -> int:\n"
            "    def inner(y: int) -> int:\n"
            "        return _helper(y)\n"
            "    return inner(x)\n",
            "compute",
            [{"name": "x", "kind": "positional_or_keyword", "annotation": "int"}],
            False,
            "res >= 0",
            [],
            "passed",
        ),
        (
            "unannotated_multi_return",
            "def sign_val(x):\n"
            "    if x > 0:\n        return 1\n"
            "    if x < 0:\n        return -1\n"
            "    return 0\n",
            "sign_val",
            [{"name": "x", "kind": "positional_or_keyword", "annotation": None}],
            False,
            "res in (-1, 0, 1)",
            [],
            "passed",
        ),
        (
            "buggy_counterexample",
            "def buggy_abs(x: int) -> int:\n    return x\n",
            "buggy_abs",
            [{"name": "x", "kind": "positional_or_keyword", "annotation": "int"}],
            False,
            "res >= 0",
            [],
            "failed",
        ),
    ],
)
@pytest.mark.asyncio
async def test_live_docker_generalization_across_program_shapes(
    case_name: str,
    code: str,
    fn_name: str,
    params: list[dict],
    is_async: bool,
    formal_expr: str,
    preconds: list[str],
    expected_status: str,
) -> None:
    """Execute diverse unfamiliar Python program structures inside isolated Docker workers."""
    specs, ok, _ = build_strategies_for_function(params)
    assert ok
    compiled = compile_formal_property(
        formal_expr, parameter_names=[p["name"] for p in params], function_name=fn_name
    )
    assert compiled.compilable and compiled.assertion_expr
    pre_exprs, _ = compile_preconditions(
        preconds, parameter_names=[p["name"] for p in params], function_name=fn_name
    )
    harness = build_hypothesis_harness(
        function_name=fn_name,
        is_async=is_async,
        strategies=specs,
        assertion_expr=compiled.assertion_expr,
        expected_behavior=formal_expr,
        max_examples=15,
        deadline_ms=500,
        precondition_exprs=pre_exprs,
    )
    resp = await DockerWorkerClient().execute(
        WorkerExecutionRequest(
            execution_id=f"gen_{case_name}",
            verification_run_id="run_gen",
            source_code=code,
            harness_code=harness,
        ),
        limits=WorkerResourceLimits(timeout_seconds=15),
    )
    assert resp.test_status == expected_status
    if expected_status == "passed":
        assert resp.tests_executed >= 1
    else:
        assert resp.counterexample is not None
