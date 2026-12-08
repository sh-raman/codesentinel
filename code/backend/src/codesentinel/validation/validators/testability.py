"""Testability validator — classifies whether a property can be tested in Phase 6."""

from __future__ import annotations

from codesentinel.validation.analyzers.evidence_analyzer import (
    check_formal_expression,
    detect_runtime_dependencies,
    resolve_function_evidence,
)
from codesentinel.validation.models import (
    FindingSeverity,
    TestabilityClassification,
    ValidationContext,
    ValidationFinding,
    ValidatorOutcomeStatus,
    ValidatorResult,
)


class TestabilityValidator:
    """Evaluates testability without generating or executing runtime tests."""

    name = "testability"
    version = "1.0.0"

    def is_applicable(self, context: ValidationContext) -> bool:
        return True

    def validate(self, context: ValidationContext) -> ValidatorResult:
        fn_ev = resolve_function_evidence(
            context.ast_payload, context.source_code, context.function_name
        )
        if fn_ev is None:
            return ValidatorResult(
                validator_name=self.name,
                validator_version=self.version,
                applicable=True,
                status=ValidatorOutcomeStatus.WARNING,
                findings=[
                    ValidationFinding(
                        finding_id="testability_no_function",
                        validator_name=self.name,
                        severity=FindingSeverity.WARNING,
                        result=ValidatorOutcomeStatus.WARNING,
                        explanation="Target function not found; insufficient info for testing.",
                    )
                ],
                limitations=["Target function unavailable in AST."],
                metadata={"classification": TestabilityClassification.INSUFFICIENT_INFORMATION},
            )

        runtime_deps = detect_runtime_dependencies(fn_ev, context.ast_payload)
        has_formal = bool(
            context.formal_representation
            and check_formal_expression(context.formal_representation)[0]
        )
        has_returns = len(fn_ev.return_statements) > 0
        limitations: list[str] = []
        supporting: list[str] = []

        if runtime_deps:
            classification = TestabilityClassification.REQUIRES_EXTERNAL_FIXTURE
            limitations.append(
                f"Function relies on I/O, time, randomness, or external state: "
                f"{', '.join(runtime_deps)}."
            )
        elif fn_ev.is_async:
            classification = TestabilityClassification.REQUIRES_RUNTIME_OBSERVATION
            limitations.append("Async function requires an async-capable test harness.")
        elif not has_returns and not has_formal:
            classification = TestabilityClassification.REQUIRES_RUNTIME_OBSERVATION
            limitations.append(
                "Function has no explicit return statements; testing requires observing "
                "side effects or mutated state."
            )
        elif not has_formal and len(context.expected_behavior.strip()) < 10:
            classification = TestabilityClassification.INSUFFICIENT_INFORMATION
            limitations.append("Expected behavior is too imprecise to derive an assertion.")
        elif context.reference_oracle is None and any(
            kw in " ".join(context.assumptions).lower()
            for kw in ("specification", "policy", "external", "business rule")
        ):
            classification = TestabilityClassification.REQUIRES_REFERENCE_ORACLE
            limitations.append(
                "Property depends on an external specification without a supplied reference oracle."
            )
        elif context.preconditions:
            classification = TestabilityClassification.TESTABLE_WITH_PRECONDITIONS
            supporting.append(
                "Inputs, outputs, and preconditions are identifiable for property-based testing."
            )
        else:
            classification = TestabilityClassification.DIRECTLY_TESTABLE
            supporting.append(
                "Inputs and observable return behavior are identifiable for property-based testing."
            )

        if not fn_ev.annotated_parameters:
            limitations.append(
                "Parameters lack type annotations; Phase 6 input generation will require "
                "strategy inference."
            )

        return ValidatorResult(
            validator_name=self.name,
            validator_version=self.version,
            applicable=True,
            status=ValidatorOutcomeStatus.PASSED,
            supporting_evidence=supporting,
            limitations=limitations,
            metadata={"classification": classification.value, "runtimeDependencies": runtime_deps},
        )
