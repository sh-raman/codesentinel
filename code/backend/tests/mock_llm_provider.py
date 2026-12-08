"""Deterministic mock LLMProvider for automated Phase 4 testing."""

from __future__ import annotations

import json
from collections.abc import Sequence

from codesentinel.llm.base import (
    LLMGenerationRequest,
    LLMGenerationResponse,
    LLMUsageMetadata,
)
from codesentinel.llm.errors import LLMError


class MockLLMProvider:
    """Deterministic mock provider supporting queued responses and failure injection."""

    def __init__(
        self,
        *,
        responses: Sequence[str | Exception] | None = None,
        provider_name: str = "mock_gemini",
        model_name: str = "mock-gemini-2.5-flash",
    ) -> None:
        self._responses = list(responses or [])
        self._provider_name = provider_name
        self._model_name = model_name
        self.calls: list[LLMGenerationRequest] = []

    @property
    def provider_name(self) -> str:
        return self._provider_name

    @property
    def model_name(self) -> str:
        return self._model_name

    async def generate_structured(
        self,
        request: LLMGenerationRequest,
    ) -> LLMGenerationResponse:
        self.calls.append(request)

        if self._responses:
            nxt = self._responses.pop(0)
            if isinstance(nxt, Exception):
                raise nxt
            raw_text = nxt
        else:
            raw_text = json.dumps(
                {
                    "properties": [
                        {
                            "functionName": "add",
                            "category": "postcondition",
                            "description": "Returns the arithmetic sum of both integer inputs.",
                            "preconditions": ["a and b are integers"],
                            "expectedBehavior": "Result equals a + b",
                            "formalRepresentation": "res == a + b",
                            "explanation": "Observed return expression a + b.",
                            "assumptions": ["Inputs support + operator"],
                            "sourceEvidence": ["def add(a: int, b: int) -> int: return a + b"],
                            "confidence": 0.9,
                            "status": "candidate",
                        }
                    ],
                    "limitations": [],
                    "uncertaintyNotes": [],
                }
            )

        if isinstance(raw_text, LLMError):  # pragma: no cover - defensive
            raise raw_text

        return LLMGenerationResponse(
            raw_text=raw_text,
            provider=self._provider_name,
            model=self._model_name,
            usage=LLMUsageMetadata(prompt_tokens=120, candidates_tokens=60, total_tokens=180),
            finish_reason="STOP",
        )
