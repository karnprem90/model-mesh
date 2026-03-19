"""
Chat Module — Request Builder
===============================

WHY THIS EXISTS:
    Transforms our normalized ChatCompletionRequest into the provider's
    ChatRequest format. This is the bridge between the API layer
    (Pydantic schemas) and the provider layer (dataclasses).

    In Phase 4, this is a simple mapping. In later phases, it will handle:
    - Prompt template rendering (Phase 6)
    - Message truncation to fit context window
    - Image/file attachment formatting
"""

from src.api.v1.schemas.chat import ChatCompletionRequest
from src.modules.providers.base import ChatMessage, ChatRequest


def build_provider_request(
    api_request: ChatCompletionRequest,
    resolved_model_id: str,
) -> ChatRequest:
    """
    Transform an API ChatCompletionRequest into a provider ChatRequest.

    Args:
        api_request: The validated API request from the client
        resolved_model_id: The actual model ID after routing resolution

    Returns:
        A provider-agnostic ChatRequest ready for adapter.chat_completion()
    """
    return ChatRequest(
        model=resolved_model_id,
        messages=[
            ChatMessage(role=m.role, content=m.content)
            for m in api_request.messages
        ],
        temperature=api_request.temperature,
        max_tokens=api_request.max_tokens,
        top_p=api_request.top_p,
        stop=api_request.stop,
        metadata=api_request.metadata or {},
    )
