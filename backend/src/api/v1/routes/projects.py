"""
Project Routes
===============

CRUD endpoints for workspaces and projects.
These are admin/management APIs — used by the dashboard, not by LLM clients.
"""

from uuid import UUID

from fastapi import APIRouter, Depends

from src.api.v1.schemas.common import SuccessResponse
from src.api.v1.schemas.projects import (
    CreateProjectRequest,
    CreateWorkspaceRequest,
    ProjectResponse,
    UpdateProjectRequest,
    WorkspaceResponse,
)
from src.core.database import get_db_session
from src.modules.projects.service import ProjectService, WorkspaceService

router = APIRouter(prefix="/projects", tags=["Projects"])
workspace_router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


# ── Workspace Endpoints ─────────────────────────────

@workspace_router.post("", response_model=SuccessResponse)
async def create_workspace(
    body: CreateWorkspaceRequest,
    session=Depends(get_db_session),
):
    service = WorkspaceService(session)
    workspace = await service.create_workspace(name=body.name, slug=body.slug)
    return SuccessResponse(
        data=WorkspaceResponse(
            id=str(workspace.id),
            name=workspace.name,
            slug=workspace.slug,
            is_active=workspace.is_active,
            created_at=str(workspace.created_at),
            updated_at=str(workspace.updated_at),
        )
    )


@workspace_router.get("", response_model=SuccessResponse)
async def list_workspaces(session=Depends(get_db_session)):
    service = WorkspaceService(session)
    workspaces = await service.list_workspaces()
    return SuccessResponse(
        data=[
            WorkspaceResponse(
                id=str(w.id),
                name=w.name,
                slug=w.slug,
                is_active=w.is_active,
                created_at=str(w.created_at),
                updated_at=str(w.updated_at),
            )
            for w in workspaces
        ]
    )


@workspace_router.get("/{workspace_id}", response_model=SuccessResponse)
async def get_workspace(workspace_id: UUID, session=Depends(get_db_session)):
    service = WorkspaceService(session)
    workspace = await service.get_workspace(workspace_id)
    return SuccessResponse(
        data=WorkspaceResponse(
            id=str(workspace.id),
            name=workspace.name,
            slug=workspace.slug,
            is_active=workspace.is_active,
            created_at=str(workspace.created_at),
            updated_at=str(workspace.updated_at),
        )
    )


# ── Project Endpoints ────────────────────────────────

@router.post("", response_model=SuccessResponse)
async def create_project(
    body: CreateProjectRequest,
    session=Depends(get_db_session),
):
    service = ProjectService(session)
    project = await service.create_project(
        workspace_id=UUID(body.workspace_id),
        name=body.name,
        slug=body.slug,
        description=body.description,
    )
    return SuccessResponse(
        data=ProjectResponse(
            id=str(project.id),
            workspace_id=str(project.workspace_id),
            name=project.name,
            slug=project.slug,
            description=project.description,
            is_active=project.is_active,
            created_at=str(project.created_at),
            updated_at=str(project.updated_at),
        )
    )


@router.get("", response_model=SuccessResponse)
async def list_projects(workspace_id: UUID, session=Depends(get_db_session)):
    service = ProjectService(session)
    projects = await service.list_projects(workspace_id)
    return SuccessResponse(
        data=[
            ProjectResponse(
                id=str(p.id),
                workspace_id=str(p.workspace_id),
                name=p.name,
                slug=p.slug,
                description=p.description,
                is_active=p.is_active,
                created_at=str(p.created_at),
                updated_at=str(p.updated_at),
            )
            for p in projects
        ]
    )


@router.get("/{project_id}", response_model=SuccessResponse)
async def get_project(project_id: UUID, session=Depends(get_db_session)):
    service = ProjectService(session)
    project = await service.get_project(project_id)
    return SuccessResponse(
        data=ProjectResponse(
            id=str(project.id),
            workspace_id=str(project.workspace_id),
            name=project.name,
            slug=project.slug,
            description=project.description,
            is_active=project.is_active,
            created_at=str(project.created_at),
            updated_at=str(project.updated_at),
        )
    )


@router.patch("/{project_id}", response_model=SuccessResponse)
async def update_project(
    project_id: UUID,
    body: UpdateProjectRequest,
    session=Depends(get_db_session),
):
    service = ProjectService(session)
    project = await service.update_project(
        project_id=project_id,
        name=body.name,
        description=body.description,
        is_active=body.is_active,
    )
    return SuccessResponse(
        data=ProjectResponse(
            id=str(project.id),
            workspace_id=str(project.workspace_id),
            name=project.name,
            slug=project.slug,
            description=project.description,
            is_active=project.is_active,
            created_at=str(project.created_at),
            updated_at=str(project.updated_at),
        )
    )
