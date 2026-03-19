"""
Prompts Module — Repository
=============================
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.prompts.models import PromptTemplate, PromptVersion


class PromptTemplateRepository:
    """Data access for PromptTemplate entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, template: PromptTemplate) -> PromptTemplate:
        self._session.add(template)
        await self._session.flush()
        return template

    async def get_by_id(self, template_id: UUID) -> PromptTemplate | None:
        return await self._session.get(PromptTemplate, template_id)

    async def get_by_slug(self, slug: str, project_id: UUID) -> PromptTemplate | None:
        result = await self._session.execute(
            select(PromptTemplate).where(
                PromptTemplate.slug == slug,
                PromptTemplate.project_id == project_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_by_project(self, project_id: UUID) -> list[PromptTemplate]:
        result = await self._session.execute(
            select(PromptTemplate)
            .where(
                PromptTemplate.project_id == project_id,
                PromptTemplate.is_active.is_(True),
            )
            .order_by(PromptTemplate.name)
        )
        return list(result.scalars().all())

    async def update(self, template: PromptTemplate) -> PromptTemplate:
        await self._session.flush()
        return template


class PromptVersionRepository:
    """Data access for PromptVersion entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, version: PromptVersion) -> PromptVersion:
        self._session.add(version)
        await self._session.flush()
        return version

    async def get_by_id(self, version_id: UUID) -> PromptVersion | None:
        return await self._session.get(PromptVersion, version_id)

    async def get_published(self, template_id: UUID) -> PromptVersion | None:
        """Get the currently published version for a template."""
        result = await self._session.execute(
            select(PromptVersion).where(
                PromptVersion.template_id == template_id,
                PromptVersion.is_published.is_(True),
            )
        )
        return result.scalar_one_or_none()

    async def list_by_template(self, template_id: UUID) -> list[PromptVersion]:
        result = await self._session.execute(
            select(PromptVersion)
            .where(PromptVersion.template_id == template_id)
            .order_by(PromptVersion.version_number.desc())
        )
        return list(result.scalars().all())

    async def get_next_version_number(self, template_id: UUID) -> int:
        """Get the next version number for a template."""
        result = await self._session.execute(
            select(func.max(PromptVersion.version_number)).where(
                PromptVersion.template_id == template_id
            )
        )
        current_max = result.scalar_one_or_none()
        return (current_max or 0) + 1

    async def unpublish_all(self, template_id: UUID) -> None:
        """Unpublish all versions of a template (before publishing a new one)."""
        from sqlalchemy import update
        await self._session.execute(
            update(PromptVersion)
            .where(PromptVersion.template_id == template_id)
            .values(is_published=False)
        )
