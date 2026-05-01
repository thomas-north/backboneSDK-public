from backbonesdk.core.providers.base import (
    GenerateRequest,
    GenerateResponse,
    ModelProvider,
    StructuredGenerateRequest,
    StructuredGenerateResponse,
)


class AnthropicCompatibleProvider(ModelProvider):
    """Stub — not implemented until a remote provider is required.

    capabilities() inherited from ModelProvider returns ProviderCapabilities() safely.
    """

    def health_check(self) -> bool:
        raise NotImplementedError("AnthropicCompatibleProvider not implemented in Milestone 1A")

    def generate(self, request: GenerateRequest) -> GenerateResponse:
        raise NotImplementedError("AnthropicCompatibleProvider not implemented in Milestone 1A")

    def generate_structured(
        self, request: StructuredGenerateRequest
    ) -> StructuredGenerateResponse:
        raise NotImplementedError("AnthropicCompatibleProvider not implemented in Milestone 1A")
