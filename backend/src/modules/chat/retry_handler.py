"""
Chat Module — Retry Handler
=============================

WHY THIS EXISTS:
    LLM provider calls fail. Rate limits, server errors, timeouts — they're
    frequent and expected. The retry handler decides:
    1. Should we retry this error? (rate limit = yes, bad request = no)
    2. How long to wait? (exponential backoff with jitter)
    3. How many times? (configurable max retries)

    When retries are exhausted, the orchestrator moves to the next
    fallback model in the chain.

EXPONENTIAL BACKOFF WITH JITTER:
    Wait time = base_delay * (2 ^ attempt) + random jitter
    Example: 1s → 2s → 4s → 8s (with ±20% jitter)

    WHY jitter: Without jitter, all clients that hit a rate limit at the same
    time retry at the exact same time → another rate limit. Jitter spreads
    retries across time, reducing convoy effects.

    WHY exponential: Linear retries hammer a recovering server. Exponential
    gives the server progressively more time to recover.
"""

import asyncio
import random
import time

from src.core.logging import get_logger
from src.modules.providers.base import (
    ChatRequest,
    ChatResponse,
    LLMProviderInterface,
    ProviderErrorInfo,
)

logger = get_logger(__name__)


class RetryHandler:
    """
    Handles retry logic with exponential backoff for provider calls.

    Does NOT handle fallback — that's the orchestrator's job.
    This class only retries the SAME provider + model.
    """

    def __init__(
        self,
        max_retries: int = 2,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        jitter_factor: float = 0.2,
    ) -> None:
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.jitter_factor = jitter_factor

    async def execute_with_retry(
        self,
        provider: LLMProviderInterface,
        request: ChatRequest,
    ) -> tuple[ChatResponse, int]:
        """
        Execute a provider call with retries.

        Returns: (response, retry_count)
        Raises: The last exception if all retries are exhausted.
        """
        last_exception: Exception | None = None
        retry_count = 0

        for attempt in range(self.max_retries + 1):
            try:
                start_time = time.time()
                response = await provider.chat_completion(request)
                # Measure total latency including retries
                response.latency_ms = int((time.time() - start_time) * 1000)
                return response, retry_count

            except Exception as e:
                last_exception = e
                error_info = provider.map_error(e)

                logger.warning(
                    "provider_call_failed",
                    provider=provider.provider_name,
                    model=request.model,
                    attempt=attempt + 1,
                    max_retries=self.max_retries,
                    error_type=error_info.error_type,
                    is_retryable=error_info.is_retryable,
                    message=error_info.message,
                )

                # Don't retry non-retryable errors (bad request, auth error)
                if not error_info.is_retryable:
                    raise

                # Don't retry if we've exhausted attempts
                if attempt >= self.max_retries:
                    break

                # Calculate backoff delay
                delay = self._calculate_delay(attempt)
                logger.info(
                    "retrying_provider_call",
                    provider=provider.provider_name,
                    model=request.model,
                    delay_seconds=round(delay, 2),
                    next_attempt=attempt + 2,
                )
                await asyncio.sleep(delay)
                retry_count += 1

        # All retries exhausted
        raise last_exception  # type: ignore[misc]

    def _calculate_delay(self, attempt: int) -> float:
        """
        Calculate delay for the given attempt number.

        Formula: min(base * 2^attempt + jitter, max_delay)
        """
        delay = self.base_delay * (2 ** attempt)
        # Add random jitter (±jitter_factor)
        jitter = delay * self.jitter_factor * (2 * random.random() - 1)
        delay = delay + jitter
        return min(delay, self.max_delay)
