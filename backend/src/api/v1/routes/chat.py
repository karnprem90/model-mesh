"""
Chat Routes
============

THE main endpoint of ModelMesh — POST /api/v1/chat/completions.

This is the route that clients call. It's intentionally thin:
1. Authenticate (via dependency)
2. Validate (via Pydantic schema — automatic)
3. Delegate to ChatOrchestrator
4. Return the result

All business logic lives in the orchestrator, not here.
"""

from fastapi import APIRouter, Depends

from src.api.middleware.rate_limit import check_rate_limit
from src.api.v1.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from src.core.database import get_db_session
from src.modules.auth.models import APIKey
from src.modules.chat.orchestrator import ChatOrchestrator

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("/completions", response_model=ChatCompletionResponse)
async def chat_completion(
    body: ChatCompletionRequest,
    api_key: APIKey = Depends(check_rate_limit),
    session=Depends(get_db_session),
):
    """
    Unified chat completion endpoint.

    Send a chat request through ModelMesh. The gateway will:
    1. Authenticate via API key
    2. Check rate limits (requests/minute per key)
    3. Resolve the model (via alias, provider/model_id, or routing strategy)
    4. Check cache for existing response
    5. Call the appropriate LLM provider
    6. Retry on transient failures with exponential backoff
    7. Fall back to alternative models if configured
    8. Cache the response + track usage (tokens, cost, latency)
    9. Return a normalized response

    Compatible with OpenAI's chat completion format.
    """
    orchestrator = ChatOrchestrator(session)
    return await orchestrator.execute(
        request=body,
        project_id=str(api_key.project_id),
        api_key_id=str(api_key.id),
    )
