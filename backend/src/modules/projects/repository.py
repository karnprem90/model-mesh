"""
Projects Module — Repository
=============================

WHY REPOSITORY PATTERN:
    The repository encapsulates ALL database queries for this module's entities.
    Services say "give me the project with this slug" — they don't know about
    SQLAlchemy sessions, queries, or filters.

    Benefits:
    - Services stay clean (no SQLAlchemy imports)
    - Easy to mock in tests (replace repo with in-memory dict)
    - Single place to optimize queries (add indexes, caching)
    - Database migration affects only the repository layer

HOW TO THINK ABOUT IT:
    Repository = "data access object with domain language".
    Instead of `session.query(Project).filter(...)`, you write
    `project_repo.get_by_slug("my-project")`.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.projects.models import Project, Workspace


class WorkspaceRepository:
    """Data access for Workspace entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, workspace: Workspace) -> Workspace:
        self._session.add(workspace)
        await self._session.flush()
        return workspace

    async def get_by_id(self, workspace_id: UUID) -> Workspace | None:
        return await self._session.get(Workspace, workspace_id)

    async def get_by_slug(self, slug: str) -> Workspace | None:
        result = await self._session.execute(
            select(Workspace).where(Workspace.slug == slug)
        )
        return result.scalar_one_or_none()

    async def list_all(self) -> list[Workspace]:
        result = await self._session.execute(
            select(Workspace).where(Workspace.is_active.is_(True)).order_by(Workspace.created_at)
        )
        return list(result.scalars().all())


class ProjectRepository:
    """Data access for Project entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, project: Project) -> Project:
        self._session.add(project)
        await self._session.flush()
        return project

    async def get_by_id(self, project_id: UUID) -> Project | None:
        return await self._session.get(Project, project_id)

    async def get_by_slug(self, slug: str, workspace_id: UUID) -> Project | None:
        result = await self._session.execute(
            select(Project).where(
                Project.slug == slug,
                Project.workspace_id == workspace_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_by_workspace(self, workspace_id: UUID) -> list[Project]:
        result = await self._session.execute(
            select(Project)
            .where(
                Project.workspace_id == workspace_id,
                Project.is_active.is_(True),
            )
            .order_by(Project.created_at)
        )
        return list(result.scalars().all())

    async def update(self, project: Project) -> Project:
        await self._session.flush()
        return project
