"""Provider-neutral LLM interface used by every domain workflow.

Domain modules depend on `LLMProvider` and the `LLMError` hierarchy only -
never on a vendor SDK. Gemini or another hosted provider can be added later
by implementing the same Protocol."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """Base class. `retryable` tells callers whether trying again can help."""

    retryable = False


class LLMUnavailable(LLMError):
    """The provider could not be reached (e.g. Ollama not running)."""

    retryable = True


class LLMTimeout(LLMError):
    retryable = True


class LLMModelNotFound(LLMError):
    """The configured model is not installed on the provider."""


class LLMBadResponse(LLMError):
    """Empty, non-JSON, or schema-invalid output after all attempts."""

    retryable = True


@dataclass(frozen=True)
class StructuredResult(Generic[T]):
    """Parsed output plus the metadata needed to cache and audit it."""

    parsed: T
    provider: str
    model: str
    prompt_version: str


class LLMProvider(Protocol):
    name: str
    model: str

    def generate_structured(
        self, *, system: str, prompt: str, schema: type[T], prompt_version: str, max_tokens: int | None = None
    ) -> StructuredResult[T]: ...

    def status(self) -> dict: ...
