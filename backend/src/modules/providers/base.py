"""
Provider Module — Abstract Base Interface
==========================================

WHY THIS EXISTS:
    This is the CONTRACT that every LLM provider adapter must implement.
    The chat orchestrator depends on THIS interface, not on OpenAI/Anthropic directly.

    This is the ADAPTER PATTERN in action:
    - The interface defines what we need from any provider
    - Each provider adapter translates between our interface and the provider's API
    - The orchestrator calls the interface, never the concrete adapter

WHAT EACH METHOD DOES:
    chat_completion()      → Send a chat request and get a response
    build_request_payload() → Transform our normalized format into provider-specific format
    normalize_response()   → Transform provider's response into our normalized format
    map_error()           → Translate provider-specific errors into our error hierarchy
    estimate_cost()       → Calculate cost based on token usage and model pricing

HOW TO ADD A NEW PROVIDER:
    1. Create a new folder: providers/newprovider/
    2. Create adapter.py implementing LLMProviderInterface
    3. Register it in the ProviderFactory
    4. That's it — routing, retry, tracking all work automatically

INTERVIEW TALKING POINT:
    "We used the Adapter pattern for provider integrations. Each provider
    implements a common interface, so the orchestrator is provider-agnostic.
    Adding a new provider is a single-class change — zero modifications to
    routing, retry, or tracking logic. This is the Open-Closed Principle
    in practice: open for extension (new providers), closed for modification
    (existing orchestration code)."
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ChatMessage:
    """A single message in a chat conversation."""

    role: str  # "system", "user", "assistant"
    content: str


@dataclass
class ChatRequest:
    """
    Normalized chat request — provider-agnostic.

    This is what the orchestrator passes to any provider adapter.
    The adapter transforms this into the provider's specific format.
    """

    model: str  # The provider-specific model ID (e.g., "gpt-4o")
    messages: list[ChatMessage]
    temperature: float = 1.0
    max_tokens: int | None = None
    top_p: float | None = None
    stop: list[str] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TokenUsage:
    """Token counts from a provider response."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


@dataclass
class ChatResponse:
    """
    Normalized chat response — provider-agnostic.

    Every provider adapter returns this exact shape.
    The orchestrator and client never see provider-specific response formats.
    """

    content: str
    model: str  # The model that actually processed the request
    provider: str
    finish_reason: str | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)
    raw_response: dict[str, Any] = field(default_factory=dict)
    latency_ms: int = 0


@dataclass
class ProviderErrorInfo:
    """Normalized error information from a provider."""

    is_retryable: bool
    status_code: int
    error_type: str  # "rate_limit", "server_error", "auth_error", "bad_request", "timeout"
    message: str
    raw_error: dict[str, Any] = field(default_factory=dict)


class LLMProviderInterface(ABC):
    """
    Abstract base class for all LLM provider adapters.

    Every provider (OpenAI, Anthropic, Gemini, Mock) MUST implement
    all methods defined here. This is the contract that the rest of
    the system depends on.
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Unique identifier for this provider (e.g., 'openai', 'anthropic')."""
        ...

    @abstractmethod
    async def chat_completion(self, request: ChatRequest) -> ChatResponse:
        """
        Execute a chat completion request.

        This is the main method. It should:
        1. Build the provider-specific payload (call build_request_payload)
        2. Make the HTTP call
        3. Normalize the response (call normalize_response)
        4. Return a ChatResponse

        Raises ProviderError on failure.
        """
        ...

    @abstractmethod
    def build_request_payload(self, request: ChatRequest) -> dict[str, Any]:
        """
        Transform a normalized ChatRequest into the provider's API format.

        OpenAI format:
            {"model": "gpt-4o", "messages": [...], "temperature": 0.7}

        Anthropic format:
            {"model": "claude-sonnet-4-20250514", "messages": [...], "max_tokens": 1024}
            (Anthropic REQUIRES max_tokens, OpenAI doesn't)

        Gemini format:
            {"contents": [...], "generationConfig": {"temperature": 0.7}}
            (Completely different structure)
        """
        ...

    @abstractmethod
    def normalize_response(self, raw_response: dict[str, Any]) -> ChatResponse:
        """
        Transform the provider's API response into our normalized ChatResponse.

        Each provider returns a different JSON shape. This method extracts
        the content, token usage, finish reason, and model from whatever
        shape the provider uses.
        """
        ...

    @abstractmethod
    def map_error(self, error: Exception, status_code: int | None = None) -> ProviderErrorInfo:
        """
        Translate a provider-specific error into our normalized error info.

        This tells the retry handler:
        - Is this retryable? (429 rate limit → yes, 400 bad request → no)
        - What category? (rate_limit, server_error, auth_error, etc.)
        """
        ...

    def estimate_cost(
        self,
        input_tokens: int,
        output_tokens: int,
        input_price_per_1k: float,
        output_price_per_1k: float,
    ) -> float:
        """
        Estimate the cost of a request based on token usage and pricing.

        Default implementation works for all providers (simple arithmetic).
        Override only if a provider has a different pricing model.
        """
        input_cost = (input_tokens / 1000) * input_price_per_1k
        output_cost = (output_tokens / 1000) * output_price_per_1k
        return round(input_cost + output_cost, 8)
