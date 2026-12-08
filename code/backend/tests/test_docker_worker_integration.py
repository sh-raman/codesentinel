"""Real isolated Docker container integration & security tests for Phase 6.

These tests execute real Python & Hypothesis harnesses inside disposable
`codesentinel-worker:phase6` containers with `--network=none`, `--read-only`,
`--cap-drop=ALL`, and non-root UID 10001.
"""

from __future__ import annotations

import pytest

from codesentinel.execution.resource_limits import (
    MutationOutcomeStatus,
    WorkerResourceLimits,
)
from codesentinel.execution.worker_client import DockerWorkerClient
from codesentinel.execution.worker_protocol import WorkerExecutionRequest
from codesentinel.testing.hypothesis.property_compiler import compile_formal_property
from codesentinel.testing.hypothesis.strategies import build_strategies_for_function
from codesentinel.testing.hypothesis.test_builder import build_hypothesis_harness
from codesentinel.testing.mutation.executor import execute_mutations


@pytest.mark.asyncio
async def test_live_docker_worker_hypothesis_pass_fail_oracle_and_mutation() -> None:
    worker = DockerWorkerClient(image="codesentinel-worker:phase6")
    limits = WorkerResourceLimits(timeout_seconds=15)

    # 1. Passing Hypothesis execution + oracle + mutation killing inside Docker
    code = "def add(a: int, b: int) -> int:\n    return a + b\n"
    oracle_code = "def add(a: int, b: int) -> int:\n    return a + b\n"
    specs, ok, _ = build_strategies_for_function(
        [
            {"name": "a", "kind": "positional_or_keyword", "annotation": "int"},
            {"name": "b", "kind": "positional_or_keyword", "annotation": "int"},
        ]
    )
    assert ok
    compiled = compile_formal_property(
        "res == a + b", parameter_names=["a", "b"], function_name="add"
    )
    assert compiled.compilable and compiled.assertion_expr
    harness = build_hypothesis_harness(
        function_name="add",
        is_async=False,
        strategies=specs,
        assertion_expr=compiled.assertion_expr,
        expected_behavior="Returns a + b",
        max_examples=20,
        deadline_ms=500,
        oracle_source=oracle_code,
    )

    resp = await worker.execute(
        WorkerExecutionRequest(
            execution_id="live_pass_1",
            verification_run_id="run_live_1",
            source_code=code,
            harness_code=harness,
        ),
        limits=limits,
    )
    assert resp.test_status == "passed"
    assert resp.tests_executed == 20
    assert resp.timed_out is False

    # Mutation execution: changing `+` to `-` must be KILLED by `res == a + b`
    mut_outcomes = await execute_mutations(
        worker_client=worker,
        verification_run_id="run_live_1",
        source_code=code,
        function_name="add",
        harness_code=harness,
        limits=limits,
        max_mutations=1,
    )
    assert len(mut_outcomes) == 1
    assert mut_outcomes[0].status == MutationOutcomeStatus.KILLED

    # 2. Failing Hypothesis execution -> shrunk counterexample inside Docker
    buggy_code = "def abs_val(x: int) -> int:\n    return x\n"
    specs2, _, _ = build_strategies_for_function(
        [{"name": "x", "kind": "positional_or_keyword", "annotation": "int"}]
    )
    comp2 = compile_formal_property("res >= 0", parameter_names=["x"], function_name="abs_val")
    assert comp2.assertion_expr
    harness2 = build_hypothesis_harness(
        function_name="abs_val",
        is_async=False,
        strategies=specs2,
        assertion_expr=comp2.assertion_expr,
        expected_behavior="Result is non-negative",
        max_examples=30,
        deadline_ms=500,
    )
    resp_fail = await worker.execute(
        WorkerExecutionRequest(
            execution_id="live_fail_1",
            verification_run_id="run_live_2",
            source_code=buggy_code,
            harness_code=harness2,
        ),
        limits=limits,
    )
    assert resp_fail.test_status == "failed"
    assert resp_fail.counterexample is not None
    assert resp_fail.counterexample.inputs["x"] < 0


@pytest.mark.asyncio
async def test_live_docker_worker_security_isolation_and_timeout() -> None:
    worker = DockerWorkerClient(image="codesentinel-worker:phase6")

    # Verify non-root UID 10001, read-only root fs, and network disabled
    sec_harness = """
import os, socket
def run_harness():
    uid = os.getuid()
    ro_blocked = False
    try:
        with open("/root_write_test", "w") as f:
            f.write("x")
    except OSError:
        ro_blocked = True

    net_blocked = False
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1.0)
        s.connect(("1.1.1.1", 80))
    except OSError:
        net_blocked = True

    ok = (uid == 10001) and ro_blocked and net_blocked
    return {
        "testsExecuted": 1,
        "testsPassed": 1 if ok else 0,
        "testsFailed": 0 if ok else 1,
        "testsSkipped": 0,
        "testStatus": "passed" if ok else "failed",
        "failureCategory": None if ok else "security_check_failed",
        "counterexample": None,
        "reproducibility": {"uid": uid, "roBlocked": ro_blocked, "netBlocked": net_blocked},
    }
"""
    sec_resp = await worker.execute(
        WorkerExecutionRequest(
            execution_id="live_sec_1",
            verification_run_id="run_sec_1",
            source_code="x = 1",
            harness_code=sec_harness,
        ),
        limits=WorkerResourceLimits(timeout_seconds=10),
    )
    assert sec_resp.test_status == "passed"
    assert sec_resp.reproducibility["uid"] == 10001
    assert sec_resp.reproducibility["roBlocked"] is True
    assert sec_resp.reproducibility["netBlocked"] is True

    # Verify infinite loop is terminated by container timeout
    loop_harness = """
def run_harness():
    while True:
        pass
"""
    timeout_resp = await worker.execute(
        WorkerExecutionRequest(
            execution_id="live_timeout_1",
            verification_run_id="run_timeout_1",
            source_code="x = 1",
            harness_code=loop_harness,
        ),
        limits=WorkerResourceLimits(timeout_seconds=2),
    )
    assert timeout_resp.timed_out is True
    assert timeout_resp.test_status == "timeout"
