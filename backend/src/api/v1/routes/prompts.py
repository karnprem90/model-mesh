"""
Prompt Routes
==============

CRUD for prompt templates and versions, plus rendering.
"""

from uuid import UUID

from fastapi import APIRouter, Depends

from src.api.v1.schemas.common import SuccessResponse
from src.api.v1.schemas.prompts import (
    CreateTemplateRequest,
    CreateVersionRequest,
    RenderPromptRequest,
    TemplateResponse,
    VersionResponse,
)
from src.core.database import get_db_session
from src.modules.prompts.service import PromptService

router = APIRouter(prefix="/prompts", tags=["Prompts"])


def _template_to_response(t) -> TemplateResponse:
    return TemplateResponse(
        id=str(t.id), project_id=str(t.project_id), name=t.name, slug=t.slug,
        description=t.description, category=t.category, is_active=t.is_active,
        created_at=str(t.created_at), updated_at=str(t.updated_at),
    )


def _version_to_response(v) -> VersionResponse:
    return VersionResponse(
        id=str(v.id), template_id=str(v.template_id), version_number=v.version_number,
        content=v.content, variables=v.variables, is_published=v.is_published,
        change_notes=v.change_notes, created_at=str(v.created_at), updated_at=str(v.updated_at),
    )


@router.post("/templates", response_model=SuccessResponse)
async def create_template(body: CreateTemplateRequest, session=Depends(get_db_session)):
    service = PromptService(session)
    template = await service.create_template(
        project_id=UUID(body.project_id), name=body.name,
        slug=body.slug, description=body.description, category=body.category,
    )
    return SuccessResponse(data=_template_to_response(template))


@router.get("/templates", response_model=SuccessResponse)
async def list_templates(project_id: UUID, session=Depends(get_db_session)):
    service = PromptService(session)
    templates = await service.list_templates(project_id)
    return SuccessResponse(data=[_template_to_response(t) for t in templates])


@router.get("/templates/{template_id}", response_model=SuccessResponse)
async def get_template(template_id: UUID, session=Depends(get_db_session)):
    service = PromptService(session)
    template = await service.get_template(template_id)
    return SuccessResponse(data=_template_to_response(template))


@router.post("/versions", response_model=SuccessResponse)
async def create_version(body: CreateVersionRequest, session=Depends(get_db_session)):
    service = PromptService(session)
    version = await service.create_version(
        template_id=UUID(body.template_id), content=body.content,
        variables=body.variables, change_notes=body.change_notes,
        auto_publish=body.auto_publish,
    )
    return SuccessResponse(data=_version_to_response(version))


@router.get("/versions/{template_id}", response_model=SuccessResponse)
async def list_versions(template_id: UUID, session=Depends(get_db_session)):
    service = PromptService(session)
    versions = await service.list_versions(template_id)
    return SuccessResponse(data=[_version_to_response(v) for v in versions])


@router.post("/versions/{version_id}/publish", response_model=SuccessResponse)
async def publish_version(version_id: UUID, session=Depends(get_db_session)):
    service = PromptService(session)
    version = await service.publish_version(version_id)
    return SuccessResponse(data=_version_to_response(version))


@router.post("/render", response_model=SuccessResponse)
async def render_prompt(body: RenderPromptRequest, session=Depends(get_db_session)):
    """Render a prompt template with variables."""
    service = PromptService(session)
    rendered = await service.render(
        template_id=UUID(body.template_id),
        variables=body.variables,
        version_id=UUID(body.version_id) if body.version_id else None,
    )
    return SuccessResponse(data={"rendered": rendered})
