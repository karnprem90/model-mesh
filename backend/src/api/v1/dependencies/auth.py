"""
Auth Dependency — API Key Authentication
=========================================

WHY THIS EXISTS:
    FastAPI dependencies are the mechanism for injecting shared logic
    into route handlers. This dependency:
    1. Extracts the API key from the Authorization header
    2. Validates it using AuthService
    3. Returns the APIKey record (which gives us project_id)

    Every protected route declares this as a dependency:
        async def my_route(api_key: APIKey = Depends(require_api_key)):
            # api_key.project_id is available here

HOW IT MAPS TO THE ARCHITECTURE:
    This is Step 1 ("AUTHENTICATE") in our 12-step request lifecycle.
    It runs BEFORE any business logic.
"""

from fastapi import Depends, Header

from src.core.database import get_db_session
from src.core.errors import AuthenticationError
from src.modules.auth.models import APIKey
from src.modules.auth.service import AuthService


async def require_api_key(
    authorization: str = Header(..., description="Bearer <api_key>"),
    session=Depends(get_db_session),
) -> APIKey:
    """
    FastAPI dependency that authenticates requests via API key.

    Expected header format: Authorization: Bearer mm_sk_abc123...

    Returns the APIKey record on success.
    Raises 401 AuthenticationError on failure.
    """
    if not authorization.startswith("Bearer "):
        raise AuthenticationError(
            message="Invalid authorization header format. Expected: Bearer <api_key>"
        )

    raw_key = authorization[7:]  # Strip "Bearer "

    if not raw_key:
        raise AuthenticationError(message="API key is required")

    auth_service = AuthService(session)
    return await auth_service.validate_api_key(raw_key)
