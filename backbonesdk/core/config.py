from pydantic import BaseModel, ConfigDict, Field


class OllamaConfig(BaseModel):
    base_url: str = "http://localhost:11434"
    model: str = "gemma4:26b"
    timeout: float = 60.0


class ProviderConfig(BaseModel):
    ollama: OllamaConfig = Field(default_factory=OllamaConfig)


class ModelConfig(BaseModel):
    """Configurable model names per phase role. No model strings hardcoded in router logic."""

    writer: str = "gemma4:26b"
    planner: str = "gemma4:26b"
    reviewer: str = "gemma4:e4b"
    verifier: str = "gemma4:e4b"
    compactor: str = "gemma4:e4b"


class RemoteFallbackConfig(BaseModel):
    """Placeholder config for a remote provider used when escalation fires.

    In Milestone 1A the remote path is never executed; this config slot
    exists so the escalation decision layer has a typed home for the
    fallback provider name rather than a bare string literal.

    In a future milestone, add credentials, endpoint_url, and capability
    flags here.
    """

    model_config = ConfigDict(frozen=True)

    name: str = "none"
    enabled: bool = False


class RoutingConfig(BaseModel):
    """Thresholds that drive deterministic routing decisions."""

    context_budget_tokens: int = 32_000
    escalation_verifier_failure_threshold: int = 2
    escalation_planner_confidence_threshold: float = 0.4
    model: ModelConfig = Field(default_factory=ModelConfig)
    remote_fallback: RemoteFallbackConfig = Field(default_factory=RemoteFallbackConfig)
