"""
API Schemas — Projects
=======================
"""

from pydantic import BaseModel, Field


# ── Request Schemas ──────────────────────────────────

class CreateWorkspaceRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=255, pattern=r"^[a-z0-9][a-z0-9-]*$")


class CreateProjectRequest(BaseModel):
    workspace_id: str = Field(..., description="UUID of the parent workspace")
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=255, pattern=r"^[a-z0-9][a-z0-9-]*$")
    description: str | None = None


class UpdateProjectRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    is_active: bool | None = None


# ── Response Schemas ─────────────────────────────────

class WorkspaceResponse(BaseModel):
    id: str
    name: str
    slug: str
    is_active: bool
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


class ProjectResponse(BaseModel):
    id: str
    workspace_id: str
    name: str
    slug: str
    description: str | None
    is_active: bool
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}
