"""
API Schemas — API Keys
=======================
"""

from pydantic import BaseModel, Field


class CreateAPIKeyRequest(BaseModel):
    project_id: str = Field(..., description="UUID of the project")
    name: str = Field(..., min_length=1, max_length=255)


class APIKeyResponse(BaseModel):
    """Response for API key listing (no plaintext key)."""

    id: str
    project_id: str
    name: str
    key_prefix: str
    is_active: bool
    last_used_at: str | None
    expires_at: str | None
    created_at: str

    model_config = {"from_attributes": True}


class APIKeyCreatedResponse(BaseModel):
    """Response for API key creation (includes plaintext key ONCE)."""

    id: str
    project_id: str
    name: str
    key_prefix: str
    key: str  # ← Plaintext key, shown only at creation time
    is_active: bool
    created_at: str

    model_config = {"from_attributes": True}
