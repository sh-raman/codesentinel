"""Unit and generalization tests for the Phase 5 validation engine and validators."""

from __future__ import annotations

from pathlib import Path

import pytest

from codesentinel.pipeline.analysis_service import AnalysisService
from codesentinel.validation.analyzers.evidence_analyzer import check_formal_expression
from codesentinel.validation.engine import PropertyValidationEngine
from codesentinel.validation.models import (
    AssumptionClassification,
    ReferenceOracleSpec,
    SiblingPropertySummary,
    TestabilityClassification,
    ValidationContext,
    ValidatorOutcomeStatus,
)
from codesentinel.validation.registry import ValidatorRegistry
from codesentinel.validation.validators.structural import StructuralValidator


def _analyze_dict(code: str) -> dict:
    resp = AnalysisService().analyze_source(code)
    return resp.model_dump(by_alias=True)


def _ctx(
    code: str,
    *,
    function_name: str | None = "fn",
    category: str = "postcondition",
    description: str = "Returns a deterministic transformed value.",
    preconditions: list[str] | None = None,
    expected_behavior: str = "Output satisfies expected invariant.",
    formal_representation: str | None = None,
    explanation: str = "Derived from return statement and control flow.",
    assumptions: list[str] | None = None,
    source_evidence: list[str] | None = None,
    code_location: str | None = "lines 1-2",
    siblings: list[SiblingPropertySummary] | None = None,
    oracle: ReferenceOracleSpec | None = None,
) -> ValidationContext:
    return ValidationContext(
        property_id="prop-1",
        verification_run_id="run-1",
        function_name=function_name,
        code_location=code_location,
        category=category,
        description=description,
        preconditions=preconditions or [],
        expected_behavior=expected_behavior,
        formal_representation=formal_representation,
        explanation=explanation,
        assumptions=assumptions or [],
        source_evidence=source_evidence or [],
        current_status="candidate",
        source_code=code,
        ast_payload=_analyze_dict(code),
        sibling_properties=siblings or [],
        reference_oracle=oracle,
    )


def test_registry_prevents_duplicates_and_supports_extension() -> None:
    reg = ValidatorRegistry()
    reg.register(StructuralValidator())
    with pytest.raises(ValueError):
        reg.register(StructuralValidator())


def test_structural_and_source_evidence_reject_invalid_cases() -> None:
    code = "def fn(x: int) -> int:\n    return x + 1\n"
    engine = PropertyValidationEngine()

    # Valid property
    ok = engine.evaluate(
        _ctx(
            code,
            formal_representation="res == x + 1",
            source_evidence=["return x + 1"],
        )
    )
    assert ok.overall_status == "structurally_valid"
    assert ok.structural_valid is True
    assert ok.execution_valid is False
    assert ok.experimental_validation["status"] == "not_performed"

    # Unknown function
    bad_fn = engine.evaluate(_ctx(code, function_name="nonexistent"))
    assert bad_fn.overall_status == "rejected"

    # Trivial restatement of function name
    bad_trivial = engine.evaluate(_ctx(code, description="fn"))
    assert bad_trivial.overall_status == "rejected"

    # Unsupported proof claim
    bad_proof = engine.evaluate(_ctx(code, description="Formally proven bug-free for all inputs."))
    assert bad_proof.overall_status == "rejected"

    # Unknown identifier in formal representation
    bad_formal = engine.evaluate(_ctx(code, formal_representation="res == unknown_var + 1"))
    assert bad_formal.overall_status == "rejected"

    # Out-of-bounds code location
    bad_loc = engine.evaluate(_ctx(code, code_location="lines 1-99"))
    assert bad_loc.overall_status == "rejected"


def test_assumption_classifications_and_consistency() -> None:
    code = "def calc(price, rate):\n    if price > 0:\n        return price * rate\n    return 0\n"
    engine = PropertyValidationEngine()

    eval_res = engine.evaluate(
        _ctx(
            code,
            function_name="calc",
            code_location="lines 1-4",
            assumptions=[
                "Follows external discount policy.",
                "Inputs are float values.",
                "price is positive.",
                "Function has no return statements.",
            ],
        )
    )
    assert eval_res.overall_status == "rejected"  # Contradicted assumption
    classes = {a.classification for a in eval_res.assumption_assessments}
    assert AssumptionClassification.UNKNOWN in classes
    assert AssumptionClassification.UNSUPPORTED in classes
    assert AssumptionClassification.PARTIALLY_SUPPORTED in classes
    assert AssumptionClassification.CONTRADICTED in classes

    # Contradiction between precondition and expectedBehavior
    contra = engine.evaluate(
        _ctx(
            code,
            function_name="calc",
            code_location="lines 1-4",
            preconditions=["Function never raises exceptions"],
            expected_behavior="Raises ValueError on negative price",
        )
    )
    assert contra.overall_status == "rejected"


def test_testability_oracle_and_mutation_layers() -> None:
    engine = PropertyValidationEngine()

    # I/O function -> requires_external_fixture
    io_code = "def save_log(msg: str) -> None:\n    print(msg)\n"
    io_eval = engine.evaluate(_ctx(io_code, function_name="save_log", code_location="lines 1-2"))
    assert io_eval.testability == TestabilityClassification.REQUIRES_EXTERNAL_FIXTURE.value
    assert (
        io_eval.validation_summary["reference_oracle"] == ValidatorOutcomeStatus.UNAVAILABLE.value
    )

    # Async function -> requires_runtime_observation
    async_code = "async def fetch_item(item_id: int) -> int:\n    return item_id\n"
    async_eval = engine.evaluate(
        _ctx(async_code, function_name="fetch_item", code_location="lines 1-2")
    )
    assert async_eval.testability == TestabilityClassification.REQUIRES_RUNTIME_OBSERVATION.value

    # Non-independent oracle -> rejected; independent oracle -> accepted (runtime pending)
    pure_code = "def bound(x: int) -> bool:\n    return x >= 0 and x < 10\n"
    bad_oracle = engine.evaluate(
        _ctx(
            pure_code,
            function_name="bound",
            code_location="lines 1-2",
            oracle=ReferenceOracleSpec(
                oracle_type="specification", source="llm", is_independent=False
            ),
        )
    )
    assert bad_oracle.overall_status == "rejected"

    ok_oracle = engine.evaluate(
        _ctx(
            pure_code,
            function_name="bound",
            code_location="lines 1-2",
            oracle=ReferenceOracleSpec(
                oracle_type="specification", source="teacher_spec_v1", is_independent=True
            ),
        )
    )
    assert ok_oracle.overall_status == "structurally_valid"
    assert ok_oracle.mutation_plan["candidateCount"] >= 2
    assert all(c["mutatedSyntaxValid"] for c in ok_oracle.mutation_plan["candidates"])
    assert ok_oracle.validation_summary["mutation"] == ValidatorOutcomeStatus.PENDING.value


@pytest.mark.parametrize(
    ("fn_name", "code"),
    [
        ("rec_sum", "def rec_sum(n):\n    return 0 if n <= 0 else n + rec_sum(n - 1)\n"),
        ("dict_merge", "def dict_merge(a, b):\n    return {**a, **b}\n"),
        ("set_diff", "def set_diff(xs, ys):\n    return set(xs) - set(ys)\n"),
        ("mutate_list", "def mutate_list(items):\n    items.append(1)\n"),
        (
            "nested_fn",
            "def nested_fn(x):\n    def inner(y):\n        return y * 2\n    return inner(x)\n",
        ),
    ],
)
def test_generalization_across_unseen_program_structures(
    fn_name: str, code: str, tmp_path: Path
) -> None:
    """Validation works generically across diverse Python structures without hardcoding."""
    engine = PropertyValidationEngine()
    res = engine.evaluate(
        _ctx(
            code,
            function_name=fn_name,
            code_location="lines 1-2",
            description=f"Evaluates structural behavior of {fn_name}.",
            expected_behavior="Behavior aligns with observed implementation.",
        )
    )
    assert res.overall_status == "structurally_valid"
    assert res.execution_valid is False


def test_evidence_analyzer_comprehension_scope_and_free_names() -> None:
    """Comprehension targets stay scoped locally while genuinely undefined names are reported."""
    cases = [
        ("[x * 2 for x in numbers]", {"numbers"}),
        ("{x for x in numbers if x > 0}", {"numbers"}),
        ("{x: x * 2 for x in numbers}", {"numbers"}),
        ("all(result >= x for x in numbers)", {"all", "result", "numbers"}),
        ("[x * 2 for row in matrix for x in row]", {"matrix"}),
        ("all(v >= 0 for k, v in items)", {"all", "items"}),
        ("all(result >= y for x in numbers)", {"all", "result", "numbers", "y"}),
        ("sum(x for x in numbers) + x", {"sum", "numbers", "x"}),
    ]
    for expr, expected_free in cases:
        is_valid, free_names, err = check_formal_expression(expr)
        assert is_valid is True, f"{expr} failed: {err}"
        assert err is None
        assert free_names == expected_free


def test_validation_engine_comprehension_scope_and_undefined_rejection() -> None:
    """Engine accepts valid generator comprehensions and rejects unbound names inside/outside."""
    code = "def find_maximum(numbers: list[int]) -> int:\n    return max(numbers)\n"
    engine = PropertyValidationEngine()

    valid_gen = engine.evaluate(
        _ctx(
            code,
            function_name="find_maximum",
            formal_representation="all(result >= x for x in numbers)",
            source_evidence=["return max(numbers)"],
        )
    )
    assert valid_gen.overall_status == "structurally_valid"

    valid_param_and_result = engine.evaluate(
        _ctx(
            code,
            function_name="find_maximum",
            formal_representation="result >= numbers[0]",
            source_evidence=["return max(numbers)"],
        )
    )
    assert valid_param_and_result.overall_status == "structurally_valid"

    bad_inside = engine.evaluate(
        _ctx(
            code,
            function_name="find_maximum",
            formal_representation="all(result >= y for x in numbers)",
            source_evidence=["return max(numbers)"],
        )
    )
    assert bad_inside.overall_status == "rejected"
    assert bad_inside.rejection_reason is not None and "y" in bad_inside.rejection_reason

    bad_outside = engine.evaluate(
        _ctx(
            code,
            function_name="find_maximum",
            formal_representation="sum(x for x in numbers) + x > 0",
            source_evidence=["return max(numbers)"],
        )
    )
    assert bad_outside.overall_status == "rejected"
    assert bad_outside.rejection_reason is not None and "x" in bad_outside.rejection_reason
