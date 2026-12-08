"""End-to-end Phase 7 verification pipeline orchestration tests."""

from __future__ import annotations

import asyncio
import json

import pytest
from httpx import AsyncClient
from mock_llm_provider import MockLLMProvider
from test_execution_api import MockWorkerClient

from codesentinel.execution.worker_client import DockerWorkerClient, WorkerExecutionError
from codesentinel.execution.worker_protocol import WorkerExecutionResponse
from codesentinel.llm.errors import LLMConfigurationError, LLMTimeoutError
from codesentinel.routes.executions import get_worker_client
from codesentinel.routes.properties import get_llm_provider


@pytest.mark.asyncio
async def test_e2e_verification_pipeline_with_live_docker_worker_and_mutations(
    client: AsyncClient,
) -> None:
    """Full Phase 3 -> 4 (MockLLM) -> 5 -> 6 (Real Docker) -> 7 report & retrieval."""
    code = "def add(a: int, b: int) -> int:\n    return a + b\n"
    llm_payload = json.dumps(
        {
            "properties": [
                {
                    "functionName": "add",
                    "category": "postcondition",
                    "description": "Returns the sum of a and b.",
                    "preconditions": [],
                    "expectedBehavior": "Result equals a + b",
                    "formalRepresentation": "res == a + b",
                    "explanation": "Observed return expression a + b.",
                    "assumptions": [],
                    "sourceEvidence": ["return a + b"],
                    "confidence": 0.9,
                    "status": "candidate",
                },
                {
                    "functionName": "add",
                    "category": "invariant",
                    "description": "Commutative under integer addition.",
                    "preconditions": [],
                    "expectedBehavior": "add(a, b) == add(b, a)",
                    "formalRepresentation": "add(a, b) == add(b, a)",
                    "explanation": "Addition is symmetric.",
                    "assumptions": [],
                    "sourceEvidence": ["return a + b"],
                    "confidence": 0.85,
                    "status": "candidate",
                },
            ],
            "limitations": [],
            "uncertaintyNotes": [],
        }
    )

    app = client._transport.app  # type: ignore[attr-defined]
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(responses=[llm_payload])
    app.dependency_overrides[get_worker_client] = lambda: DockerWorkerClient()
    try:
        resp = await client.post(
            "/api/v1/verification/run",
            json={
                "projectName": "add_e2e",
                "sourceCode": code,
                "language": "python",
                "idempotencyKey": "e2e-add-001",
                "executionConfig": {"maxExamples": 15, "runMutations": True},
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    report = resp.json()
    assert report["isMock"] is False
    assert report["overallOutcome"] == "completed"
    assert report["status"] == "passed"
    assert report["currentStage"] == "report_generation"
    assert report["syntaxValidation"]["isValid"] is True
    assert report["ast"]["functionName"] == "add"
    assert report["summary"]["totalPropertiesGenerated"] == 2
    assert report["summary"]["experimentallyValidatedCount"] == 2
    assert report["summary"]["executionsPassed"] == 2
    assert "not constitute formal proof" in report["summary"]["scientificDisclaimer"]
    assert any(m["status"] == "killed" for m in report["executions"][0]["mutations"])

    # Retrieval via GET /api/v1/verification/{run_id}
    run_id = report["runId"]
    get_resp = await client.get(f"/api/v1/verification/{run_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["runId"] == run_id
    assert get_resp.json()["overallOutcome"] == "completed"

    # Idempotency: repeating with same idempotencyKey returns the exact existing runId
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(
        responses=[LLMTimeoutError("Should not be called")]
    )
    try:
        idem_resp = await client.post(
            "/api/v1/verification/run",
            json={
                "projectName": "add_e2e",
                "sourceCode": code,
                "language": "python",
                "idempotencyKey": "e2e-add-001",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert idem_resp.status_code == 200
    assert idem_resp.json()["runId"] == run_id


@pytest.mark.asyncio
async def test_e2e_syntax_invalid_and_generation_failures(client: AsyncClient) -> None:
    app = client._transport.app  # type: ignore[attr-defined]

    # 1. Syntax invalid -> downstream skipped
    r_syn = await client.post(
        "/api/v1/verification/run",
        json={"projectName": "bad_syn", "sourceCode": "def broken(:\n    pass\n"},
    )
    assert r_syn.status_code == 200
    body_syn = r_syn.json()
    assert body_syn["overallOutcome"] == "syntax_invalid"
    assert body_syn["syntaxValidation"]["isValid"] is False
    stage_map = {s["id"]: s["status"] for s in body_syn["stages"]}
    assert stage_map["syntax_validation"] == "failed"
    assert stage_map["property_generation"] == "skipped"
    assert stage_map["property_testing"] == "skipped"

    # 2. Missing API key / LLM timeout -> run preserved, failed outcome
    for err in (
        LLMConfigurationError("GEMINI_API_KEY missing"),
        LLMTimeoutError("Provider timed out"),
    ):
        app.dependency_overrides[get_llm_provider] = lambda e=err: MockLLMProvider(responses=[e])
        try:
            r_err = await client.post(
                "/api/v1/verification/run",
                json={"projectName": "llm_fail", "sourceCode": "def f(x: int):\n    return x\n"},
            )
        finally:
            app.dependency_overrides.clear()
        assert r_err.status_code == 200
        assert r_err.json()["overallOutcome"] == "failed"
        assert r_err.json()["errorMessage"] is not None

    # 3. Empty property generation -> inconclusive
    empty_json = json.dumps({"properties": [], "limitations": ["No info"], "uncertaintyNotes": []})
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(responses=[empty_json])
    try:
        r_empty = await client.post(
            "/api/v1/verification/run",
            json={"projectName": "empty_gen", "sourceCode": "def f(x: int):\n    return x\n"},
        )
    finally:
        app.dependency_overrides.clear()
    assert r_empty.status_code == 200
    assert r_empty.json()["overallOutcome"] == "inconclusive"

    # 4. All properties rejected -> failed
    bad_prop_json = json.dumps(
        {
            "properties": [
                {
                    "functionName": "f",
                    "category": "invariant",
                    "description": "Formally proven bug-free for all inputs.",
                    "preconditions": [],
                    "expectedBehavior": "Always works.",
                    "formalRepresentation": None,
                    "explanation": "Overclaim.",
                    "assumptions": [],
                    "sourceEvidence": [],
                    "confidence": 0.5,
                    "status": "candidate",
                }
            ],
            "limitations": [],
            "uncertaintyNotes": [],
        }
    )
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(responses=[bad_prop_json])
    try:
        r_rej = await client.post(
            "/api/v1/verification/run",
            json={"projectName": "all_rej", "sourceCode": "def f(x: int):\n    return x\n"},
        )
    finally:
        app.dependency_overrides.clear()
    assert r_rej.status_code == 200
    assert r_rej.json()["overallOutcome"] == "failed"
    assert r_rej.json()["summary"]["rejectedCount"] == 1


@pytest.mark.asyncio
async def test_e2e_partial_completion_defects_and_worker_failure(client: AsyncClient) -> None:
    app = client._transport.app  # type: ignore[attr-defined]

    # 1. Partial completion: 1 passed + 1 unsupported -> partially_completed
    partial_json = json.dumps(
        {
            "properties": [
                {
                    "functionName": "f",
                    "category": "postcondition",
                    "description": "Identity return.",
                    "preconditions": [],
                    "expectedBehavior": "Returns x",
                    "formalRepresentation": "res == x",
                    "explanation": "Return x.",
                    "assumptions": [],
                    "sourceEvidence": ["return x"],
                    "confidence": 0.9,
                    "status": "candidate",
                },
                {
                    "functionName": "f",
                    "category": "invariant",
                    "description": "Natural language only property.",
                    "preconditions": [],
                    "expectedBehavior": "Preserves domain invariants",
                    "formalRepresentation": None,
                    "explanation": "No formal expr.",
                    "assumptions": [],
                    "sourceEvidence": ["return x"],
                    "confidence": 0.6,
                    "status": "candidate",
                },
            ],
            "limitations": [],
            "uncertaintyNotes": [],
        }
    )
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(responses=[partial_json])
    app.dependency_overrides[get_worker_client] = lambda: MockWorkerClient(
        [
            WorkerExecutionResponse(
                execution_id="w1",
                worker_status="completed",
                test_status="passed",
                tests_executed=10,
                tests_passed=10,
                tests_failed=0,
                tests_skipped=0,
                duration_ms=5,
            )
        ]
    )
    try:
        r_part = await client.post(
            "/api/v1/verification/run",
            json={"projectName": "partial", "sourceCode": "def f(x: int):\n    return x\n"},
        )
    finally:
        app.dependency_overrides.clear()
    assert r_part.status_code == 200
    assert r_part.json()["overallOutcome"] == "partially_completed"
    assert len(r_part.json()["unsupportedOrInconclusive"]) >= 1

    # 2. Live buggy function -> completed_with_findings + defect + counterexample
    buggy_json = json.dumps(
        {
            "properties": [
                {
                    "functionName": "abs_bug",
                    "category": "postcondition",
                    "description": "Output is always non-negative.",
                    "preconditions": [],
                    "expectedBehavior": "res >= 0",
                    "formalRepresentation": "res >= 0",
                    "explanation": "Absolute value invariant.",
                    "assumptions": [],
                    "sourceEvidence": ["return x"],
                    "confidence": 0.9,
                    "status": "candidate",
                }
            ],
            "limitations": [],
            "uncertaintyNotes": [],
        }
    )
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(responses=[buggy_json])
    app.dependency_overrides[get_worker_client] = lambda: DockerWorkerClient()
    try:
        r_bug = await client.post(
            "/api/v1/verification/run",
            json={
                "projectName": "buggy_abs",
                "sourceCode": "def abs_bug(x: int) -> int:\n    return x\n",
                "executionConfig": {"maxExamples": 20},
            },
        )
    finally:
        app.dependency_overrides.clear()
    assert r_bug.status_code == 200
    bug_body = r_bug.json()
    assert bug_body["overallOutcome"] == "completed_with_findings"
    assert bug_body["summary"]["defectsFound"] == 1
    assert bug_body["summary"]["counterexamplesFound"] == 1
    assert bug_body["counterexamples"][0]["serializedInput"]["x"] < 0

    # 3. Worker unavailable / crash -> inconclusive, zero fake defects
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(responses=[buggy_json])
    app.dependency_overrides[get_worker_client] = lambda: MockWorkerClient(
        [WorkerExecutionError("Docker daemon unavailable")]
    )
    try:
        r_werr = await client.post(
            "/api/v1/verification/run",
            json={
                "projectName": "worker_down",
                "sourceCode": "def abs_bug(x: int) -> int:\n    return x\n",
            },
        )
    finally:
        app.dependency_overrides.clear()
    assert r_werr.status_code == 200
    assert r_werr.json()["overallOutcome"] == "inconclusive"
    assert r_werr.json()["summary"]["defectsFound"] == 0

    # 4. 404 & 422 cases
    assert (await client.get("/api/v1/verification/nonexistent-run")).status_code == 404
    assert (
        await client.post("/api/v1/verification/run", json={"sourceCode": "   "})
    ).status_code == 422


@pytest.mark.asyncio
async def test_e2e_concurrent_verification_requests_stay_isolated(client: AsyncClient) -> None:
    p1 = json.dumps(
        {
            "properties": [
                {
                    "functionName": "f1",
                    "category": "postcondition",
                    "description": "Returns x + 1.",
                    "preconditions": [],
                    "expectedBehavior": "res == x + 1",
                    "formalRepresentation": "res == x + 1",
                    "explanation": "Add 1.",
                    "assumptions": [],
                    "sourceEvidence": ["return x + 1"],
                    "confidence": 0.9,
                    "status": "candidate",
                }
            ],
            "limitations": [],
            "uncertaintyNotes": [],
        }
    )
    p2 = json.dumps(
        {
            "properties": [
                {
                    "functionName": "f2",
                    "category": "postcondition",
                    "description": "Returns x * 2.",
                    "preconditions": [],
                    "expectedBehavior": "res == x * 2",
                    "formalRepresentation": "res == x * 2",
                    "explanation": "Mul 2.",
                    "assumptions": [],
                    "sourceEvidence": ["return x * 2"],
                    "confidence": 0.9,
                    "status": "candidate",
                }
            ],
            "limitations": [],
            "uncertaintyNotes": [],
        }
    )

    app = client._transport.app  # type: ignore[attr-defined]
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(responses=[p1, p2])
    app.dependency_overrides[get_worker_client] = lambda: MockWorkerClient(
        [
            WorkerExecutionResponse(
                execution_id="c1",
                worker_status="completed",
                test_status="passed",
                tests_executed=10,
                tests_passed=10,
                tests_failed=0,
                tests_skipped=0,
                duration_ms=4,
            ),
            WorkerExecutionResponse(
                execution_id="c2",
                worker_status="completed",
                test_status="passed",
                tests_executed=10,
                tests_passed=10,
                tests_failed=0,
                tests_skipped=0,
                duration_ms=4,
            ),
        ]
    )
    try:
        r1, r2 = await asyncio.gather(
            client.post(
                "/api/v1/verification/run",
                json={"projectName": "conc1", "sourceCode": "def f1(x: int):\n    return x + 1\n"},
            ),
            client.post(
                "/api/v1/verification/run",
                json={"projectName": "conc2", "sourceCode": "def f2(x: int):\n    return x * 2\n"},
            ),
        )
    finally:
        app.dependency_overrides.clear()

    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["runId"] != r2.json()["runId"]
    assert r1.json()["overallOutcome"] == "completed"
    assert r2.json()["overallOutcome"] == "completed"
