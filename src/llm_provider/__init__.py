"""LLM provider abstraction. `get_provider()` is the single place the active
provider is chosen (Ollama by default; Gemini is not wired in V1)."""

from __future__ import annotations

from llm_provider.base import (
    LLMBadResponse,
    LLMError,
    LLMModelNotFound,
    LLMProvider,
    LLMTimeout,
    LLMUnavailable,
    StructuredResult,
)
from llm_provider.ollama import OllamaProvider

__all__ = [
    "LLMBadResponse", "LLMError", "LLMModelNotFound", "LLMProvider", "LLMTimeout",
    "LLMUnavailable", "OllamaProvider", "StructuredResult", "get_provider",
]


def get_provider(timeout_s: float | None = None, model: str | None = None) -> LLMProvider:
    return OllamaProvider(timeout_s=timeout_s, model=model)
