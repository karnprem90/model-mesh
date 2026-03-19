"""
Chat Module — LLM Response Cache
==================================

WHY THIS EXISTS:
    Identical LLM requests (same model, same messages, same temperature)
    should return cached responses instead of making another API call.
    This saves:
    - Money (LLM calls cost real dollars)
    - Latency (cache lookup ~1ms vs LLM call ~500ms-5s)
    - Provider quota (fewer calls = less risk of rate limits)

HOW IT WORKS:
    1. Hash the request deterministically (model + messages + temperature + max_tokens)
    2. Check Redis for a cached response under that hash
    3. If hit → return cached response (skip provider call entirely)
    4. If miss → call provider, then store the response in Redis with TTL

WHY exact-hash and not semantic caching:
    Exact-hash is simple, predictable, and has zero false positives.
    Semantic caching (embedding similarity) is complex, needs a vector DB,
    and can return wrong results for subtly different prompts.

    For MVP, exact-hash covers the most common case: automated pipelines
    that send the exact same prompt repeatedly (batch processing, retries,
    identical user queries).

    We can add semantic caching later as a separate cache strategy.

CACHE KEY STRUCTURE:
    llm_cache:{sha256_of(model + messages + temperature + max_tokens)}

    Why include temperature: Different temperatures produce different outputs.
    Why NOT include top_p: Most users don't set it; including it would
    reduce cache hit rates. We can revisit this decision.
"""

import json
from typing import Any

from src.core.cache import cache_service
from src.core.config import get_settings
from src.core.logging import get_logger
from src.shared.utils import generate_cache_key

logger = get_logger(__name__)


class LLMResponseCache:
    """
    Caches LLM responses keyed by deterministic request hash.

    Used by the ChatOrchestrator between routing and provider call.
    """

    def _build_cache_data(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int | None,
    ) -> dict[str, Any]:
        """Build the hashable data dict from request parameters."""
        return {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

    def _make_key(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int | None,
    ) -> str:
        """Generate a deterministic cache key for the request."""
        data = self._build_cache_data(model, messages, temperature, max_tokens)
        return generate_cache_key("llm_cache", data)

    async def get(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int | None,
    ) -> dict[str, Any] | None:
        """
        Look up a cached response.

        Returns the cached response dict on hit, None on miss.
        Cache errors are swallowed — a failing cache should never block requests.
        """
        settings = get_settings()
        if not settings.cache_enabled:
            return None

        key = self._make_key(model, messages, temperature, max_tokens)
        cached = await cache_service.get(key)

        if cached:
            logger.info("llm_cache_hit", key=key[:30])
        else:
            logger.debug("llm_cache_miss", key=key[:30])

        return cached

    async def set(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int | None,
        response: dict[str, Any],
        ttl: int | None = None,
    ) -> None:
        """
        Store a response in the cache.

        Only cache successful responses (not errors).
        TTL defaults to the global cache_default_ttl_seconds.
        """
        settings = get_settings()
        if not settings.cache_enabled:
            return

        key = self._make_key(model, messages, temperature, max_tokens)
        await cache_service.set(key, response, ttl=ttl)
        logger.debug("llm_cache_stored", key=key[:30])


# Global instance
llm_cache = LLMResponseCache()
