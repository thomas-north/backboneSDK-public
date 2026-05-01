from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


class ProviderError(Exception):
    """Raised when a provider call fails unrecoverably."""


@dataclass(frozen=True)
class ProviderCapabilities:
    """Capability flags for a provider. Defaults to no optional capabilities."""

    supports_structured: bool = False
    # Extend here in later phases: supports_tools, supports_vision, etc.


class GenerateRequest(BaseModel):
    model: str
    prompt: str
    system: str | None = None
    temperature: float = 0.0
    max_tokens: int | None = None


class GenerateResponse(BaseModel):
    content: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class StructuredGenerateRequest(BaseModel):
    model: str
    prompt: str
    system: str | None = None
    temperature: float = 0.0
    max_tokens: int | None = None
    output_schema: dict[str, Any]


class StructuredGenerateResponse(BaseModel):
    data: dict[str, Any]
    model: str
    raw_content: str


class ModelProvider(ABC):
    """Abstract base for all model providers."""

    def capabilities(self) -> ProviderCapabilities:
        """Return capability flags for this provider. Default: no optional capabilities."""
        return ProviderCapabilities()

    @abstractmethod
    def generate(self, request: GenerateRequest) -> GenerateResponse:
        """Plain text generation."""

    @abstractmethod
    def generate_structured(
        self, request: StructuredGenerateRequest
    ) -> StructuredGenerateResponse:
        """JSON-structured generation, validated against request.output_schema."""

    @abstractmethod
    def health_check(self) -> bool:
        """Return True if the provider is reachable and ready."""
