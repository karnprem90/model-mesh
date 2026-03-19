"""
Prompts Module — Service Layer
================================

FEATURES:
    - Create templates with auto-slug
    - Create versions with auto-incrementing version numbers
    - Publish a version (unpublishes all others for that template)
    - Render a published template with variable substitution
"""

import re
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import ConflictError, NotFoundError
from src.modules.prompts.models import PromptTemplate, PromptVersion
from src.modules.prompts.repository import PromptTemplateRepository, PromptVersionRepository


class PromptService:
    """Business logic for prompt management."""

    def __init__(self, session: AsyncSession) -> None:
        self._template_repo = PromptTemplateRepository(session)
        self._version_repo = PromptVersionRepository(session)

    # ── Templates ────────────────────────────────────────

    async def create_template(
        self,
        project_id: UUID,
        name: str,
        slug: str,
        description: str | None = None,
        category: str = "general",
    ) -> PromptTemplate:
        """Create a new prompt template."""
        existing = await self._template_repo.get_by_slug(slug, project_id)
        if existing:
            raise ConflictError(
                message=f"Prompt template '{slug}' already exists",
                details={"slug": slug},
            )

        template = PromptTemplate(
            project_id=project_id,
            name=name,
            slug=slug,
            description=description,
            category=category,
        )
        return await self._template_repo.create(template)

    async def get_template(self, template_id: UUID) -> PromptTemplate:
        template = await self._template_repo.get_by_id(template_id)
        if not template:
            raise NotFoundError(message="Prompt template not found")
        return template

    async def list_templates(self, project_id: UUID) -> list[PromptTemplate]:
        return await self._template_repo.list_by_project(project_id)

    # ── Versions ─────────────────────────────────────────

    async def create_version(
        self,
        template_id: UUID,
        content: str,
        variables: dict | None = None,
        change_notes: str | None = None,
        auto_publish: bool = False,
    ) -> PromptVersion:
        """Create a new version of a template."""
        # Verify template exists
        template = await self._template_repo.get_by_id(template_id)
        if not template:
            raise NotFoundError(message="Prompt template not found")

        version_number = await self._version_repo.get_next_version_number(template_id)

        version = PromptVersion(
            template_id=template_id,
            version_number=version_number,
            content=content,
            variables=variables or {},
            change_notes=change_notes,
            is_published=auto_publish,
        )

        if auto_publish:
            await self._version_repo.unpublish_all(template_id)

        return await self._version_repo.create(version)

    async def publish_version(self, version_id: UUID) -> PromptVersion:
        """Publish a version (makes it the active version)."""
        version = await self._version_repo.get_by_id(version_id)
        if not version:
            raise NotFoundError(message="Prompt version not found")

        # Unpublish all other versions of this template
        await self._version_repo.unpublish_all(version.template_id)
        version.is_published = True
        await self._version_repo.create(version)  # flush
        return version

    async def list_versions(self, template_id: UUID) -> list[PromptVersion]:
        return await self._version_repo.list_by_template(template_id)

    async def get_published_version(self, template_id: UUID) -> PromptVersion | None:
        return await self._version_repo.get_published(template_id)

    # ── Rendering ────────────────────────────────────────

    async def render(
        self,
        template_id: UUID,
        variables: dict[str, str] | None = None,
        version_id: UUID | None = None,
    ) -> str:
        """
        Render a prompt template with variable substitution.

        Uses the published version by default, or a specific version.
        Variables are substituted using {{variable_name}} syntax.
        """
        if version_id:
            version = await self._version_repo.get_by_id(version_id)
        else:
            version = await self._version_repo.get_published(template_id)

        if not version:
            raise NotFoundError(message="No published version found for this template")

        content = version.content
        if variables:
            for key, value in variables.items():
                content = content.replace(f"{{{{{key}}}}}", value)

        return content
