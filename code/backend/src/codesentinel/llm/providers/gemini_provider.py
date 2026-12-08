"""Gemini LLM provider adapter using the official `google-genai` SDK."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from codesentinel.llm.base import (
    LLMGenerationRequest,
    LLMGenerationResponse,
    LLMUsageMetadata,
)
from codesentinel.llm.errors import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMError,
    LLMInvalidResponseError,
    LLMProviderUnavailableError,
    LLMRateLimitError,
    LLMTimeoutError,
)

logger = logging.getLogger(__name__)


def _strip_additional_properties(node: Any) -> Any:
    """Remove JSON-Schema `additionalProperties` rejected by Gemini v1 response_schema."""
    if isinstance(node, dict):
        return {
            k: _strip_additional_properties(v)
            for k, v in node.items()
            if k != "additionalProperties"
        }
    if isinstance(node, list):
        return [_strip_additional_properties(item) for item in node]
    return node


def _sanitize_response_schema(schema: Any) -> Any:
    """Convert Pydantic schema models to a Gemini-compatible JSON schema."""
    model_json_schema = getattr(schema, "model_json_schema", None)
    if callable(model_json_schema):
        return _strip_additional_properties(model_json_schema())
    return schema


class GeminiProvider:
    """Concrete LLMProvider adapter for Google Gemini via `google-genai`."""

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key.strip() if api_key else ""
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._injected_client = client

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    def _get_client(self) -> Any:
        if self._injected_client is not None:
            return self._injected_client
        if not self._api_key:
            msg = "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY to enable generation."
            raise LLMConfigurationError(msg, provider=self.provider_name)
        timeout_ms = max(1000, int(self._timeout_seconds * 1000))
        return genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )

    def _translate_api_error(self, exc: genai_errors.APIError) -> LLMError:
        code = getattr(exc, "code", None)
        if code in {401, 403}:
            return LLMAuthenticationError(
                "Gemini API authentication failed. Verify GEMINI_API_KEY.",
                provider=self.provider_name,
            )
        if code == 429:
            return LLMRateLimitError(
                "Gemini API rate limit or quota exceeded.",
                provider=self.provider_name,
            )
        if code in {408, 504}:
            return LLMTimeoutError(
                "Gemini API request timed out.",
                provider=self.provider_name,
            )
        if code is not None and code >= 500:
            return LLMProviderUnavailableError(
                f"Gemini API temporarily unavailable (status {code}).",
                provider=self.provider_name,
            )
        return LLMProviderUnavailableError(
            "Gemini API request failed.",
            provider=self.provider_name,
        )

    async def generate_structured(
        self,
        request: LLMGenerationRequest,
    ) -> LLMGenerationResponse:
        """Invoke Gemini asynchronously with bounded retries for transient errors."""
        client = self._get_client()

        config_kwargs: dict[str, Any] = {
            "system_instruction": request.system_instruction,
            "response_mime_type": "application/json",
            "max_output_tokens": request.max_output_tokens,
            "temperature": request.temperature,
        }
        if request.response_schema is not None:
            config_kwargs["response_schema"] = _sanitize_response_schema(
                request.response_schema
            )

        gen_config = types.GenerateContentConfig(**config_kwargs)

        last_error: LLMError | None = None
        for attempt in range(self._max_retries + 1):
            try:
                raw_resp = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=self._model,
                        contents=request.user_prompt,
                        config=gen_config,
                    ),
                    timeout=self._timeout_seconds,
                )
                return self._normalize_response(raw_resp)
            except TimeoutError:
                last_error = LLMTimeoutError(
                    f"Gemini request exceeded {self._timeout_seconds}s timeout.",
                    provider=self.provider_name,
                )
            except genai_errors.APIError as exc:
                last_error = self._translate_api_error(exc)
            except LLMError as exc:
                last_error = exc
            except Exception as exc:
                logger.warning("Unexpected Gemini transport error: %s", type(exc).__name__)
                last_error = LLMProviderUnavailableError(
                    "Gemini transport error occurred.",
                    provider=self.provider_name,
                )

            if not last_error.retryable or attempt >= self._max_retries:
                raise last_error

            backoff_s = min(4.0, 0.5 * (2**attempt))
            logger.info(
                "Retrying Gemini request (attempt %d/%d) after %.1fs",
                attempt + 1,
                self._max_retries,
                backoff_s,
            )
            await asyncio.sleep(backoff_s)

        if last_error is not None:  # pragma: no cover - defensive
            raise last_error
        msg = "Gemini generation failed without a response."
        raise LLMProviderUnavailableError(msg, provider=self.provider_name)

    def _normalize_response(self, raw_resp: Any) -> LLMGenerationResponse:
        text = getattr(raw_resp, "text", None)
        finish_reason: str | None = None

        candidates = getattr(raw_resp, "candidates", None) or []
        if candidates:
            fr = getattr(candidates[0], "finish_reason", None)
            finish_reason = str(fr) if fr is not None else None

        if finish_reason and "MAX_TOKENS" in finish_reason.upper():
            msg = "Gemini response was truncated due to output token limit."
            raise LLMInvalidResponseError(msg, provider=self.provider_name)

        if not isinstance(text, str) or not text.strip():
            msg = "Gemini returned an empty response."
            raise LLMInvalidResponseError(msg, provider=self.provider_name)

        usage_raw = getattr(raw_resp, "usage_metadata", None)
        usage: LLMUsageMetadata | None = None
        if usage_raw is not None:
            usage = LLMUsageMetadata(
                prompt_tokens=getattr(usage_raw, "prompt_token_count", None),
                candidates_tokens=getattr(usage_raw, "candidates_token_count", None),
                total_tokens=getattr(usage_raw, "total_token_count", None),
            )

        return LLMGenerationResponse(
            raw_text=text,
            provider=self.provider_name,
            model=self._model,
            usage=usage,
            finish_reason=finish_reason,
        )
