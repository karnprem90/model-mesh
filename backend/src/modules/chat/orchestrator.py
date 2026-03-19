"""
Chat Module — Orchestrator
============================

WHY THIS EXISTS:
    The ChatOrchestrator is the HEART of ModelMesh. It coordinates the
    entire chat request lifecycle — the 12-step pipeline described in
    the architecture document.

    Every step in the pipeline is a focused component:
    - Auth → handled by FastAPI dependency (before we get here)
    - Rate limit → FastAPI dependency + post-response token tracking
    - Validation → Pydantic schema (before we get here)
    - Route resolution → RoutingEngine
    - Cache check → LLMResponseCache (before provider call)
    - Request building → RequestBuilder
    - Provider call → Provider adapter
    - Retry/fallback → RetryHandler + this orchestrator
    - Response normalization → ResponseNormalizer
    - Usage tracking → UsageService
    - Return → this orchestrator

    The orchestrator calls each component in sequence. If the provider
    call fails after retries, it moves to the next fallback model.

WHY NOT put this logic in the route handler:
    Route handlers should be thin — validate, call orchestrator, return response.
    If this logic lived in the route handler:
    - It would be a 200-line function
    - It couldn't be called from a CLI or worker
    - It would be impossible to test without HTTP
    - Adding streaming later would mean duplicating the logic

INTERVIEW TALKING POINT:
    "The ChatOrchestrator implements a pipeline pattern where each stage
    (routing, cache check, provider call, retry/fallback, tracking) is a
    separate, testable component. The orchestrator coordinates them but
    doesn't implement any stage's logic directly. This means we can add
    new stages (like semantic caching or content filtering) by inserting
    them into the pipeline without modifying existing stages."
"""

import time
import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.v1.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from src.core.logging import get_logger
from src.modules.chat.llm_cache import llm_cache
from src.modules.chat.request_builder import build_provider_request
from src.modules.chat.response_normalizer import normalize_to_api_response
from src.modules.chat.retry_handler import RetryHandler
from src.modules.model_registry.models import Model
from src.modules.model_registry.service import ModelRegistryService
from src.modules.providers.base import ChatResponse
from src.modules.providers.factory import provider_factory
from src.modules.rate_limit.limiter import rate_limiter
from src.modules.routing.engine import RoutingEngine
from src.modules.usage.service import UsageService

logger = get_logger(__name__)


class ChatOrchestrator:
    """
    Orchestrates the entire chat completion lifecycle.

    This is the main entry point that the route handler calls.
    It coordinates: routing → provider call → retry/fallback → tracking.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._routing_engine = RoutingEngine()
        self._retry_handler = RetryHandler(max_retries=2)
        self._usage_service = UsageService(session)
        self._model_service = ModelRegistryService(session)

    async def execute(
        self,
        request: ChatCompletionRequest,
        project_id: str,
        api_key_id: str,
    ) -> ChatCompletionResponse:
        """
        Execute a complete chat completion request.

        Steps:
        1. Generate unique request_id for tracing
        2. Resolve route (pick model + fallback chain)
        3. Check cache for existing response
        4. Try primary model with retries
        5. If primary fails, try each fallback in order
        6. Cache + track usage (success or failure)
        7. Return normalized response
        """
        request_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"
        start_time = time.time()

        logger.info(
            "chat_request_started",
            request_id=request_id,
            model=request.model,
            routing_strategy=request.routing_strategy,
            message_count=len(request.messages),
        )

        # ── Step 1: Resolve Route ────────────────────────────
        try:
            available_models = await self._model_service.list_models()
            route = await self._routing_engine.resolve(
                models=available_models,
                requested_model=request.model,
                strategy_name=request.routing_strategy,
                preferences={
                    "fallback_models": request.fallback_models or [],
                },
            )
        except Exception as e:
            # Route resolution failed — track as error and re-raise
            total_latency = int((time.time() - start_time) * 1000)
            await self._track_error(
                request_id=request_id,
                project_id=project_id,
                api_key_id=api_key_id,
                request=request,
                error=e,
                latency_ms=total_latency,
                routing_strategy=request.routing_strategy or "unknown",
            )
            raise

        # ── Step 2: Build model chain (primary + fallbacks) ──
        model_chain: list[Model] = [route.primary_model] + route.fallback_models
        routing_strategy = route.strategy_name

        # ── Step 3: Cache check ──────────────────────────────
        cache_hit = False
        if request.cache_enabled is not False:  # True or None (default)
            messages_as_dicts = [
                {"role": m.role, "content": m.content} for m in request.messages
            ]
            cached = await llm_cache.get(
                model=route.primary_model.model_id,
                messages=messages_as_dicts,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
            )
            if cached:
                cache_hit = True
                total_latency = int((time.time() - start_time) * 1000)
                logger.info(
                    "chat_request_cache_hit",
                    request_id=request_id,
                    latency_ms=total_latency,
                )
                # Return cached response directly
                cached["id"] = request_id
                cached["cache_hit"] = True
                cached["latency_ms"] = total_latency
                return ChatCompletionResponse(**cached)

        # ── Step 4: Try each model in the chain ──────────────
        last_exception: Exception | None = None
        total_retry_count = 0
        fallback_count = 0

        for i, target_model in enumerate(model_chain):
            try:
                # Get the provider adapter
                adapter = provider_factory.get(target_model.provider)

                # Build provider-specific request
                provider_request = build_provider_request(
                    api_request=request,
                    resolved_model_id=target_model.model_id,
                )

                logger.info(
                    "trying_model",
                    request_id=request_id,
                    provider=target_model.provider,
                    model=target_model.model_id,
                    is_fallback=i > 0,
                    fallback_index=i,
                )

                # Execute with retry
                response, retry_count = await self._retry_handler.execute_with_retry(
                    provider=adapter,
                    request=provider_request,
                )
                total_retry_count += retry_count

                # ── Step 4: Success — track usage ────────────
                total_latency = int((time.time() - start_time) * 1000)
                response.latency_ms = total_latency

                await self._track_success(
                    request_id=request_id,
                    project_id=project_id,
                    api_key_id=api_key_id,
                    request=request,
                    response=response,
                    target_model=target_model,
                    routing_strategy=routing_strategy,
                    retry_count=total_retry_count,
                    fallback_count=fallback_count,
                )

                # ── Step 5: Cache the response ───────────────
                api_response = normalize_to_api_response(
                    provider_response=response,
                    routing_strategy=routing_strategy,
                    cache_hit=False,
                    request_id=request_id,
                )

                if request.cache_enabled is not False:
                    try:
                        messages_as_dicts = [
                            {"role": m.role, "content": m.content}
                            for m in request.messages
                        ]
                        await llm_cache.set(
                            model=target_model.model_id,
                            messages=messages_as_dicts,
                            temperature=request.temperature,
                            max_tokens=request.max_tokens,
                            response=api_response.model_dump(),
                        )
                    except Exception as cache_err:
                        logger.warning("cache_store_failed", error=str(cache_err))

                # ── Step 6: Track token usage for rate limiting ─
                try:
                    await rate_limiter.check_token_limit(
                        identifier=api_key_id,
                        token_count=response.usage.total_tokens,
                        scope="key",
                    )
                except Exception:
                    pass  # Token tracking is best-effort

                logger.info(
                    "chat_request_completed",
                    request_id=request_id,
                    provider=target_model.provider,
                    model=target_model.model_id,
                    latency_ms=total_latency,
                    input_tokens=response.usage.input_tokens,
                    output_tokens=response.usage.output_tokens,
                    retry_count=total_retry_count,
                    fallback_count=fallback_count,
                )

                return api_response

            except Exception as e:
                last_exception = e
                fallback_count = i + 1 if i > 0 else 0

                logger.warning(
                    "model_failed",
                    request_id=request_id,
                    provider=target_model.provider,
                    model=target_model.model_id,
                    error=str(e),
                    remaining_fallbacks=len(model_chain) - i - 1,
                )

                # If there are more models in the chain, continue
                if i < len(model_chain) - 1:
                    continue

                # All models exhausted — track failure and re-raise
                total_latency = int((time.time() - start_time) * 1000)
                await self._track_error(
                    request_id=request_id,
                    project_id=project_id,
                    api_key_id=api_key_id,
                    request=request,
                    error=e,
                    latency_ms=total_latency,
                    routing_strategy=routing_strategy,
                    retry_count=total_retry_count,
                    fallback_count=fallback_count,
                )
                raise

        # Should never reach here, but just in case
        raise last_exception  # type: ignore[misc]

    # ── Usage Tracking Helpers ────────────────────────────────

    async def _track_success(
        self,
        request_id: str,
        project_id: str,
        api_key_id: str,
        request: ChatCompletionRequest,
        response: ChatResponse,
        target_model: Model,
        routing_strategy: str,
        retry_count: int,
        fallback_count: int,
    ) -> None:
        """Log a successful request to the usage table."""
        cost = UsageService.calculate_cost(
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            input_price_per_1k=target_model.input_price_per_1k,
            output_price_per_1k=target_model.output_price_per_1k,
        )

        try:
            await self._usage_service.log_request(
                project_id=project_id,
                api_key_id=api_key_id,
                request_id=request_id,
                provider=target_model.provider,
                model=request.model,
                resolved_model=f"{target_model.provider}/{target_model.model_id}",
                routing_strategy=routing_strategy,
                status="success",
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                estimated_cost=cost,
                latency_ms=response.latency_ms,
                cache_hit=False,
                retry_count=retry_count,
                fallback_count=fallback_count,
                request_metadata=request.metadata,
            )
        except Exception as e:
            # Usage tracking should NEVER block the response
            logger.error("usage_tracking_failed", error=str(e), request_id=request_id)

    async def _track_error(
        self,
        request_id: str,
        project_id: str,
        api_key_id: str,
        request: ChatCompletionRequest,
        error: Exception,
        latency_ms: int,
        routing_strategy: str,
        retry_count: int = 0,
        fallback_count: int = 0,
    ) -> None:
        """Log a failed request to the usage table."""
        try:
            await self._usage_service.log_request(
                project_id=project_id,
                api_key_id=api_key_id,
                request_id=request_id,
                provider="unknown",
                model=request.model,
                resolved_model="none",
                routing_strategy=routing_strategy,
                status="error",
                latency_ms=latency_ms,
                retry_count=retry_count,
                fallback_count=fallback_count,
                error_message=str(error),
                error_type=type(error).__name__,
                request_metadata=request.metadata,
            )
        except Exception as e:
            logger.error("usage_tracking_failed", error=str(e), request_id=request_id)
