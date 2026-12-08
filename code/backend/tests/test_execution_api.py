"""Service, persistence, and API tests for Phase 6 using a mocked WorkerClient."""

from __future__ import annotations

import json

import pytest
from httpx import AsyncClient
from mock_llm_provider import MockLLMProvider

from codesentinel.database.repositories import (
    CounterexampleRepository,
    DiscoveredDefectRepository,
    SemanticPropertyRepository,
    TestExecutionRepository,
)
from codesentinel.execution.resource_limits import WorkerResourceLimits
from codesentinel.execution.worker_client import WorkerExecutionError
from codesentinel.execution.worker_protocol import (
    WorkerCounterexample,
    WorkerExecutionRequest,
    WorkerExecutionResponse,
)
from codesentinel.routes.executions import get_worker_client
from codesentinel.routes.properties import get_llm_provider


class MockWorkerClient:
    """Deterministic mocked WorkerClient for API/persistence tests."""

    def __init__(self, responses: list[WorkerExecutionResponse | Exception]) -> None:
        self._responses = list(responses)
        self.requests: list[WorkerExecutionRequest] = []

    async def execute(
        self,
        request: WorkerExecutionRequest,
        *,
        limits: WorkerResourceLimits | None = None,
    ) -> WorkerExecutionResponse:
        self.requests.append(request)
        nxt = self._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt.model_copy(update={"execution_id": request.execution_id})


async def _prepare_validated_run(
    client: AsyncClient, code: str, fn_name: str, formal_expr: str | None
) -> tuple[str, str]:
    a_resp = await client.post(
        "/api/v1/analyze",
        json={"sourceCode": code, "language": "python", "projectName": "exec_test"},
    )
    assert a_resp.status_code == 200
    run_id = a_resp.json()["runId"]

    prop_payload = json.dumps(
        {
            "properties": [
                {
                    "functionName": fn_name,
                    "category": "postcondition",
                    "description": "Property for execution test.",
                    "preconditions": [],
                    "expectedBehavior": "Matches expected relation.",
                    "formalRepresentation": formal_expr,
                    "explanation": "Test property.",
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

    app = client._transport.app  # type: ignore[attr-defined]
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(responses=[prop_payload])
    try:
        g_resp = await client.post(
            "/api/v1/properties/generate",
            json={"verificationRunId": run_id},
        )
        assert g_resp.status_code == 200
        prop_id = g_resp.json()["properties"][0]["id"]
    finally:
        app.dependency_overrides.clear()

    v_resp = await client.post(
        "/api/v1/properties/validate",
        json={"verificationRunId": run_id},
    )
    assert v_resp.status_code == 200
    return run_id, prop_id


@pytest.mark.asyncio
async def test_api_execution_passed_and_failed_with_defect_and_counterexample(
    client: AsyncClient, isolated_db
) -> None:
    code = "def add(a: int, b: int) -> int:\n    return a + b\n"
    run_id, prop_id = await _prepare_validated_run(client, code, "add", "res == a + b")

    app = client._transport.app  # type: ignore[attr-defined]
    # 1. Passing execution
    pass_worker = MockWorkerClient(
        [
            WorkerExecutionResponse(
                execution_id="e1",
                worker_status="completed",
                test_status="passed",
                tests_executed=25,
                tests_passed=25,
                tests_failed=0,
                tests_skipped=0,
                duration_ms=12,
                worker_version="1.0.0",
                hypothesis_version="6.170.32",
                python_version="3.11.18",
            )
        ]
    )
    app.dependency_overrides[get_worker_client] = lambda: pass_worker
    try:
        r_pass = await client.post(
            "/api/v1/executions/run",
            json={"verificationRunId": run_id, "executionConfig": {"maxExamples": 25}},
        )
    finally:
        app.dependency_overrides.clear()

    assert r_pass.status_code == 200
    body_pass = r_pass.json()
    assert body_pass["passedCount"] == 1
    exec_id_1 = body_pass["executions"][0]["executionId"]

    async with isolated_db() as session:
        prop = await SemanticPropertyRepository(session).get_by_id(prop_id)
        assert prop is not None and prop.current_status == "experimentally_validated"

    # 2. Failing execution -> persists defect + counterexample
    fail_worker = MockWorkerClient(
        [
            WorkerExecutionResponse(
                execution_id="e2",
                worker_status="completed",
                test_status="failed",
                tests_executed=3,
                tests_passed=2,
                tests_failed=1,
                tests_skipped=0,
                duration_ms=9,
                failure_category="property_violation",
                counterexample=WorkerCounterexample(
                    inputs={"a": 1, "b": -1},
                    observed_output=0,
                    expected_behavior="res > 0",
                    failure_message="AssertionError: Property failed",
                ),
            )
        ]
    )
    app.dependency_overrides[get_worker_client] = lambda: fail_worker
    try:
        r_fail = await client.post(
            "/api/v1/executions/run",
            json={"verificationRunId": run_id, "propertyIds": [prop_id]},
        )
    finally:
        app.dependency_overrides.clear()

    assert r_fail.status_code == 200
    fail_item = r_fail.json()["executions"][0]
    assert fail_item["status"] == "failed"
    assert len(fail_item["defects"]) == 1
    assert len(fail_item["counterexamples"]) == 1
    assert fail_item["defects"][0]["isSimulated"] is False
    exec_id_2 = fail_item["executionId"]

    # Retrieve detail, history, and counterexamples via GET endpoints
    g_detail = await client.get(f"/api/v1/executions/{exec_id_2}")
    assert g_detail.status_code == 200
    assert len(g_detail.json()["counterexamples"]) == 1

    g_hist = await client.get(f"/api/v1/executions/run/{run_id}?limit=10&offset=0")
    assert g_hist.status_code == 200
    assert g_hist.json()["count"] == 2

    g_ce = await client.get(f"/api/v1/executions/{exec_id_2}/counterexamples")
    assert g_ce.status_code == 200
    assert g_ce.json()["counterexamples"][0]["serializedInput"] == {"a": 1, "b": -1}

    async with isolated_db() as session:
        assert len(await TestExecutionRepository(session).list_by_run(run_id)) == 2
        assert len(await DiscoveredDefectRepository(session).list_by_run(run_id)) == 1
        assert len(await CounterexampleRepository(session).list_by_execution(exec_id_2)) == 1
        assert len(await CounterexampleRepository(session).list_by_execution(exec_id_1)) == 0


@pytest.mark.asyncio
async def test_api_execution_unsupported_worker_crash_and_error_cases(
    client: AsyncClient,
) -> None:
    # Unsupported property (no formalRepresentation) -> recorded as unsupported, not passed
    code = "def f(x: int) -> int:\n    return x\n"
    run_id, _ = await _prepare_validated_run(client, code, "f", None)
    r_unsup = await client.post(
        "/api/v1/executions/run",
        json={"verificationRunId": run_id},
    )
    assert r_unsup.status_code == 200
    assert r_unsup.json()["unsupportedOrErrorCount"] == 1
    assert r_unsup.json()["executions"][0]["detailedStatus"] == "unsupported"

    # Worker crash / malformed output -> recorded as error, NOT software defect
    run_id2, _ = await _prepare_validated_run(client, code, "f", "res == x")
    app = client._transport.app  # type: ignore[attr-defined]
    app.dependency_overrides[get_worker_client] = lambda: MockWorkerClient(
        [WorkerExecutionError("Worker returned malformed response")]
    )
    try:
        r_err = await client.post(
            "/api/v1/executions/run",
            json={"verificationRunId": run_id2},
        )
    finally:
        app.dependency_overrides.clear()

    assert r_err.status_code == 200
    assert r_err.json()["executions"][0]["detailedStatus"] == "error"
    assert r_err.json()["executions"][0]["defects"] == []

    # 404 cases
    assert (
        await client.post("/api/v1/executions/run", json={"verificationRunId": "missing"})
    ).status_code == 404
    assert (await client.get("/api/v1/executions/missing")).status_code == 404
    assert (await client.get("/api/v1/executions/missing/counterexamples")).status_code == 404
