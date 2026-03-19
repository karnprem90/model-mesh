"""
Provider Module — Mock Adapter
===============================

WHY A MOCK PROVIDER:
    You need a provider that works without API keys, without internet,
    and returns predictable responses. This is essential for:
    1. Local development (don't burn API credits while coding)
    2. Testing (deterministic responses for assertions)
    3. CI/CD pipelines (no external dependencies)
    4. Demos (show the system working without real provider setup)

DESIGN:
    Implements the full LLMProviderInterface but returns canned responses.
    Simulates realistic behavior: token usage, latency, and even errors.
"""

import asyncio
import random
from typing import Any

from src.modules.providers.base import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    LLMProviderInterface,
    ProviderErrorInfo,
    TokenUsage,
)


class MockProvider(LLMProviderInterface):
    """
    Mock LLM provider for testing and development.

    Returns deterministic responses without making any HTTP calls.
    """

    @property
    def provider_name(self) -> str:
        return "mock"

    async def chat_completion(self, request: ChatRequest) -> ChatResponse:
        """Simulate a chat completion with artificial latency."""
        # Simulate realistic latency (50-200ms)
        latency_ms = random.randint(50, 200)
        await asyncio.sleep(latency_ms / 1000)

        # Generate a mock response based on the input
        last_message = request.messages[-1] if request.messages else ChatMessage(
            role="user", content=""
        )
        response_content = self._generate_response(last_message.content)

        # Simulate token usage
        input_tokens = sum(len(m.content.split()) * 2 for m in request.messages)
        output_tokens = len(response_content.split()) * 2

        return ChatResponse(
            content=response_content,
            model=request.model,
            provider=self.provider_name,
            finish_reason="stop",
            usage=TokenUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
            ),
            raw_response={"mock": True},
            latency_ms=latency_ms,
        )

    def build_request_payload(self, request: ChatRequest) -> dict[str, Any]:
        """Mock payload — just passes through."""
        return {
            "model": request.model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
        }

    def normalize_response(self, raw_response: dict[str, Any]) -> ChatResponse:
        """Mock normalization — identity transform."""
        return ChatResponse(
            content=raw_response.get("content", ""),
            model=raw_response.get("model", "mock-model"),
            provider=self.provider_name,
        )

    def map_error(self, error: Exception, status_code: int | None = None) -> ProviderErrorInfo:
        """Mock error mapping."""
        return ProviderErrorInfo(
            is_retryable=False,
            status_code=status_code or 500,
            error_type="mock_error",
            message=str(error),
        )

    def _generate_response(self, input_text: str) -> str:
        """Generate a mock response based on input."""
        responses = [
            "This is a mock response from ModelMesh's test provider. "
            "In production, this would be a real LLM response.",
            f"I received your message about: '{input_text[:50]}'. "
            "This is a simulated response for testing the gateway.",
            "Mock provider responding successfully. "
            "All gateway features (routing, retry, tracking) work the same "
            "whether this is a mock or real provider.",
        ]
        return random.choice(responses)
