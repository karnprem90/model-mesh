"""
API Schemas — Chat
===================

WHY THIS EXISTS:
    The chat endpoint is the primary API surface of ModelMesh.
    These schemas define the request/response contract that clients use.

    We intentionally follow the OpenAI-compatible format because:
    1. Most LLM tools/SDKs already speak this format
    2. Drop-in replacement for direct OpenAI calls
    3. Familiar to developers
    4. Can be used with existing LangChain/LlamaIndex integrations

EXTENSIONS OVER OPENAI FORMAT:
    - routing_strategy: Choose how ModelMesh picks the model
    - fallback_models: Specify a fallback chain
    - cache_enabled: Control per-request caching
    - metadata: Attach custom metadata for tracking

    These extensions are optional — a standard OpenAI request works as-is.
"""

from pydantic import BaseModel, Field


# ── Request ──────────────────────────────────────────

class ChatMessageRequest(BaseModel):
    """A single message in the conversation."""

    role: str = Field(
        ..., description="Message role: system, user, or assistant",
        pattern=r"^(system|user|assistant)$",
    )
    content: str = Field(..., min_length=1, description="Message content")


class ChatCompletionRequest(BaseModel):
    """
    Unified chat completion request.

    Compatible with OpenAI's format, with ModelMesh extensions
    for routing and caching.

    Example:
        {
            "model": "smart-default",
            "messages": [
                {"role": "user", "content": "What is the capital of France?"}
            ],
            "temperature": 0.7,
            "routing_strategy": "quality"
        }
    """

    model: str = Field(
        ..., min_length=1,
        description="Model identifier: internal alias, provider/model_id, or model_id",
    )
    messages: list[ChatMessageRequest] = Field(
        ..., min_length=1,
        description="Conversation messages in chronological order",
    )

    # Standard params
    temperature: float = Field(default=1.0, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    stop: list[str] | None = None

    # ModelMesh extensions
    routing_strategy: str | None = Field(
        default=None,
        description="Routing strategy: explicit, cheapest, quality, fastest, fallback",
    )
    fallback_models: list[str] | None = Field(
        default=None,
        description="Ordered fallback model list (used with fallback strategy)",
    )
    cache_enabled: bool | None = Field(
        default=None,
        description="Override per-request cache behavior (None = use project default)",
    )
    metadata: dict | None = Field(
        default=None,
        description="Custom metadata attached to the request log",
    )


# ── Response ─────────────────────────────────────────

class ChatUsageResponse(BaseModel):
    """Token usage in the response."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


class ChatChoiceResponse(BaseModel):
    """A single choice/completion in the response."""

    index: int = 0
    message: ChatMessageRequest
    finish_reason: str | None = None


class ChatCompletionResponse(BaseModel):
    """
    Unified chat completion response.

    Mirrors OpenAI's response format for compatibility, with ModelMesh
    metadata extensions.

    Example:
        {
            "id": "chatcmpl-abc123",
            "model": "gpt-4o",
            "provider": "openai",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "Paris"}}],
            "usage": {"input_tokens": 14, "output_tokens": 1, "total_tokens": 15},
            "routing_strategy": "quality",
            "cache_hit": false,
            "latency_ms": 320
        }
    """

    id: str = Field(..., description="Unique request identifier")
    model: str = Field(..., description="The model that actually processed the request")
    provider: str = Field(..., description="The provider that handled the request")
    choices: list[ChatChoiceResponse]
    usage: ChatUsageResponse

    # ModelMesh metadata
    routing_strategy: str = ""
    cache_hit: bool = False
    latency_ms: int = 0
