"""Validator interface (Protocol) for the general-purpose validation engine."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from codesentinel.validation.models import ValidationContext, ValidatorResult


@runtime_checkable
class PropertyValidator(Protocol):
    """Common contract implemented by all Phase 5 property validators."""

    @property
    def name(self) -> str:
        """Unique validator identifier."""

    @property
    def version(self) -> str:
        """Semantic version of this validator."""

    def is_applicable(self, context: ValidationContext) -> bool:
        """Return True if this validator can evaluate the given context."""

    def validate(self, context: ValidationContext) -> ValidatorResult:
        """Evaluate the property and return a structured ValidatorResult."""
