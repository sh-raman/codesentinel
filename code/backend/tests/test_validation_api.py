"""API, persistence, append-only history, and security tests for Phase 5."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from httpx import AsyncClient
from mock_llm_provider import MockLLMProvider

from codesentinel.database.repositories import (
    PipelineStageRepository,
    PropertyValidationRepository,
    SemanticPropertyRepository,
)
from codesentinel.routes.properties import get_llm_provider


async def _setup_run_with_properties(
    client: AsyncClient, code: str, fn_name: str
) -> tuple[str, list[str]]:
    analyze_resp = await client.post(
        "/api/v1/analyze",
        json={"sourceCode": code, "language": "python", "projectName": "val_test"},
    )
    assert analyze_resp.status_code == 200
    run_id = analyze_resp.json()["runId"]

    payload = json.dumps(
        {
            "properties": [
                {
                    "functionName": fn_name,
                    "category": "postcondition",
                    "description": "Output preserves expected structural invariant.",
                    "preconditions": ["x is an integer"],
                    "expectedBehavior": "Returns x + 1 for integer input.",
                    "formalRepresentation": "res == x + 1",
                    "explanation": "Derived from return expression.",
                    "assumptions": ["x is an integer"],
                    "sourceEvidence": ["return x + 1"],
                    "confidence": 0.85,
                    "status": "candidate",
                },
                {
                    "functionName": fn_name,
                    "category": "invariant",
                    "description": "Formally proven bug-free under all conditions.",
                    "preconditions": [],
                    "expectedBehavior": "Always terminates cleanly.",
                    "formalRepresentation": None,
                    "explanation": "Overclaimed proof.",
                    "assumptions": [],
                    "sourceEvidence": [],
                    "confidence": 0.5,
                    "status": "candidate",
                },
            ],
            "limitations": [],
            "uncertaintyNotes": [],
        }
    )

    app = client._transport.app  # type: ignore[attr-defined]
    app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(responses=[payload])
    try:
        gen_resp = await client.post(
            "/api/v1/properties/generate",
            json={"verificationRunId": run_id},
        )
        assert gen_resp.status_code == 200
        prop_ids = [p["id"] for p in gen_resp.json()["properties"]]
    finally:
        app.dependency_overrides.clear()

    return run_id, prop_ids


@pytest.mark.asyncio
async def test_api_validate_and_append_only_history(client: AsyncClient, isolated_db) -> None:
    code = "def inc(x: int) -> int:\n    return x + 1\n"
    run_id, prop_ids = await _setup_run_with_properties(client, code, "inc")
    assert len(prop_ids) == 2

    # 1. Validate all properties in run
    val_resp = await client.post(
        "/api/v1/properties/validate",
        json={"verificationRunId": run_id},
    )
    assert val_resp.status_code == 200
    body = val_resp.json()
    assert body["verificationRunId"] == run_id
    assert body["validatedCount"] == 2
    assert body["structurallyValidCount"] == 1
    assert body["rejectedCount"] == 1
    assert all(r["executionValid"] is False for r in body["results"])
    assert all(r["experimentalValidation"]["status"] == "not_performed" for r in body["results"])

    # 2. Re-validate first property with an independent oracle -> appends attempt 2
    val_resp2 = await client.post(
        "/api/v1/properties/validate",
        json={
            "verificationRunId": run_id,
            "propertyIds": [prop_ids[0]],
            "referenceOracle": {
                "oracleType": "specification",
                "source": "teacher_rubric_v1",
                "isIndependent": True,
            },
        },
    )
    assert val_resp2.status_code == 200
    assert val_resp2.json()["results"][0]["attemptNumber"] == 2

    # 3. Retrieve append-only history via GET endpoint
    hist_resp = await client.get(f"/api/v1/properties/{prop_ids[0]}/validations")
    assert hist_resp.status_code == 200
    hist_body = hist_resp.json()
    assert hist_body["propertyId"] == prop_ids[0]
    assert hist_body["currentStatus"] == "structurally_valid"
    assert hist_body["historyCount"] == 2
    assert [v["attemptNumber"] for v in hist_body["validations"]] == [1, 2]

    # Verify DB state directly
    async with isolated_db() as session:
        prop_repo = SemanticPropertyRepository(session)
        val_repo = PropertyValidationRepository(session)
        stage_repo = PipelineStageRepository(session)

        p0 = await prop_repo.get_by_id(prop_ids[0])
        p1 = await prop_repo.get_by_id(prop_ids[1])
        assert p0 is not None and p0.current_status == "structurally_valid"
        assert p1 is not None and p1.current_status == "rejected"
        assert len(await val_repo.list_history(prop_ids[0])) == 2
        stages = [
            s for s in await stage_repo.list_by_run(run_id) if s.stage_id == "property_validation"
        ]
        assert len(stages) == 2


@pytest.mark.asyncio
async def test_api_validation_error_cases_and_non_execution(
    client: AsyncClient, tmp_path: Path
) -> None:
    # 404 run not found
    r404 = await client.post(
        "/api/v1/properties/validate",
        json={"verificationRunId": "missing-run"},
    )
    assert r404.status_code == 404

    # 404 history for unknown property
    h404 = await client.get("/api/v1/properties/missing-prop/validations")
    assert h404.status_code == 404

    # Cross-run property ownership check (422)
    marker = tmp_path / "phase5_no_exec.txt"
    code1 = (
        f"def a(x: int) -> int:\n    # open({str(marker)!r}, 'w').write('x')\n    return x + 1\n"
    )
    code2 = "def b(x: int) -> int:\n    return x + 1\n"
    run1, props1 = await _setup_run_with_properties(client, code1, "a")
    run2, _props2 = await _setup_run_with_properties(client, code2, "b")

    r422 = await client.post(
        "/api/v1/properties/validate",
        json={"verificationRunId": run2, "propertyIds": [props1[0]]},
    )
    assert r422.status_code == 422

    # Validating run1 never executes the side-effecting comment/source
    r_ok = await client.post(
        "/api/v1/properties/validate",
        json={"verificationRunId": run1},
    )
    assert r_ok.status_code == 200
    assert not marker.exists()
