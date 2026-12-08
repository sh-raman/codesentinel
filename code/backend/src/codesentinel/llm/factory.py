"""Provider factory selecting the configured LLMProvider implementation."""

from __future__ import annotations

from codesentinel.config import settings
from codesentinel.llm.base import LLMProvider
from codesentinel.llm.errors import LLMConfigurationError
from codesentinel.llm.providers.gemini_provider import GeminiProvider


def create_llm_provider(provider_name: str | None = None) -> LLMProvider:
    """Instantiate the configured LLM provider adapter."""
    selected = (provider_name or settings.llm_provider).strip().lower()

    if selected == "gemini":
        api_key = (
            settings.gemini_api_key.get_secret_value()
            if settings.gemini_api_key is not None
            else None
        )
        return GeminiProvider(
            api_key=api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )

    msg = f"Unsupported LLM provider '{selected}'. Supported providers: gemini."
    raise LLMConfigurationError(msg, provider=selected)
