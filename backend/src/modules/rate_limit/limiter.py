"""
Rate Limit Module — Redis Sliding Window
==========================================

WHY THIS EXISTS:
    Without rate limiting, a single client can:
    - Exhaust your LLM provider quota (and get YOU rate-limited)
    - Run up massive costs
    - Denial-of-service other clients

    Rate limiting protects both the platform and its users.

ALGORITHM: Sliding Window Counter (Redis)
    We use Redis INCR + EXPIRE for a simple sliding window:
    1. Build key: "ratelimit:{scope}:{window_id}" where window_id = timestamp // 60
    2. INCR the key (atomic — safe for concurrent requests)
    3. SET EXPIRE if this is the first request in the window
    4. If count > limit → reject with 429

    WHY sliding window and not token bucket:
    - Simpler to implement and reason about
    - Good enough for MVP (token bucket is better for bursty traffic)
    - Redis INCR is atomic — no race conditions
    - Easy to explain in interviews

    WHY Redis and not in-memory:
    - Works across multiple app instances (horizontal scaling)
    - Survives restarts
    - Atomic operations prevent race conditions

SCOPES:
    Rate limits can be scoped to:
    - API key (per-key limit)
    - Project (aggregate limit for all keys in a project)
    We track both — if either is exceeded, the request is rejected.
"""

from src.core.cache import redis_client
from src.core.config import get_settings
from src.core.errors import RateLimitExceededError
from src.core.logging import get_logger

logger = get_logger(__name__)


class RateLimiter:
    """
    Redis-based sliding window rate limiter.

    Checks request count per minute against configurable limits.
    """

    async def check_rate_limit(
        self,
        identifier: str,
        scope: str = "key",
        max_requests: int | None = None,
    ) -> dict:
        """
        Check if a request is within rate limits.

        Args:
            identifier: The API key ID or project ID
            scope: "key" or "project"
            max_requests: Override the default limit (None = use config)

        Returns:
            Dict with limit info: {remaining, limit, reset_at}

        Raises:
            RateLimitExceededError if limit is exceeded
        """
        settings = get_settings()
        limit = max_requests or settings.rate_limit_requests_per_minute

        import time
        window_id = int(time.time()) // 60  # 1-minute window
        cache_key = f"ratelimit:{scope}:{identifier}:{window_id}"

        try:
            client = redis_client.client
            # Atomic increment + conditional expire
            current = await client.incr(cache_key)
            if current == 1:
                # First request in this window — set expiry
                await client.expire(cache_key, 60)

            remaining = max(0, limit - current)

            if current > limit:
                logger.warning(
                    "rate_limit_exceeded",
                    identifier=identifier,
                    scope=scope,
                    current=current,
                    limit=limit,
                )
                raise RateLimitExceededError(
                    message=f"Rate limit exceeded: {current}/{limit} requests per minute",
                    details={
                        "limit": limit,
                        "current": current,
                        "scope": scope,
                        "retry_after_seconds": 60 - (int(time.time()) % 60),
                    },
                )

            return {
                "remaining": remaining,
                "limit": limit,
                "reset_at": (window_id + 1) * 60,
            }

        except RateLimitExceededError:
            raise
        except Exception as e:
            # Rate limit check failure should NOT block requests.
            # If Redis is down, let the request through and log the error.
            logger.error("rate_limit_check_failed", error=str(e), identifier=identifier)
            return {"remaining": limit, "limit": limit, "reset_at": 0}

    async def check_token_limit(
        self,
        identifier: str,
        token_count: int,
        scope: str = "key",
        max_tokens: int | None = None,
    ) -> dict:
        """
        Check if token usage is within rate limits.

        Called AFTER the response is received, to track cumulative token usage.
        If exceeded, future requests will be rejected.
        """
        settings = get_settings()
        limit = max_tokens or settings.rate_limit_tokens_per_minute

        import time
        window_id = int(time.time()) // 60
        cache_key = f"tokenlimit:{scope}:{identifier}:{window_id}"

        try:
            client = redis_client.client
            current = await client.incrby(cache_key, token_count)
            if current == token_count:
                await client.expire(cache_key, 60)

            remaining = max(0, limit - current)

            if current > limit:
                logger.warning(
                    "token_limit_exceeded",
                    identifier=identifier,
                    scope=scope,
                    current=current,
                    limit=limit,
                )

            return {
                "remaining": remaining,
                "limit": limit,
                "tokens_used": current,
            }

        except Exception as e:
            logger.error("token_limit_check_failed", error=str(e))
            return {"remaining": limit, "limit": limit, "tokens_used": 0}


# Global instance
rate_limiter = RateLimiter()
