import json
from unittest.mock import MagicMock, patch

import pytest

from backbonesdk.core.config import OllamaConfig
from backbonesdk.core.providers import (
    GenerateRequest,
    OllamaProvider,
    ProviderCapabilities,
    ProviderError,
    StructuredGenerateRequest,
)
from backbonesdk.core.providers.anthropic_compat import AnthropicCompatibleProvider
from backbonesdk.core.providers.openai_compat import OpenAICompatibleProvider


def _mock_response(body: dict, status_code: int = 200) -> MagicMock:
    mock = MagicMock()
    mock.status_code = status_code
    mock.json.return_value = body
    mock.raise_for_status = MagicMock()
    if status_code >= 400:
        import httpx
        mock.raise_for_status.side_effect = httpx.HTTPStatusError(
            "error", request=MagicMock(), response=mock
        )
    return mock


# --- generate() ---

def test_generate_returns_content():
    provider = OllamaProvider(OllamaConfig())
    response_body = {
        "response": "Hello, world!",
        "model": "qwen2.5-coder:7b",
        "prompt_eval_count": 5,
        "eval_count": 12,
    }
    with patch.object(provider._client, "post", return_value=_mock_response(response_body)):
        result = provider.generate(
            GenerateRequest(model="qwen2.5-coder:7b", prompt="Say hello.")
        )
    assert result.content == "Hello, world!"
    assert result.model == "qwen2.5-coder:7b"
    assert result.prompt_tokens == 5
    assert result.completion_tokens == 12


def test_generate_surfaces_http_error():
    provider = OllamaProvider(OllamaConfig())
    import httpx
    with patch.object(
        provider._client, "post", side_effect=httpx.ConnectError("refused")
    ):
        with pytest.raises(ProviderError, match="Ollama request failed"):
            provider.generate(GenerateRequest(model="m", prompt="hi"))


# --- generate_structured() ---

def test_generate_structured_valid_schema():
    provider = OllamaProvider(OllamaConfig())
    data = {"name": "Alice", "age": 30}
    response_body = {
        "response": json.dumps(data),
        "model": "qwen2.5-coder:7b",
    }
    schema = {
        "type": "object",
        "properties": {"name": {"type": "string"}, "age": {"type": "integer"}},
        "required": ["name", "age"],
    }
    with patch.object(provider._client, "post", return_value=_mock_response(response_body)):
        result = provider.generate_structured(
            StructuredGenerateRequest(model="qwen2.5-coder:7b", prompt="Return JSON.", output_schema=schema)
        )
    assert result.data == data
    assert result.raw_content == json.dumps(data)


def test_generate_structured_schema_mismatch_raises():
    provider = OllamaProvider(OllamaConfig())
    data = {"name": "Alice"}  # missing required 'age'
    response_body = {"response": json.dumps(data), "model": "qwen2.5-coder:7b"}
    schema = {
        "type": "object",
        "properties": {"name": {"type": "string"}, "age": {"type": "integer"}},
        "required": ["name", "age"],
    }
    with patch.object(provider._client, "post", return_value=_mock_response(response_body)):
        with pytest.raises(ProviderError, match="did not match supplied schema"):
            provider.generate_structured(
                StructuredGenerateRequest(model="m", prompt="p", output_schema=schema)
            )


def test_generate_structured_non_json_raises():
    provider = OllamaProvider(OllamaConfig())
    response_body = {"response": "not json at all", "model": "m"}
    schema = {"type": "object"}
    with patch.object(provider._client, "post", return_value=_mock_response(response_body)):
        with pytest.raises(ProviderError, match="non-JSON content"):
            provider.generate_structured(
                StructuredGenerateRequest(model="m", prompt="p", output_schema=schema)
            )


# --- health_check() ---

def test_health_check_true_when_reachable():
    provider = OllamaProvider(OllamaConfig())
    with patch.object(provider._client, "get", return_value=_mock_response({"models": []})):
        assert provider.health_check() is True


def test_health_check_false_when_unreachable():
    provider = OllamaProvider(OllamaConfig())
    import httpx
    with patch.object(provider._client, "get", side_effect=httpx.ConnectError("refused")):
        assert provider.health_check() is False


# --- capabilities ---

def test_ollama_capabilities():
    caps = OllamaProvider(OllamaConfig()).capabilities()
    assert isinstance(caps, ProviderCapabilities)
    assert caps.supports_structured is True


def test_stub_openai_capabilities_safe():
    # Must not raise — stubs inherit default capabilities() from ModelProvider.
    caps = OpenAICompatibleProvider().capabilities()
    assert isinstance(caps, ProviderCapabilities)
    assert caps.supports_structured is False


def test_stub_anthropic_capabilities_safe():
    caps = AnthropicCompatibleProvider().capabilities()
    assert isinstance(caps, ProviderCapabilities)
    assert caps.supports_structured is False


# --- malformed response body ---

def test_generate_missing_response_field_raises():
    provider = OllamaProvider(OllamaConfig())
    # Body has no "response" key — should surface as ProviderError, not KeyError.
    with patch.object(provider._client, "post", return_value=_mock_response({"model": "m"})):
        with pytest.raises(ProviderError, match="parsing failed"):
            provider.generate(GenerateRequest(model="m", prompt="hi"))


def test_generate_structured_missing_response_field_raises():
    provider = OllamaProvider(OllamaConfig())
    schema = {"type": "object"}
    with patch.object(provider._client, "post", return_value=_mock_response({"model": "m"})):
        with pytest.raises(ProviderError, match="parsing failed"):
            provider.generate_structured(
                StructuredGenerateRequest(model="m", prompt="p", output_schema=schema)
            )


# --- config ---

def test_custom_config():
    cfg = OllamaConfig(base_url="http://custom:11434", model="llama3", timeout=30.0)
    assert cfg.model == "llama3"
    assert cfg.timeout == 30.0
