"""Source-evidence validator — checks property claims against Phase 3 AST facts."""

from __future__ import annotations

from codesentinel.validation.analyzers.evidence_analyzer import (
    allowed_formal_names,
    check_formal_expression,
    extract_backtick_identifiers,
    resolve_function_evidence,
)
from codesentinel.validation.models import (
    FindingSeverity,
    ValidationContext,
    ValidationFinding,
    ValidatorOutcomeStatus,
    ValidatorResult,
)


class SourceEvidenceValidator:
    """Verifies parameter, return, and source-evidence alignment with Phase 3 AST."""

    name = "source_evidence"
    version = "1.0.0"

    def is_applicable(self, context: ValidationContext) -> bool:
        return (
            resolve_function_evidence(
                context.ast_payload, context.source_code, context.function_name
            )
            is not None
        )

    def validate(self, context: ValidationContext) -> ValidatorResult:
        fn_ev = resolve_function_evidence(
            context.ast_payload, context.source_code, context.function_name
        )
        if fn_ev is None:
            return ValidatorResult(
                validator_name=self.name,
                validator_version=self.version,
                applicable=False,
                status=ValidatorOutcomeStatus.NOT_APPLICABLE,
                limitations=["Target function was not found in AST analysis."],
            )

        findings: list[ValidationFinding] = []
        supporting: list[str] = []
        limitations: list[str] = []

        if not context.source_evidence:
            findings.append(
                ValidationFinding(
                    finding_id="evidence_missing",
                    validator_name=self.name,
                    severity=FindingSeverity.WARNING,
                    result=ValidatorOutcomeStatus.WARNING,
                    explanation="Property does not cite explicit sourceEvidence snippets.",
                )
            )
        else:
            normalized_slice = " ".join(fn_ev.source_slice.split())
            matched = 0
            for snippet in context.source_evidence:
                norm_snip = " ".join(snippet.split())
                if norm_snip and (
                    norm_snip in normalized_slice
                    or norm_snip in " ".join(context.source_code.split())
                ):
                    matched += 1
                    supporting.append(f"Verified source snippet match: '{snippet[:80]}'.")
            if matched == 0:
                limitations.append(
                    "Provided sourceEvidence strings are descriptive rather than exact "
                    "source-slice matches."
                )

        # Check formal expression identifiers against real parameters & in-scope names
        allowed = allowed_formal_names(fn_ev, context.ast_payload)
        if context.formal_representation:
            ok, names, _ = check_formal_expression(context.formal_representation)
            if ok:
                unknown = sorted(n for n in names if n not in allowed)
                if unknown:
                    findings.append(
                        ValidationFinding(
                            finding_id="evidence_unknown_formal_identifiers",
                            validator_name=self.name,
                            severity=FindingSeverity.ERROR,
                            result=ValidatorOutcomeStatus.FAILED,
                            explanation=(
                                "Formal representation references identifier(s) not present in "
                                f"function parameters or scope: {', '.join(unknown)}."
                            ),
                            evidence=context.formal_representation,
                        )
                    )
                else:
                    supporting.append(
                        "All identifiers in formalRepresentation match function parameters/scope."
                    )

        # Check backtick-quoted identifiers in description/expectedBehavior
        quoted = extract_backtick_identifiers(f"{context.description} {context.expected_behavior}")
        unknown_quoted = sorted(q for q in quoted if q not in allowed)
        if unknown_quoted:
            findings.append(
                ValidationFinding(
                    finding_id="evidence_unknown_quoted_identifiers",
                    validator_name=self.name,
                    severity=FindingSeverity.WARNING,
                    result=ValidatorOutcomeStatus.WARNING,
                    explanation=(
                        "Property text quotes identifier(s) not found in function parameters "
                        f"or scope: {', '.join(unknown_quoted)}."
                    ),
                )
            )

        # Check return behavior consistency
        if not fn_ev.return_statements and any(
            kw in context.expected_behavior.lower() for kw in ("returns ", "return value", "output")
        ):
            findings.append(
                ValidationFinding(
                    finding_id="evidence_return_claim_without_return",
                    validator_name=self.name,
                    severity=FindingSeverity.WARNING,
                    result=ValidatorOutcomeStatus.WARNING,
                    explanation=(
                        f"Property mentions a return value, but '{fn_ev.name}' has no explicit "
                        "return statements in the AST (returns None implicitly)."
                    ),
                    source_location=f"lines {fn_ev.start_line}-{fn_ev.end_line}",
                )
            )

        if not fn_ev.annotated_parameters and not fn_ev.has_return_annotation:
            limitations.append(
                "Function lacks static type annotations; parameter/return types cannot be "
                "verified statically."
            )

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
            limitations=limitations,
        )
