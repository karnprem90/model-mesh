"""
Projects Module — Service Layer
================================

WHY A SERVICE LAYER:
    The service layer orchestrates business logic that spans multiple concerns:
    - Validate inputs (slug uniqueness, workspace existence)
    - Apply business rules (defaults, naming conventions)
    - Coordinate with repository (persistence)
    - Raise domain errors (ConflictError, NotFoundError)

    Routes call services. Services call repositories.
    Routes NEVER call repositories directly — that would skip business rules.

WHAT WOULD BREAK WITHOUT THIS:
    If routes call the repository directly:
    - Slug uniqueness check would be forgotten in some endpoints
    - Default workspace creation would be scattered
    - Error handling would be inconsistent
    - Testing would require HTTP calls instead of unit tests
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import ConflictError, NotFoundError
from src.modules.projects.models import Project, Workspace
from src.modules.projects.repository import ProjectRepository, WorkspaceRepository


class WorkspaceService:
    """Business logic for workspace management."""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = WorkspaceRepository(session)

    async def create_workspace(self, name: str, slug: str) -> Workspace:
        """Create a new workspace. Raises ConflictError if slug exists."""
        existing = await self._repo.get_by_slug(slug)
        if existing:
            raise ConflictError(
                message=f"Workspace with slug '{slug}' already exists",
                details={"slug": slug},
            )

        workspace = Workspace(name=name, slug=slug)
        return await self._repo.create(workspace)

    async def get_workspace(self, workspace_id: UUID) -> Workspace:
        """Get workspace by ID. Raises NotFoundError if not found."""
        workspace = await self._repo.get_by_id(workspace_id)
        if not workspace:
            raise NotFoundError(message="Workspace not found")
        return workspace

    async def list_workspaces(self) -> list[Workspace]:
        """List all active workspaces."""
        return await self._repo.list_all()

    async def get_or_create_default(self) -> Workspace:
        """
        Get or create the default workspace for MVP.

        In MVP, we use a single default workspace.
        This method ensures it exists without manual setup.
        """
        default = await self._repo.get_by_slug("default")
        if default:
            return default
        return await self._repo.create(
            Workspace(name="Default Workspace", slug="default")
        )


class ProjectService:
    """Business logic for project management."""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = ProjectRepository(session)
        self._workspace_repo = WorkspaceRepository(session)

    async def create_project(
        self, workspace_id: UUID, name: str, slug: str, description: str | None = None
    ) -> Project:
        """Create a new project within a workspace."""
        # Verify workspace exists
        workspace = await self._workspace_repo.get_by_id(workspace_id)
        if not workspace:
            raise NotFoundError(message="Workspace not found")

        # Check slug uniqueness within workspace
        existing = await self._repo.get_by_slug(slug, workspace_id)
        if existing:
            raise ConflictError(
                message=f"Project with slug '{slug}' already exists in this workspace",
                details={"slug": slug, "workspace_id": str(workspace_id)},
            )

        project = Project(
            workspace_id=workspace_id,
            name=name,
            slug=slug,
            description=description,
        )
        return await self._repo.create(project)

    async def get_project(self, project_id: UUID) -> Project:
        """Get project by ID. Raises NotFoundError if not found."""
        project = await self._repo.get_by_id(project_id)
        if not project:
            raise NotFoundError(message="Project not found")
        return project

    async def list_projects(self, workspace_id: UUID) -> list[Project]:
        """List all active projects in a workspace."""
        return await self._repo.list_by_workspace(workspace_id)

    async def update_project(
        self,
        project_id: UUID,
        name: str | None = None,
        description: str | None = None,
        is_active: bool | None = None,
    ) -> Project:
        """Update project fields. Only provided fields are changed."""
        project = await self.get_project(project_id)

        if name is not None:
            project.name = name
        if description is not None:
            project.description = description
        if is_active is not None:
            project.is_active = is_active

        return await self._repo.update(project)
