"""Normalized, provider-independent LLM exceptions.

All provider-specific SDK exceptions are translated into these classes inside
the provider adapter so downstream services never couple to a vendor SDK and
credentials are never leaked in error messages.
"""

from __future__ import annotations


class LLMError(Exception):
    """Base exception for all LLM provider errors."""

    retryable: bool = False

    def __init__(self, message: str, *, provider: str | None = None) -> None:
        self.provider = provider
        super().__init__(message)


class LLMConfigurationError(LLMError):
    """Raised when required provider configuration (e.g., API key) is missing or invalid."""

    retryable = False


class LLMAuthenticationError(LLMError):
    """Raised when provider credentials are rejected (401/403). Never retried."""

    retryable = False


class LLMRateLimitError(LLMError):
    """Raised when the provider rate limit or quota is exceeded (429)."""

    retryable = True


class LLMTimeoutError(LLMError):
    """Raised when a provider request exceeds the configured timeout."""

    retryable = True


class LLMProviderUnavailableError(LLMError):
    """Raised on transient network errors or 5xx provider outages."""

    retryable = True


class LLMInvalidResponseError(LLMError):
    """Raised when model output is empty, truncated, refused, or fails schema validation."""

    retryable = False
