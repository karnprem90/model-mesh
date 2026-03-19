"""
API Schemas — Prompts
======================
"""

from pydantic import BaseModel, Field


# ── Request Schemas ──────────────────────────────────

class CreateTemplateRequest(BaseModel):
    project_id: str
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=255, pattern=r"^[a-z0-9][a-z0-9-]*$")
    description: str | None = None
    category: str = Field(default="general", pattern=r"^(system|user|general)$")


class CreateVersionRequest(BaseModel):
    template_id: str
    content: str = Field(..., min_length=1)
    variables: dict | None = None
    change_notes: str | None = None
    auto_publish: bool = False


class RenderPromptRequest(BaseModel):
    template_id: str
    variables: dict[str, str] | None = None
    version_id: str | None = None


# ── Response Schemas ─────────────────────────────────

class TemplateResponse(BaseModel):
    id: str
    project_id: str
    name: str
    slug: str
    description: str | None
    category: str
    is_active: bool
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


class VersionResponse(BaseModel):
    id: str
    template_id: str
    version_number: int
    content: str
    variables: dict | None
    is_published: bool
    change_notes: str | None
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}
