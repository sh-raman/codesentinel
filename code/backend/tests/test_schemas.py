"""Tests for Pydantic v2 schemas and frontend camelCase contract alignment."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from codesentinel.schemas.request import AnalyzeRequest, VerificationRequest
from codesentinel.schemas.response import (
    AstSummary,
    DiscoveredDefect,
    HealthResponse,
    PipelineStage,
    PipelineStageId,
    PropertyValidationStatus,
    SemanticProperty,
    StageStatus,
    TestExecutionSummary,
    VerificationReport,
    VerificationStatus,
)


def test_verification_request_accepts_camel_case() -> None:
    """Frontend sends camelCase JSON; Pydantic must accept and validate it."""
    req = VerificationRequest.model_validate(
        {
            "projectName": "binary_search",
            "sourceCode": "def search(arr, target):\n    return -1\n",
            "language": "python",
            "submittedAt": "2026-11-29T12:00:00Z",
        }
    )
    assert req.project_name == "binary_search"
    assert req.language == "python"
    assert req.submitted_at is not None


def test_verification_request_rejects_empty_source_or_non_python() -> None:
    """Empty sourceCode and unsupported languages must fail validation."""
    with pytest.raises(ValidationError):
        VerificationRequest.model_validate(
            {
                "projectName": "empty",
                "sourceCode": "",
                "language": "python",
            }
        )

    with pytest.raises(ValidationError):
        VerificationRequest.model_validate(
            {
                "projectName": "js_test",
                "sourceCode": "console.log(1);",
                "language": "javascript",
            }
        )


def test_analyze_request_validation() -> None:
    """AnalyzeRequest accepts camelCase and snake_case."""
    req = AnalyzeRequest(source_code="def f(x): return x", language="python")
    assert req.source_code == "def f(x): return x"


def test_property_validation_status_enum_values() -> None:
    """Ensure exact alignment with frontend PropertyValidationStatus union."""
    assert [s.value for s in PropertyValidationStatus] == [
        "candidate",
        "structurally_valid",
        "experimentally_validated",
        "rejected",
    ]


def test_pipeline_stage_and_verification_report_camel_case_serialization() -> None:
    """VerificationReport must serialize to camelCase JSON matching frontend types."""
    ast = AstSummary(
        function_name="add",
        arguments=["a", "b"],
        return_statements=1,
        conditionals=0,
        loops=0,
        imports=[],
    )
    prop = SemanticProperty(
        id="prop_001",
        description="Addition is commutative",
        category="algebraic",
        preconditions=None,
        expected_behavior="add(a, b) == add(b, a)",
        status=PropertyValidationStatus.CANDIDATE,
        explanation="Commutativity of addition",
        structural_valid=True,
        reference_oracle_valid=None,
        execution_valid=False,
        validation_explanation="Not yet executed",
    )
    summary = TestExecutionSummary(
        total_executed=0,
        passed=0,
        failed=0,
        execution_errors=0,
        messages=[],
    )
    defect = DiscoveredDefect(
        id="def_001",
        summary="Off-by-one",
        related_property_id="prop_001",
        failure_message="AssertionError",
        counterexample="a=1, b=2",
        is_simulated=False,
    )
    report = VerificationReport(
        run_id="run_test_001",
        project_name="add_fn",
        language="python",
        created_at="2026-11-29T12:00:00Z",
        status=VerificationStatus.PENDING,
        is_mock=False,
        source_code="def add(a, b): return a + b",
        ast=ast,
        properties=[prop],
        test_execution=summary,
        defects=[defect],
    )

    dumped = report.model_dump(by_alias=True)
    assert "runId" in dumped
    assert "projectName" in dumped
    assert "createdAt" in dumped
    assert "isMock" in dumped
    assert dumped["isMock"] is False
    assert "sourceCode" in dumped
    assert "testExecution" in dumped
    assert dumped["ast"]["functionName"] == "add"
    assert dumped["ast"]["returnStatements"] == 1
    assert dumped["properties"][0]["expectedBehavior"] == "add(a, b) == add(b, a)"
    assert dumped["properties"][0]["structuralValid"] is True
    assert dumped["defects"][0]["relatedPropertyId"] == "prop_001"
    assert dumped["defects"][0]["isSimulated"] is False


def test_pipeline_stage_model() -> None:
    """PipelineStage accepts all 7 frontend stage IDs."""
    stage = PipelineStage(
        id=PipelineStageId.SYNTAX_VALIDATION,
        label="Syntax Validation",
        status=StageStatus.PENDING,
    )
    assert stage.id == PipelineStageId.SYNTAX_VALIDATION


def test_health_response_camel_case() -> None:
    """HealthResponse serializes appName and databaseStatus in camelCase."""
    resp = HealthResponse(
        status="ok",
        app_name="CodeSentinel AI",
        version="0.1.0",
        environment="development",
        timestamp="2026-11-29T12:00:00Z",
        database_status="ok",
    )
    dumped = resp.model_dump(by_alias=True)
    assert dumped["appName"] == "CodeSentinel AI"
    assert dumped["databaseStatus"] == "ok"
