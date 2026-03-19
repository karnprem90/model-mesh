"""
API Key Routes
===============

Create, list, and revoke API keys for projects.
"""

from uuid import UUID

from fastapi import APIRouter, Depends

from src.api.v1.schemas.api_keys import (
    APIKeyCreatedResponse,
    APIKeyResponse,
    CreateAPIKeyRequest,
)
from src.api.v1.schemas.common import SuccessResponse
from src.core.database import get_db_session
from src.modules.auth.service import AuthService

router = APIRouter(prefix="/api-keys", tags=["API Keys"])


@router.post("", response_model=SuccessResponse)
async def create_api_key(
    body: CreateAPIKeyRequest,
    session=Depends(get_db_session),
):
    """
    Create a new API key.

    ⚠️ The plaintext key is returned ONLY in this response.
    Store it securely — it cannot be retrieved again.
    """
    service = AuthService(session)
    api_key, plaintext_key = await service.create_api_key(
        project_id=UUID(body.project_id),
        name=body.name,
    )
    return SuccessResponse(
        data=APIKeyCreatedResponse(
            id=str(api_key.id),
            project_id=str(api_key.project_id),
            name=api_key.name,
            key_prefix=api_key.key_prefix,
            key=plaintext_key,
            is_active=api_key.is_active,
            created_at=str(api_key.created_at),
        )
    )


@router.get("", response_model=SuccessResponse)
async def list_api_keys(project_id: UUID, session=Depends(get_db_session)):
    """List all API keys for a project. Plaintext keys are NOT returned."""
    service = AuthService(session)
    keys = await service.list_api_keys(project_id)
    return SuccessResponse(
        data=[
            APIKeyResponse(
                id=str(k.id),
                project_id=str(k.project_id),
                name=k.name,
                key_prefix=k.key_prefix,
                is_active=k.is_active,
                last_used_at=str(k.last_used_at) if k.last_used_at else None,
                expires_at=str(k.expires_at) if k.expires_at else None,
                created_at=str(k.created_at),
            )
            for k in keys
        ]
    )


@router.delete("/{key_id}", response_model=SuccessResponse)
async def revoke_api_key(key_id: UUID, session=Depends(get_db_session)):
    """Revoke an API key. This is a soft delete — the key becomes inactive."""
    service = AuthService(session)
    await service.revoke_api_key(key_id)
    return SuccessResponse(data={"revoked": True})
