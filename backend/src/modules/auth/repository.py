"""
Auth Module — Repository
========================
"""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.auth.models import APIKey


class APIKeyRepository:
    """Data access for APIKey entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, api_key: APIKey) -> APIKey:
        self._session.add(api_key)
        await self._session.flush()
        return api_key

    async def get_by_id(self, key_id: UUID) -> APIKey | None:
        return await self._session.get(APIKey, key_id)

    async def get_by_hash(self, key_hash: str) -> APIKey | None:
        """
        Look up an API key by its hash — used for request authentication.

        This is the hot path. Called on every request.
        The unique index on key_hash makes this O(1).
        """
        result = await self._session.execute(
            select(APIKey).where(APIKey.key_hash == key_hash)
        )
        return result.scalar_one_or_none()

    async def list_by_project(self, project_id: UUID) -> list[APIKey]:
        result = await self._session.execute(
            select(APIKey)
            .where(APIKey.project_id == project_id)
            .order_by(APIKey.created_at.desc())
        )
        return list(result.scalars().all())

    async def revoke(self, key_id: UUID) -> None:
        """Soft-delete: mark key as inactive."""
        await self._session.execute(
            update(APIKey).where(APIKey.id == key_id).values(is_active=False)
        )

    async def update_last_used(self, key_id: UUID) -> None:
        """Update last_used_at timestamp — called on each authenticated request."""
        await self._session.execute(
            update(APIKey)
            .where(APIKey.id == key_id)
            .values(last_used_at=datetime.now(timezone.utc))
        )
