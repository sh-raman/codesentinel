"""Consistency validator — checks internal contradictions and duplicate properties."""

from __future__ import annotations

import re

from codesentinel.validation.models import (
    FindingSeverity,
    ValidationContext,
    ValidationFinding,
    ValidatorOutcomeStatus,
    ValidatorResult,
)

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _normalized_tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


class ConsistencyValidator:
    """Detects internal contradictions and duplicate sibling properties."""

    name = "consistency"
    version = "1.0.0"

    def is_applicable(self, context: ValidationContext) -> bool:
        return True

    def validate(self, context: ValidationContext) -> ValidatorResult:
        findings: list[ValidationFinding] = []
        supporting: list[str] = []

        pre_text = " ".join(context.preconditions).lower()
        exp_text = context.expected_behavior.lower()

        # Check obvious direct contradiction between precondition and expected behavior
        contradiction_pairs = [
            ("never raises", "raises "),
            ("must not raise", "raises "),
            ("always returns none", "returns non-none"),
            ("returns non-none", "always returns none"),
            ("is empty", "is non-empty"),
            ("is non-empty", "is empty"),
        ]
        for a, b in contradiction_pairs:
            if (a in pre_text and b in exp_text) or (b in pre_text and a in exp_text):
                findings.append(
                    ValidationFinding(
                        finding_id="consistency_precondition_contradiction",
                        validator_name=self.name,
                        severity=FindingSeverity.ERROR,
                        result=ValidatorOutcomeStatus.FAILED,
                        explanation=(f"Preconditions ('{a}') contradict expectedBehavior ('{b}')."),
                    )
                )

        # Check duplicate preconditions
        if len(context.preconditions) > 1:
            norm_pre = [p.strip().lower() for p in context.preconditions if p.strip()]
            if len(norm_pre) != len(set(norm_pre)):
                findings.append(
                    ValidationFinding(
                        finding_id="consistency_duplicate_preconditions",
                        validator_name=self.name,
                        severity=FindingSeverity.WARNING,
                        result=ValidatorOutcomeStatus.WARNING,
                        explanation="Property lists duplicate precondition entries.",
                    )
                )

        # Check near-duplicate sibling properties for the same function
        own_tokens = _normalized_tokens(f"{context.description} {context.expected_behavior}")
        for sib in context.sibling_properties:
            if sib.property_id == context.property_id:
                continue
            if sib.function_name != context.function_name:
                continue
            sib_tokens = _normalized_tokens(f"{sib.description} {sib.expected_behavior}")
            if not own_tokens or not sib_tokens:
                continue
            jaccard = len(own_tokens & sib_tokens) / len(own_tokens | sib_tokens)
            if jaccard >= 0.85:
                findings.append(
                    ValidationFinding(
                        finding_id="consistency_near_duplicate_sibling",
                        validator_name=self.name,
                        severity=FindingSeverity.WARNING,
                        result=ValidatorOutcomeStatus.WARNING,
                        explanation=(
                            f"Property closely duplicates sibling property '{sib.property_id}' "
                            f"(token similarity {jaccard:.2f})."
                        ),
                    )
                )

        if not findings:
            supporting.append("No internal contradictions or duplicate sibling properties found.")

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
            supporting_evidence=supporting,
        )
