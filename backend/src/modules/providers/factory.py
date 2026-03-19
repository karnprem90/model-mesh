"""
Provider Module — Factory
==========================

WHY A FACTORY:
    The chat orchestrator needs to get a provider adapter by name.
    It says: "give me the adapter for 'openai'" and gets back an
    LLMProviderInterface instance.

    Without the factory, the orchestrator would need:
        if provider == "openai": adapter = OpenAIAdapter(...)
        elif provider == "anthropic": adapter = AnthropicAdapter(...)
        elif provider == "gemini": adapter = GeminiAdapter(...)

    With the factory:
        adapter = provider_factory.get("openai")

    Adding a new provider = one line in the factory. Zero changes elsewhere.

PATTERN:
    Factory Pattern — centralizes object creation, hides construction details.

LIFECYCLE:
    The factory creates adapters once and caches them (singleton per provider).
    Adapters are stateless — one instance handles all requests for that provider.
"""

from src.core.config import get_settings
from src.core.logging import get_logger
from src.modules.providers.base import LLMProviderInterface
from src.modules.providers.mock.adapter import MockProvider

logger = get_logger(__name__)


class ProviderFactory:
    """
    Factory for creating and caching LLM provider adapters.

    Usage:
        factory = ProviderFactory()
        adapter = factory.get("openai")  # Returns LLMProviderInterface
        adapter = factory.get("mock")    # Returns MockProvider
    """

    def __init__(self) -> None:
        self._providers: dict[str, LLMProviderInterface] = {}
        self._initialize_providers()

    def _initialize_providers(self) -> None:
        """Register all available providers."""
        settings = get_settings()

        # Mock provider is always available
        self._register(MockProvider())

        # Real providers are registered only if API keys are configured.
        # We import them lazily to avoid import errors if dependencies
        # aren't installed / configured yet. We'll add these in Phase 4:
        #
        # if settings.openai_api_key:
        #     from src.modules.providers.openai.adapter import OpenAIProvider
        #     self._register(OpenAIProvider(api_key=settings.openai_api_key))
        #
        # if settings.anthropic_api_key:
        #     from src.modules.providers.anthropic.adapter import AnthropicProvider
        #     self._register(AnthropicProvider(api_key=settings.anthropic_api_key))
        #
        # if settings.google_api_key:
        #     from src.modules.providers.gemini.adapter import GeminiProvider
        #     self._register(GeminiProvider(api_key=settings.google_api_key))

        logger.info(
            "providers_initialized",
            available=list(self._providers.keys()),
        )

    def _register(self, provider: LLMProviderInterface) -> None:
        """Register a provider adapter."""
        self._providers[provider.provider_name] = provider

    def get(self, provider_name: str) -> LLMProviderInterface:
        """
        Get a provider adapter by name.

        Raises KeyError if provider is not registered.
        """
        if provider_name not in self._providers:
            available = list(self._providers.keys())
            raise KeyError(
                f"Provider '{provider_name}' is not available. "
                f"Available providers: {available}"
            )
        return self._providers[provider_name]

    def list_available(self) -> list[str]:
        """List all registered provider names."""
        return list(self._providers.keys())

    def is_available(self, provider_name: str) -> bool:
        """Check if a provider is registered and available."""
        return provider_name in self._providers


# Global factory instance — initialized at import time
provider_factory = ProviderFactory()
