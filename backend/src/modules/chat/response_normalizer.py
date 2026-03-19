"""
Chat Module — Response Normalizer
===================================

WHY THIS EXISTS:
    Each provider returns a different JSON shape. The response normalizer
    transforms any provider's ChatResponse into the unified API response
    format that clients always receive.

    This ensures clients write ONE parser, regardless of which provider
    actually handled the request.

    Without this, every client would need:
        if provider == "openai": parse_openai_response(...)
        elif provider == "anthropic": parse_anthropic_response(...)
    
    With this, every client just parses ChatCompletionResponse.
"""

import uuid

from src.api.v1.schemas.chat import (
    ChatChoiceResponse,
    ChatCompletionResponse,
    ChatMessageRequest,
    ChatUsageResponse,
)
from src.modules.providers.base import ChatResponse


def normalize_to_api_response(
    provider_response: ChatResponse,
    routing_strategy: str = "",
    cache_hit: bool = False,
    request_id: str | None = None,
) -> ChatCompletionResponse:
    """
    Transform a provider's ChatResponse into our API response format.

    This is the last transformation before the response leaves ModelMesh.
    """
    return ChatCompletionResponse(
        id=request_id or f"chatcmpl-{uuid.uuid4().hex[:12]}",
        model=provider_response.model,
        provider=provider_response.provider,
        choices=[
            ChatChoiceResponse(
                index=0,
                message=ChatMessageRequest(
                    role="assistant",
                    content=provider_response.content,
                ),
                finish_reason=provider_response.finish_reason,
            )
        ],
        usage=ChatUsageResponse(
            input_tokens=provider_response.usage.input_tokens,
            output_tokens=provider_response.usage.output_tokens,
            total_tokens=provider_response.usage.total_tokens,
        ),
        routing_strategy=routing_strategy,
        cache_hit=cache_hit,
        latency_ms=provider_response.latency_ms,
    )
