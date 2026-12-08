"""Assumption validator — classifies LLM assumptions against static AST evidence."""

from __future__ import annotations

import re

from codesentinel.validation.analyzers.evidence_analyzer import resolve_function_evidence
from codesentinel.validation.models import (
    AssumptionAssessment,
    AssumptionClassification,
    FindingSeverity,
    ValidationContext,
    ValidationFinding,
    ValidatorOutcomeStatus,
    ValidatorResult,
)

_EXTERNAL_SPEC_RE = re.compile(
    r"\b(policy|business\s+rule|specification|requirement|external|contract|intended)\b",
    re.IGNORECASE,
)
_TYPE_MENTION_RE = re.compile(
    r"\b(type|integer|int|float|str|string|list|dict|set|tuple|bool|numeric)\b",
    re.IGNORECASE,
)
_NON_EMPTY_OR_GUARD_RE = re.compile(
    r"\b(non[- ]?empty|valid|positive|non[- ]?negative|sorted|not\s+none|in\s+range)\b",
    re.IGNORECASE,
)


class AssumptionValidator:
    """Classifies assumptions without rejecting properties solely for missing specs."""

    name = "assumption"
    version = "1.0.0"

    def is_applicable(self, context: ValidationContext) -> bool:
        return True

    def validate(self, context: ValidationContext) -> ValidatorResult:
        if not context.assumptions:
            return ValidatorResult(
                validator_name=self.name,
                validator_version=self.version,
                applicable=True,
                status=ValidatorOutcomeStatus.PASSED,
                supporting_evidence=["No explicit unverified assumptions listed."],
            )

        fn_ev = resolve_function_evidence(
            context.ast_payload, context.source_code, context.function_name
        )
        assessments: list[AssumptionAssessment] = []
        unsupported: list[str] = []
        findings: list[ValidationFinding] = []
        limitations: list[str] = []

        for assumption in context.assumptions:
            lower = assumption.lower()
            if fn_ev is not None and ("no return" in lower and len(fn_ev.return_statements) > 0):
                assessments.append(
                    AssumptionAssessment(
                        assumption=assumption,
                        classification=AssumptionClassification.CONTRADICTED,
                        reason="Function has explicit return statements in AST.",
                    )
                )
                unsupported.append(assumption)
                findings.append(
                    ValidationFinding(
                        finding_id="assumption_contradicted",
                        validator_name=self.name,
                        severity=FindingSeverity.ERROR,
                        result=ValidatorOutcomeStatus.FAILED,
                        explanation=f"Assumption contradicts AST evidence: '{assumption}'.",
                    )
                )
            elif _EXTERNAL_SPEC_RE.search(assumption):
                assessments.append(
                    AssumptionAssessment(
                        assumption=assumption,
                        classification=AssumptionClassification.UNKNOWN,
                        reason=(
                            "Relies on an external specification or business policy not present "
                            "in static source."
                        ),
                    )
                )
                unsupported.append(assumption)
                limitations.append(f"External specification assumption: {assumption}")
            elif _TYPE_MENTION_RE.search(assumption):
                has_ann = fn_ev is not None and (
                    fn_ev.annotated_parameters or fn_ev.has_return_annotation
                )
                if has_ann:
                    assessments.append(
                        AssumptionAssessment(
                            assumption=assumption,
                            classification=AssumptionClassification.SUPPORTED,
                            reason="Type annotations are present in the function signature.",
                        )
                    )
                else:
                    assessments.append(
                        AssumptionAssessment(
                            assumption=assumption,
                            classification=AssumptionClassification.UNSUPPORTED,
                            reason=(
                                "Function has no static type annotations enforcing this assumption."
                            ),
                        )
                    )
                    unsupported.append(assumption)
            elif _NON_EMPTY_OR_GUARD_RE.search(assumption):
                has_conditionals = bool(
                    fn_ev and any(c.get("kind") in {"if", "elif"} for c in fn_ev.control_flow)
                )
                classification = (
                    AssumptionClassification.PARTIALLY_SUPPORTED
                    if has_conditionals
                    else AssumptionClassification.UNSUPPORTED
                )
                reason = (
                    "Function contains conditional guards, but runtime precondition enforcement "
                    "cannot be proven statically."
                    if has_conditionals
                    else "No conditional guards found in AST to enforce this precondition."
                )
                assessments.append(
                    AssumptionAssessment(
                        assumption=assumption,
                        classification=classification,
                        reason=reason,
                    )
                )
                if classification == AssumptionClassification.UNSUPPORTED:
                    unsupported.append(assumption)
            else:
                assessments.append(
                    AssumptionAssessment(
                        assumption=assumption,
                        classification=AssumptionClassification.UNKNOWN,
                        reason="Cannot be verified or falsified from static AST evidence alone.",
                    )
                )

        if unsupported and not any(f.severity == FindingSeverity.ERROR for f in findings):
            findings.append(
                ValidationFinding(
                    finding_id="assumption_unsupported_or_unknown",
                    validator_name=self.name,
                    severity=FindingSeverity.WARNING,
                    result=ValidatorOutcomeStatus.WARNING,
                    explanation=(
                        f"{len(unsupported)} assumption(s) cannot be verified from static source "
                        "alone."
                    ),
                )
            )

        has_errors = any(f.severity == FindingSeverity.ERROR for f in findings)
        has_warnings = any(f.severity == FindingSeverity.WARNING for f in findings)
        status = (
            ValidatorOutcomeStatus.FAILED
            if has_errors
            else ValidatorOutcomeStatus.WARNING
            if has_warnings
            else ValidatorOutcomeStatus.PASSED
        )

        return ValidatorResult(
            validator_name=self.name,
            validator_version=self.version,
            applicable=True,
            status=status,
            findings=findings,
            unsupported_assumptions=unsupported,
            assumption_assessments=assessments,
            limitations=limitations,
        )
