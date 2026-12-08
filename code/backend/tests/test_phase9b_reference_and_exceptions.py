"""Phase 9B tests: expected-exception properties, reference-oracle & reference-mutant validation."""

from __future__ import annotations

import json

import pytest
from httpx import AsyncClient
from mock_llm_provider import MockLLMProvider
from test_execution_api import MockWorkerClient

from codesentinel.execution.worker_protocol import WorkerExecutionResponse
from codesentinel.pipeline.test_execution_service import (
    _classify_property_soundness,
    _summarize_mutant_counts,
)
from codesentinel.routes.executions import get_worker_client
from codesentinel.routes.properties import get_llm_provider
from codesentinel.schemas.executions import MutationOutcomeResponse
from codesentinel.testing.hypothesis.property_compiler import compile_formal_property


def test_expected_exception_compiler_accepts_safe_and_rejects_unsafe() -> None:
    """Structured `raises(...)` contracts compile cleanly and reject unknown exceptions."""
    ok_simple = compile_formal_property(
        "raises(ValueError)",
        parameter_names=["price"],
        function_name="calc",
    )
    assert ok_simple.compilable is True
    assert ok_simple.expected_exception == "ValueError"
    assert ok_simple.exception_condition_expr is None

    ok_cond = compile_formal_property(
        "raises(ValueError, price < 0)",
        parameter_names=["price"],
        function_name="calc",
    )
    assert ok_cond.compilable is True
    assert ok_cond.expected_exception == "ValueError"
    assert ok_cond.exception_condition_expr == "price < 0"

    bad_exc = compile_formal_property(
        "raises(CustomError, price < 0)",
        parameter_names=["price"],
        function_name="calc",
    )
    assert bad_exc.compilable is False
    assert bad_exc.reason is not None and "CustomError" in bad_exc.reason

    bad_var = compile_formal_property(
        "raises(ValueError, unknown_var < 0)",
        parameter_names=["price"],
        function_name="calc",
    )
    assert bad_var.compilable is False


@pytest.mark.asyncio
async def test_live_docker_expected_exception_pass_and_mismatch(
    client: AsyncClient,
) -> None:
    """Expected ValueError passes, while missing or wrong exception type fails."""
    code = (
        "def always_value_err(x: int) -> int:\n"
        "    raise ValueError('always invalid')\n\n"
        "def returns_int(x: int) -> int:\n"
        "    return x + 1\n\n"
        "def raises_type_err(x: int) -> int:\n"
        "    raise TypeError('wrong type')\n"
    )

    def _one_prop(fn_name: str, desc: str, evidence: str) -> str:
        return json.dumps(
            {
                "properties": [
                    {
                        "functionName": fn_name,
                        "category": "boundary",
                        "description": desc,
                        "preconditions": [],
                        "expectedBehavior": "Raises ValueError.",
                        "formalRepresentation": "raises(ValueError)",
                        "explanation": desc,
                        "assumptions": [],
                        "sourceEvidence": [evidence],
                        "confidence": 0.9,
                        "status": "candidate",
                    }
                ],
                "limitations": [],
                "uncertaintyNotes": [],
            }
        )

    client._transport.app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(
        responses=[
            _one_prop(
                "always_value_err",
                "Always raises ValueError.",
                "raise ValueError('always invalid')",
            ),
            _one_prop(
                "returns_int",
                "False claim that returns_int raises ValueError.",
                "return x + 1",
            ),
            _one_prop(
                "raises_type_err",
                "False claim that raises_type_err raises ValueError.",
                "raise TypeError('wrong type')",
            ),
        ]
    )
    try:
        resp = await client.post(
            "/api/v1/verification/run",
            json={
                "projectName": "exception_contract_test",
                "sourceCode": code,
                "language": "python",
                "executionConfig": {"maxExamples": 15, "runMutations": False},
            },
        )
    finally:
        client._transport.app.dependency_overrides.pop(get_llm_provider, None)

    assert resp.status_code == 200
    body = resp.json()
    assert body["overallOutcome"] == "completed_with_findings"
    assert body["summary"]["executionsPassed"] == 1
    assert body["summary"]["executionsFailed"] == 2
    assert body["summary"]["experimentallyValidatedCount"] == 1
    assert body["summary"]["defectsFound"] == 2


@pytest.mark.asyncio
async def test_live_docker_over_constrained_under_constrained_and_killed_mutants(
    client: AsyncClient,
) -> None:
    """Evaluates reference-oracle + reference-mutant soundness classifications end-to-end."""
    code = "def bounded_step(x: int) -> int:\n    if x < 10:\n        return x + 1\n    return x\n"
    llm_payload = json.dumps(
        {
            "properties": [
                {
                    "functionName": "bounded_step",
                    "category": "postcondition",
                    "description": "Strong exact postcondition.",
                    "preconditions": [],
                    "expectedBehavior": "Equals x + 1 when x < 10, else x.",
                    "formalRepresentation": "(result == x + 1) if x < 10 else (result == x)",
                    "explanation": "Exact characterization of bounded_step.",
                    "assumptions": [],
                    "sourceEvidence": ["if x < 10: return x + 1", "return x"],
                    "confidence": 0.95,
                    "status": "candidate",
                },
                {
                    "functionName": "bounded_step",
                    "category": "postcondition",
                    "description": "Weak type-only postcondition.",
                    "preconditions": [],
                    "expectedBehavior": "Returns an int.",
                    "formalRepresentation": "isinstance(result, int)",
                    "explanation": "Weak type check.",
                    "assumptions": [],
                    "sourceEvidence": ["return x"],
                    "confidence": 0.6,
                    "status": "candidate",
                },
                {
                    "functionName": "bounded_step",
                    "category": "postcondition",
                    "description": "Over-constrained strict positivity.",
                    "preconditions": [],
                    "expectedBehavior": "Always strictly positive.",
                    "formalRepresentation": "result > 0",
                    "explanation": "Over-constrained because negative inputs yield <= 0.",
                    "assumptions": [],
                    "sourceEvidence": ["return x"],
                    "confidence": 0.4,
                    "status": "candidate",
                },
            ],
            "limitations": [],
            "uncertaintyNotes": [],
        }
    )

    client._transport.app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(
        responses=[llm_payload]
    )
    try:
        resp = await client.post(
            "/api/v1/verification/run",
            json={
                "projectName": "reference_soundness_test",
                "sourceCode": code,
                "language": "python",
                "executionConfig": {"maxExamples": 25, "runMutations": True},
                "oracleSource": {
                    "oracleType": "reference_implementation",
                    "source": "independent_ref",
                    "referenceCode": code,
                },
            },
        )
    finally:
        client._transport.app.dependency_overrides.pop(get_llm_provider, None)

    assert resp.status_code == 200
    body = resp.json()
    run_id = body["runId"]

    classifications = [
        ex["executionMetadata"]["referenceValidation"]["classification"]
        for ex in body["executions"]
    ]
    assert classifications == [
        "validated_against_reference",
        "potentially_under_constrained",
        "potentially_over_constrained",
    ]
    # Strong property killed at least 1 reference mutant
    assert (
        body["executions"][0]["executionMetadata"]["referenceValidation"]["mutantCounts"]["killed"]
        >= 1
    )
    assert (
        len(body["executions"][0]["executionMetadata"]["referenceValidation"]["mutantHashes"]) >= 1
    )
    # Weak property had surviving mutants and 0 killed
    assert (
        body["executions"][1]["executionMetadata"]["referenceValidation"]["mutantCounts"]["killed"]
        == 0
    )
    assert (
        body["executions"][1]["executionMetadata"]["referenceValidation"]["mutantCounts"][
            "survived"
        ]
        >= 1
    )

    # Verify GET reconstruction preserves referenceValidation evidence
    fetched = await client.get(f"/api/v1/verification/{run_id}")
    assert fetched.status_code == 200
    fetched_cls = [
        ex["executionMetadata"]["referenceValidation"]["classification"]
        for ex in fetched.json()["executions"]
    ]
    assert fetched_cls == classifications


@pytest.mark.asyncio
async def test_reference_inconclusive_and_unsupported_classifications(
    client: AsyncClient,
) -> None:
    """Unsupported parameter types and failing reference workers are classified honestly."""
    code = (
        "from typing import Callable\n\n"
        "def apply_fn(fn: Callable[[int], int], x: int) -> int:\n"
        "    return fn(x)\n"
    )
    llm_payload = json.dumps(
        {
            "properties": [
                {
                    "functionName": "apply_fn",
                    "category": "postcondition",
                    "description": "Returns an integer.",
                    "preconditions": [],
                    "expectedBehavior": "Result is an int.",
                    "formalRepresentation": "isinstance(result, int)",
                    "explanation": "Type check.",
                    "assumptions": [],
                    "sourceEvidence": ["return fn(x)"],
                    "confidence": 0.7,
                    "status": "candidate",
                }
            ],
            "limitations": [],
            "uncertaintyNotes": [],
        }
    )

    client._transport.app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(
        responses=[llm_payload]
    )
    try:
        resp = await client.post(
            "/api/v1/verification/run",
            json={
                "projectName": "unsupported_ref_test",
                "sourceCode": code,
                "language": "python",
                "executionConfig": {"maxExamples": 10, "runMutations": True},
                "oracleSource": {
                    "oracleType": "reference_implementation",
                    "source": "ref_apply",
                    "referenceCode": code,
                },
            },
        )
    finally:
        client._transport.app.dependency_overrides.pop(get_llm_provider, None)

    assert resp.status_code == 200
    body = resp.json()
    assert body["overallOutcome"] == "inconclusive"
    assert (
        body["executions"][0]["executionMetadata"]["referenceValidation"]["classification"]
        == "unsupported"
    )


def _mut(status: str, op: str = "comparison_operator_change") -> MutationOutcomeResponse:
    return MutationOutcomeResponse(
        operator=op,
        description="test mutant",
        line_number=2,
        status=status,
    )


def test_soundness_classification_and_mutant_counting_rules() -> None:
    """Covers all Phase 9B.1 soundness classifications and mutant-counting exclusions."""
    # 1. Reference passes, mutations disabled -> reference_passed_strength_not_evaluated
    cls, _ = _classify_property_soundness(
        has_reference_oracle=True,
        ref_status="passed",
        ref_tests_executed=20,
        ref_tests_passed=20,
        run_mutations=False,
        mutant_outcomes=[],
    )
    assert cls == "reference_passed_strength_not_evaluated"

    # 2. Ref passes, 1 mutant killed (equiv/inconclusive ignored) -> validated_against_reference
    cls, _ = _classify_property_soundness(
        has_reference_oracle=True,
        ref_status="passed",
        ref_tests_executed=20,
        ref_tests_passed=20,
        run_mutations=True,
        mutant_outcomes=[_mut("killed"), _mut("inconclusive"), _mut("equivalent_suspected")],
    )
    assert cls == "validated_against_reference"

    # 3. Reference passes, all usable mutants survive -> potentially_under_constrained
    cls, _ = _classify_property_soundness(
        has_reference_oracle=True,
        ref_status="passed",
        ref_tests_executed=20,
        ref_tests_passed=20,
        run_mutations=True,
        mutant_outcomes=[_mut("survived"), _mut("equivalent_suspected")],
    )
    assert cls == "potentially_under_constrained"

    # 4. Reference fails on valid inputs -> potentially_over_constrained
    cls, _ = _classify_property_soundness(
        has_reference_oracle=True,
        ref_status="failed",
        ref_tests_executed=5,
        ref_tests_passed=4,
        run_mutations=True,
        mutant_outcomes=[],
    )
    assert cls == "potentially_over_constrained"

    # 5. No non-equivalent mutants available -> inconclusive
    cls, _ = _classify_property_soundness(
        has_reference_oracle=True,
        ref_status="passed",
        ref_tests_executed=20,
        ref_tests_passed=20,
        run_mutations=True,
        mutant_outcomes=[_mut("equivalent_suspected")],
    )
    assert cls == "inconclusive"

    # 6 & 7. Mutant execution timeout / unsupported (all inconclusive) -> inconclusive
    cls, _ = _classify_property_soundness(
        has_reference_oracle=True,
        ref_status="passed",
        ref_tests_executed=20,
        ref_tests_passed=20,
        run_mutations=True,
        mutant_outcomes=[_mut("inconclusive"), _mut("invalid")],
    )
    assert cls == "inconclusive"

    # 8. Equivalent-suspected & unexecuted mutants excluded from killed/survived/evaluated/executed
    counts = _summarize_mutant_counts(
        [
            _mut("killed"),
            _mut("survived"),
            _mut("inconclusive"),
            _mut("equivalent_suspected"),
            _mut("invalid"),
            _mut("not_applicable"),
        ]
    )
    assert counts == {
        "generated": 6,
        "executed": 3,
        "evaluated": 2,
        "killed": 1,
        "survived": 1,
        "inconclusive": 1,
        "equivalentSuspected": 1,
    }

    # 9. Incomplete reference evidence (timed out / error / zero executed) -> inconclusive
    for kwargs in (
        {"ref_status": "failed", "ref_tests_executed": 1, "ref_timed_out": True},
        {"ref_status": "passed", "ref_tests_executed": 1, "ref_resource_limit_exceeded": True},
        {"ref_status": "error", "ref_tests_executed": 0, "ref_worker_status": "error"},
        {"ref_status": "passed", "ref_tests_executed": 0, "ref_tests_passed": 0},
    ):
        cls, _ = _classify_property_soundness(
            has_reference_oracle=True,
            run_mutations=True,
            mutant_outcomes=[],
            **kwargs,  # type: ignore[arg-type]
        )
        assert cls == "inconclusive"


@pytest.mark.asyncio
async def test_api_reference_passed_mutations_disabled_and_mutant_timeout_reconstruction(
    client: AsyncClient,
) -> None:
    """Verifies persisted report reconstruction for disabled mutations and mutant timeouts."""
    code = "def inc(x: int) -> int:\n    return x + 1\n"
    llm_payload = json.dumps(
        {
            "properties": [
                {
                    "functionName": "inc",
                    "category": "postcondition",
                    "description": "Output equals x + 1.",
                    "preconditions": [],
                    "expectedBehavior": "Returns x + 1.",
                    "formalRepresentation": "result == x + 1",
                    "explanation": "Matches return x + 1.",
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

    # Case A: Reference passes, mutations disabled -> reference_passed_strength_not_evaluated
    client._transport.app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(
        responses=[llm_payload]
    )
    try:
        resp_disabled = await client.post(
            "/api/v1/verification/run",
            json={
                "projectName": "ref_disabled_mut_test",
                "sourceCode": code,
                "language": "python",
                "executionConfig": {"maxExamples": 15, "runMutations": False},
                "oracleSource": {
                    "oracleType": "reference_implementation",
                    "source": "ref_inc",
                    "referenceCode": code,
                },
            },
        )
    finally:
        client._transport.app.dependency_overrides.pop(get_llm_provider, None)

    assert resp_disabled.status_code == 200
    body_a = resp_disabled.json()
    ref_meta_a = body_a["executions"][0]["executionMetadata"]["referenceValidation"]
    assert ref_meta_a["classification"] == "reference_passed_strength_not_evaluated"
    assert ref_meta_a["mutantCounts"]["evaluated"] == 0

    fetched_a = await client.get(f"/api/v1/verification/{body_a['runId']}")
    assert (
        fetched_a.json()["executions"][0]["executionMetadata"]["referenceValidation"][
            "classification"
        ]
        == "reference_passed_strength_not_evaluated"
    )

    # Case B: Reference passes, mutant worker times out -> inconclusive
    mock_worker = MockWorkerClient(
        responses=[
            WorkerExecutionResponse(
                execution_id="exec-cand",
                worker_status="completed",
                test_status="passed",
                tests_executed=15,
                tests_passed=15,
                tests_failed=0,
                tests_skipped=0,
                duration_ms=10,
            ),
            WorkerExecutionResponse(
                execution_id="exec-ref",
                worker_status="completed",
                test_status="passed",
                tests_executed=15,
                tests_passed=15,
                tests_failed=0,
                tests_skipped=0,
                duration_ms=10,
            ),
            WorkerExecutionResponse(
                execution_id="exec-mut-timeout",
                worker_status="timeout",
                test_status="error",
                timed_out=True,
                tests_executed=0,
                tests_passed=0,
                tests_failed=0,
                tests_skipped=0,
                duration_ms=15000,
            ),
        ]
    )
    client._transport.app.dependency_overrides[get_llm_provider] = lambda: MockLLMProvider(
        responses=[llm_payload]
    )
    client._transport.app.dependency_overrides[get_worker_client] = lambda: mock_worker
    try:
        resp_timeout = await client.post(
            "/api/v1/verification/run",
            json={
                "projectName": "mutant_timeout_test",
                "sourceCode": code,
                "language": "python",
                "executionConfig": {"maxExamples": 15, "runMutations": True},
                "oracleSource": {
                    "oracleType": "reference_implementation",
                    "source": "ref_inc",
                    "referenceCode": code,
                },
            },
        )
    finally:
        client._transport.app.dependency_overrides.pop(get_llm_provider, None)
        client._transport.app.dependency_overrides.pop(get_worker_client, None)

    assert resp_timeout.status_code == 200
    ref_meta_b = resp_timeout.json()["executions"][0]["executionMetadata"]["referenceValidation"]
    assert ref_meta_b["classification"] == "inconclusive"
    assert ref_meta_b["mutantCounts"]["inconclusive"] == 1
    assert ref_meta_b["mutantCounts"]["evaluated"] == 0
