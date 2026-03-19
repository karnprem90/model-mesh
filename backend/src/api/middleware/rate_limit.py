"""
Rate Limit Middleware
=====================

WHY middleware instead of a route dependency:
    Rate limiting should run BEFORE any business logic — including request
    body parsing and database lookups. Middleware lets us reject
    early for maximum efficiency.

    However, for API-key-scoped limits we need the auth dependency to run
    first to identify the key. So we expose the rate limiter as BOTH:
    - A middleware for global/IP-based limits (Phase 5 MVP)
    - A dependency for per-key limits (called after auth in routes)

    This file implements the per-key dependency approach since our rate
    limits are scoped to authenticated API keys.
"""

from fastapi import Depends

from src.api.v1.dependencies.auth import require_api_key
from src.modules.auth.models import APIKey
from src.modules.rate_limit.limiter import rate_limiter


async def check_rate_limit(
    api_key: APIKey = Depends(require_api_key),
) -> APIKey:
    """
    FastAPI dependency that checks rate limits for the authenticated API key.

    Chain this after require_api_key in route dependencies:
        @router.post("/chat/completions")
        async def chat(api_key: APIKey = Depends(check_rate_limit)):
            ...

    This checks the per-key request limit. If exceeded, raises 429.
    If rate limit check fails (Redis down), the request proceeds (fail-open).
    """
    await rate_limiter.check_rate_limit(
        identifier=str(api_key.id),
        scope="key",
    )
    return api_key
