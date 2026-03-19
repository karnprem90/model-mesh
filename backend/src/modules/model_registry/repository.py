"""
Model Registry Module — Repository
====================================
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.model_registry.models import Model


class ModelRepository:
    """Data access for Model entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, model: Model) -> Model:
        self._session.add(model)
        await self._session.flush()
        return model

    async def get_by_id(self, model_id: UUID) -> Model | None:
        return await self._session.get(Model, model_id)

    async def get_by_provider_and_model_id(
        self, provider: str, model_id: str
    ) -> Model | None:
        """Look up a model by its provider + external model ID."""
        result = await self._session.execute(
            select(Model).where(
                Model.provider == provider,
                Model.model_id == model_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_alias(self, alias: str) -> Model | None:
        """
        Resolve an internal alias to a model.

        This is how "smart-default" resolves to "openai/gpt-4o".
        """
        result = await self._session.execute(
            select(Model).where(
                Model.internal_alias == alias,
                Model.is_active.is_(True),
            )
        )
        return result.scalar_one_or_none()

    async def list_active(
        self,
        provider: str | None = None,
        quality_tier: str | None = None,
    ) -> list[Model]:
        """List active models, optionally filtered by provider or quality tier."""
        query = select(Model).where(Model.is_active.is_(True))

        if provider:
            query = query.where(Model.provider == provider)
        if quality_tier:
            query = query.where(Model.quality_tier == quality_tier)

        query = query.order_by(Model.provider, Model.model_id)
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def list_all(self) -> list[Model]:
        """List all models (including inactive) for admin view."""
        result = await self._session.execute(
            select(Model).order_by(Model.provider, Model.model_id)
        )
        return list(result.scalars().all())

    async def update(self, model: Model) -> Model:
        await self._session.flush()
        return model
