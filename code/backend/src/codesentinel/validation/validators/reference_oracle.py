"""Reference-oracle validator — checks availability and independence of an oracle."""

from __future__ import annotations

from codesentinel.validation.models import (
    FindingSeverity,
    ValidationContext,
    ValidationFinding,
    ValidatorOutcomeStatus,
    ValidatorResult,
)


class ReferenceOracleValidator:
    """Evaluates whether an independent reference oracle is available."""

    name = "reference_oracle"
    version = "1.0.0"

    def is_applicable(self, context: ValidationContext) -> bool:
        return True

    def validate(self, context: ValidationContext) -> ValidatorResult:
        oracle = context.reference_oracle
        if oracle is None:
            return ValidatorResult(
                validator_name=self.name,
                validator_version=self.version,
                applicable=True,
                status=ValidatorOutcomeStatus.UNAVAILABLE,
                limitations=["No independent reference oracle was supplied."],
                metadata={"available": False, "referenceOracleValid": None},
            )

        if not oracle.is_independent or oracle.source.strip().lower() in {"llm", "self"}:
            return ValidatorResult(
                validator_name=self.name,
                validator_version=self.version,
                applicable=True,
                status=ValidatorOutcomeStatus.FAILED,
                findings=[
                    ValidationFinding(
                        finding_id="oracle_not_independent",
                        validator_name=self.name,
                        severity=FindingSeverity.ERROR,
                        result=ValidatorOutcomeStatus.FAILED,
                        explanation=(
                            "Supplied oracle is not independent of the LLM or unverified "
                            "implementation."
                        ),
                    )
                ],
                metadata={
                    "available": True,
                    "oracleType": oracle.oracle_type,
                    "source": oracle.source,
                    "referenceOracleValid": False,
                },
            )

        return ValidatorResult(
            validator_name=self.name,
            validator_version=self.version,
            applicable=True,
            status=ValidatorOutcomeStatus.PASSED,
            supporting_evidence=[
                f"Independent {oracle.oracle_type} oracle available from '{oracle.source}'."
            ],
            limitations=[
                "Runtime comparison against the oracle requires isolated execution (Phase 6)."
            ],
            metadata={
                "available": True,
                "oracleType": oracle.oracle_type,
                "source": oracle.source,
                "referenceOracleValid": None,  # Runtime check deferred to Phase 6
            },
        )
