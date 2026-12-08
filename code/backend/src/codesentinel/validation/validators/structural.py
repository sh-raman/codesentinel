"""Structural validator — checks property shape, references, and syntax safely."""

from __future__ import annotations

import re

from codesentinel.llm.schemas import PropertyCategory
from codesentinel.validation.analyzers.evidence_analyzer import (
    check_formal_expression,
    extract_line_ranges,
    resolve_function_evidence,
)
from codesentinel.validation.models import (
    FindingSeverity,
    ValidationContext,
    ValidationFinding,
    ValidatorOutcomeStatus,
    ValidatorResult,
)

_SUPPORTED_CATEGORIES = {c.value for c in PropertyCategory}
_SUPPORTED_STATUSES = {"candidate", "structurally_valid", "experimentally_validated", "rejected"}
_UNSUPPORTED_PROOF_CLAIM_RE = re.compile(
    r"\b(formally\s+proven|mathematically\s+proven|guaranteed\s+bug[- ]?free|100%\s+correct)\b",
    re.IGNORECASE,
)


class StructuralValidator:
    """Validates structural completeness, category, AST target existence, and locations."""

    name = "structural"
    version = "1.0.0"

    def is_applicable(self, context: ValidationContext) -> bool:
        return True

    def validate(self, context: ValidationContext) -> ValidatorResult:
        findings: list[ValidationFinding] = []
        supporting: list[str] = []
        total_lines = max(1, len(context.source_code.splitlines()))

        if not context.property_id or not context.verification_run_id:
            findings.append(
                ValidationFinding(
                    finding_id="struct_missing_ids",
                    validator_name=self.name,
                    severity=FindingSeverity.ERROR,
                    result=ValidatorOutcomeStatus.FAILED,
                    explanation="Property ID and verification run ID are required.",
                )
            )

        if context.category not in _SUPPORTED_CATEGORIES:
            findings.append(
                ValidationFinding(
                    finding_id="struct_invalid_category",
                    validator_name=self.name,
                    severity=FindingSeverity.ERROR,
                    result=ValidatorOutcomeStatus.FAILED,
                    explanation=f"Unsupported property category '{context.category}'.",
                )
            )

        if context.current_status not in _SUPPORTED_STATUSES:
            findings.append(
                ValidationFinding(
                    finding_id="struct_invalid_status",
                    validator_name=self.name,
                    severity=FindingSeverity.ERROR,
                    result=ValidatorOutcomeStatus.FAILED,
                    explanation=f"Unsupported property status '{context.current_status}'.",
                )
            )

        desc = (context.description or "").strip()
        exp = (context.expected_behavior or "").strip()
        if len(desc) < 5 or not exp:
            findings.append(
                ValidationFinding(
                    finding_id="struct_empty_content",
                    validator_name=self.name,
                    severity=FindingSeverity.ERROR,
                    result=ValidatorOutcomeStatus.FAILED,
                    explanation="Property description and expectedBehavior must be non-empty.",
                )
            )
        elif context.function_name and desc.lower().strip(".: ") == context.function_name.lower():
            findings.append(
                ValidationFinding(
                    finding_id="struct_trivial_restatement",
                    validator_name=self.name,
                    severity=FindingSeverity.ERROR,
                    result=ValidatorOutcomeStatus.FAILED,
                    explanation=(
                        "Property description merely restates the function name without "
                        "expressing a verifiable property."
                    ),
                )
            )

        if _UNSUPPORTED_PROOF_CLAIM_RE.search(f"{desc} {context.explanation}"):
            findings.append(
                ValidationFinding(
                    finding_id="struct_unsupported_proof_claim",
                    validator_name=self.name,
                    severity=FindingSeverity.ERROR,
                    result=ValidatorOutcomeStatus.FAILED,
                    explanation=(
                        "Property makes an unsupported claim of formal proof or guaranteed "
                        "correctness."
                    ),
                )
            )

        fn_evidence = resolve_function_evidence(
            context.ast_payload, context.source_code, context.function_name
        )
        if fn_evidence is None:
            findings.append(
                ValidationFinding(
                    finding_id="struct_unknown_function",
                    validator_name=self.name,
                    severity=FindingSeverity.ERROR,
                    result=ValidatorOutcomeStatus.FAILED,
                    explanation=(
                        f"Referenced function '{context.function_name}' was not found in "
                        "the analyzed AST."
                    ),
                )
            )
        else:
            supporting.append(
                f"Target function '{fn_evidence.name}' resolved at lines "
                f"{fn_evidence.start_line}-{fn_evidence.end_line}."
            )

        for start, end in extract_line_ranges(context.code_location):
            if start < 1 or end < start or end > total_lines:
                findings.append(
                    ValidationFinding(
                        finding_id="struct_invalid_location",
                        validator_name=self.name,
                        severity=FindingSeverity.ERROR,
                        result=ValidatorOutcomeStatus.FAILED,
                        explanation=(
                            f"codeLocation '{context.code_location}' is outside source bounds "
                            f"(1-{total_lines})."
                        ),
                        source_location=context.code_location,
                    )
                )

        for ev in context.source_evidence:
            for start, end in extract_line_ranges(ev):
                if start < 1 or end < start or end > total_lines:
                    findings.append(
                        ValidationFinding(
                            finding_id="struct_invalid_evidence_range",
                            validator_name=self.name,
                            severity=FindingSeverity.WARNING,
                            result=ValidatorOutcomeStatus.WARNING,
                            explanation=(
                                f"Evidence line reference '{ev}' falls outside source bounds "
                                f"(1-{total_lines})."
                            ),
                        )
                    )

        if context.formal_representation:
            ok, _names, err = check_formal_expression(context.formal_representation)
            if not ok:
                findings.append(
                    ValidationFinding(
                        finding_id="struct_invalid_formal_expr",
                        validator_name=self.name,
                        severity=FindingSeverity.ERROR,
                        result=ValidatorOutcomeStatus.FAILED,
                        explanation=(
                            f"Formal representation is not a valid Python expression: {err}"
                        ),
                        evidence=context.formal_representation,
                    )
                )
            else:
                supporting.append("Formal representation parses as a valid Python expression.")

        has_errors = any(
            f.severity in {FindingSeverity.ERROR, FindingSeverity.CRITICAL} for f in findings
        )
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
