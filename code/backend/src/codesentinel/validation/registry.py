"""Validator registry supporting pluggable, ordered validation layers."""

from __future__ import annotations

from codesentinel.validation.base import PropertyValidator


class ValidatorRegistry:
    """Ordered registry of PropertyValidator instances."""

    def __init__(self) -> None:
        self._validators: list[PropertyValidator] = []
        self._names: set[str] = set()

    def register(self, validator: PropertyValidator) -> None:
        """Register a validator, rejecting duplicate names."""
        if validator.name in self._names:
            msg = f"Validator '{validator.name}' is already registered."
            raise ValueError(msg)
        self._names.add(validator.name)
        self._validators.append(validator)

    def get_validators(self) -> list[PropertyValidator]:
        """Return registered validators in execution order."""
        return list(self._validators)
