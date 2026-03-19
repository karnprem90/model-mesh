"""
Auth Module — Service Layer
============================

WHAT THIS DOES:
    1. Create API keys (generate, hash, store — return plaintext ONCE)
    2. Validate API keys (hash the incoming key, look up the hash)
    3. Revoke API keys (soft delete)
    4. List API keys for a project

THE AUTHENTICATION FLOW:
    Client sends: Authorization: Bearer mm_sk_a1b2c3d4...
    1. Extract the key from the header
    2. Hash it with SHA-256
    3. Look up the hash in the database
    4. If found + active + not expired → authenticated
    5. Return the APIKey object (which gives us project_id)

WHY hash-then-lookup and not compare-all:
    Hashing first means we do a single indexed DB lookup O(1).
    If we stored plaintext and compared, we'd load ALL keys O(n).
"""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import AuthenticationError, NotFoundError
from src.core.security import generate_api_key, get_key_prefix, hash_api_key
from src.modules.auth.models import APIKey
from src.modules.auth.repository import APIKeyRepository


class AuthService:
    """API key authentication and management."""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = APIKeyRepository(session)

    async def create_api_key(self, project_id: UUID, name: str) -> tuple[APIKey, str]:
        """
        Create a new API key.

        Returns: (api_key_record, plaintext_key)

        IMPORTANT: The plaintext key is returned ONLY here.
        After this call, only the hash is stored. If the user loses
        the key, they must create a new one (like GitHub tokens).
        """
        plaintext_key = generate_api_key()
        key_hash = hash_api_key(plaintext_key)
        key_prefix = get_key_prefix(plaintext_key)

        api_key = APIKey(
            project_id=project_id,
            name=name,
            key_hash=key_hash,
            key_prefix=key_prefix,
        )
        created = await self._repo.create(api_key)
        return created, plaintext_key

    async def validate_api_key(self, raw_key: str) -> APIKey:
        """
        Validate an API key and return the corresponding record.

        This is the HOT PATH — called on every authenticated request.

        Raises AuthenticationError if:
        - Key not found in database
        - Key is revoked (is_active=False)
        - Key is expired
        """
        key_hash = hash_api_key(raw_key)
        api_key = await self._repo.get_by_hash(key_hash)

        if not api_key:
            raise AuthenticationError(message="Invalid API key")

        if not api_key.is_active:
            raise AuthenticationError(message="API key has been revoked")

        if api_key.expires_at and api_key.expires_at < datetime.now(timezone.utc):
            raise AuthenticationError(message="API key has expired")

        # Update last used timestamp (fire-and-forget, non-critical)
        await self._repo.update_last_used(api_key.id)

        return api_key

    async def list_api_keys(self, project_id: UUID) -> list[APIKey]:
        """List all API keys for a project."""
        return await self._repo.list_by_project(project_id)

    async def revoke_api_key(self, key_id: UUID) -> None:
        """Revoke (soft-delete) an API key."""
        api_key = await self._repo.get_by_id(key_id)
        if not api_key:
            raise NotFoundError(message="API key not found")
        await self._repo.revoke(key_id)
