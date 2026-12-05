"""Provider interfaces for LLM, embeddings, and safety."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class StructuredResponse:
    text: str
    citations: list[str] = field(default_factory=list)
    model_id: str = "unavailable"
    provider_id: str = "unavailable"
    prompt_version: str = "unavailable"
    input_tokens: int | None = None
    output_tokens: int | None = None
    mode: str = "offline"
    metadata: dict[str, Any] = field(default_factory=dict)


class LLMProvider(Protocol):
    def complete(self, request: dict[str, Any]) -> StructuredResponse: ...


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class SafetyProvider(Protocol):
    def check(self, text: str, channel: str) -> dict[str, Any]: ...
