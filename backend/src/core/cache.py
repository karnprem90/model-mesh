"""
ModelMesh Redis / Cache Module
==============================

WHY THIS EXISTS:
    Redis serves two purposes in ModelMesh:
    1. Response caching — avoid duplicate LLM calls (save money + latency)
    2. Rate limiting — track request counts per API key/project

    This module provides:
    - Redis connection management
    - A clean cache interface that can be swapped later (exact-hash → semantic)

WHY Redis and not in-memory caching:
    - Shared across multiple app instances (horizontal scaling)
    - Survives app restarts
    - Built-in TTL support (auto-expiry)
    - Atomic operations for rate limiting (INCR, EXPIRE)

    Alternative: Python dict / lru_cache — only works for single process,
    lost on restart, no TTL, no shared state.

DESIGN:
    The RedisClient wraps the connection.
    The CacheService provides get/set with serialization.
    These are separate because rate limiting also needs Redis but isn't "caching".
"""

import json
from typing import Any

import redis.asyncio as redis

from src.core.config import get_settings
from src.core.logging import get_logger

logger = get_logger(__name__)


class RedisClient:
    """
    Manages the Redis connection lifecycle.

    WHY a class and not a global variable:
        We need to control initialization (connect) and cleanup (close/disconnect).
        A class with init/close methods integrates cleanly with FastAPI's
        lifespan events (startup = connect, shutdown = disconnect).
    """

    def __init__(self) -> None:
        self._client: redis.Redis | None = None

    async def connect(self) -> None:
        """Initialize the Redis connection pool."""
        settings = get_settings()
        self._client = redis.from_url(
            settings.redis_url,
            decode_responses=True,  # Return strings instead of bytes
            max_connections=20,
        )
        # Verify connectivity
        try:
            await self._client.ping()
            logger.info("redis_connected", url=settings.redis_url)
        except redis.ConnectionError:
            logger.error("redis_connection_failed", url=settings.redis_url)
            raise

    async def disconnect(self) -> None:
        """Close the Redis connection pool."""
        if self._client:
            await self._client.close()
            logger.info("redis_disconnected")

    @property
    def client(self) -> redis.Redis:
        """Get the Redis client. Raises if not connected."""
        if self._client is None:
            raise RuntimeError("Redis client not initialized. Call connect() first.")
        return self._client


class CacheService:
    """
    Application-level cache using Redis.

    Provides typed get/set with JSON serialization and TTL.

    WHY a separate class from RedisClient:
        RedisClient = connection management (infrastructure concern)
        CacheService = caching logic (application concern)

        Rate limiting also uses RedisClient but has completely different logic.
        Keeping them separate follows Single Responsibility Principle.
    """

    def __init__(self, redis_client: RedisClient) -> None:
        self._redis = redis_client

    async def get(self, key: str) -> dict[str, Any] | None:
        """
        Get a cached value by key.

        Returns None on cache miss (not an error — cache misses are normal).
        """
        try:
            value = await self._redis.client.get(key)
            if value is None:
                return None
            return json.loads(value)
        except Exception:
            # Cache errors should NEVER break the request.
            # Log and treat as cache miss.
            logger.warning("cache_get_error", key=key, exc_info=True)
            return None

    async def set(self, key: str, value: dict[str, Any], ttl: int | None = None) -> None:
        """
        Store a value in cache with optional TTL (seconds).

        If TTL is None, uses the default from settings.
        """
        if ttl is None:
            ttl = get_settings().cache_default_ttl_seconds
        try:
            serialized = json.dumps(value, default=str)
            await self._redis.client.set(key, serialized, ex=ttl)
        except Exception:
            # Cache write failure is not critical — log and continue.
            logger.warning("cache_set_error", key=key, exc_info=True)

    async def delete(self, key: str) -> None:
        """Delete a cache entry."""
        try:
            await self._redis.client.delete(key)
        except Exception:
            logger.warning("cache_delete_error", key=key, exc_info=True)

    async def exists(self, key: str) -> bool:
        """Check if a key exists in cache."""
        try:
            return bool(await self._redis.client.exists(key))
        except Exception:
            return False


# Global instance — initialized during app startup
redis_client = RedisClient()
cache_service = CacheService(redis_client)
