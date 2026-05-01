import json
from typing import Any

import httpx
import jsonschema

from backbonesdk.core.config import OllamaConfig
from backbonesdk.core.providers.base import (
    GenerateRequest,
    GenerateResponse,
    ModelProvider,
    ProviderCapabilities,
    ProviderError,
    StructuredGenerateRequest,
    StructuredGenerateResponse,
)


class OllamaProvider(ModelProvider):
    """Provider backed by a local Ollama instance."""

    def __init__(self, config: OllamaConfig | None = None) -> None:
        self._config = config or OllamaConfig()
        self._client = httpx.Client(
            base_url=self._config.base_url,
            timeout=self._config.timeout,
        )

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(supports_structured=True)

    def health_check(self) -> bool:
        try:
            response = self._client.get("/api/tags")
            response.raise_for_status()
            return True
        except Exception:
            return False

    def model_available(self, model: str) -> bool:
        """Return True if the named model is present in the local Ollama library."""
        try:
            response = self._client.get("/api/tags")
            response.raise_for_status()
            body = response.json()
            names = [m.get("name", "") for m in body.get("models", [])]
            return model in names
        except Exception:
            return False

    def generate(self, request: GenerateRequest) -> GenerateResponse:
        payload: dict[str, Any] = {
            "model": request.model,
            "prompt": request.prompt,
            "stream": False,
            "options": {"temperature": request.temperature},
        }
        if request.system:
            payload["system"] = request.system
        if request.max_tokens is not None:
            payload["options"]["num_predict"] = request.max_tokens

        try:
            response = self._client.post("/api/generate", json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama request failed: {exc}") from exc

        try:
            body = response.json()
            content = body["response"]
        except (KeyError, Exception) as exc:
            raise ProviderError(f"Ollama response parsing failed: {exc}") from exc

        return GenerateResponse(
            content=content,
            model=body.get("model", request.model),
            prompt_tokens=body.get("prompt_eval_count"),
            completion_tokens=body.get("eval_count"),
        )

    def generate_structured(
        self, request: StructuredGenerateRequest
    ) -> StructuredGenerateResponse:
        payload: dict[str, Any] = {
            "model": request.model,
            "prompt": request.prompt,
            "stream": False,
            "format": "json",
            "options": {"temperature": request.temperature},
        }
        if request.system:
            payload["system"] = request.system
        if request.max_tokens is not None:
            payload["options"]["num_predict"] = request.max_tokens

        try:
            response = self._client.post("/api/generate", json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama structured request failed: {exc}") from exc

        try:
            body = response.json()
            raw_content = body["response"]
        except (KeyError, Exception) as exc:
            raise ProviderError(f"Ollama structured response parsing failed: {exc}") from exc

        try:
            data = json.loads(raw_content)
        except json.JSONDecodeError as exc:
            raise ProviderError(
                f"Ollama returned non-JSON content for structured request: {exc}"
            ) from exc

        try:
            jsonschema.validate(instance=data, schema=request.output_schema)
        except jsonschema.ValidationError as exc:
            raise ProviderError(
                f"Ollama response did not match supplied schema: {exc.message}"
            ) from exc

        return StructuredGenerateResponse(
            data=data,
            model=body.get("model", request.model),
            raw_content=raw_content,
        )
