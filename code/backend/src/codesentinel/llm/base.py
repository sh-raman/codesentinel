"""Provider-independent LLM interface and data structures."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class LLMGenerationRequest:
    """Structured prompt payload sent to any LLM provider."""

    system_instruction: str
    user_prompt: str
    response_schema: type[Any] | None = None
    max_output_tokens: int = 4096
    temperature: float = 0.2


@dataclass(frozen=True)
class LLMUsageMetadata:
    """Optional token usage reported by the provider."""

    prompt_tokens: int | None = None
    candidates_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True)
class LLMGenerationResponse:
    """Normalized response returned by an LLM provider."""

    raw_text: str
    provider: str
    model: str
    usage: LLMUsageMetadata | None = None
    finish_reason: str | None = None


@runtime_checkable
class LLMProvider(Protocol):
    """Provider-independent protocol for structured semantic property generation."""

    @property
    def provider_name(self) -> str:
        """Identifier of the provider (e.g., 'gemini')."""

    @property
    def model_name(self) -> str:
        """Identifier of the configured model."""

    async def generate_structured(
        self,
        request: LLMGenerationRequest,
    ) -> LLMGenerationResponse:
        """Send a structured prompt and return a normalized response."""
