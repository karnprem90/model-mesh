"""
Model Registry Module — Service Layer
=======================================

WHY THIS SERVICE:
    Central place for model management and resolution logic.
    The routing engine calls this to find models by alias or criteria.
    The admin UI calls this for CRUD operations.

MODEL RESOLUTION ORDER:
    When a request comes in with `model: "smart-default"`, we resolve it as:
    1. Try exact match: provider/model_id (e.g., "openai/gpt-4o")
    2. Try alias match: internal_alias (e.g., "smart-default")
    3. Try provider prefix: split on "/" → provider="openai", model_id="gpt-4o"
    4. Fail with ModelNotFoundError

    This gives users flexibility in how they specify models.
"""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import ConflictError, ModelNotFoundError, NotFoundError
from src.modules.model_registry.models import Model
from src.modules.model_registry.repository import ModelRepository


class ModelRegistryService:
    """Business logic for model management and resolution."""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = ModelRepository(session)

    async def register_model(
        self,
        provider: str,
        model_id: str,
        display_name: str,
        internal_alias: str | None = None,
        quality_tier: str = "medium",
        latency_tier: str = "medium",
        context_window: int = 4096,
        input_price_per_1k: Decimal = Decimal("0.0"),
        output_price_per_1k: Decimal = Decimal("0.0"),
        supports_streaming: bool = False,
        supports_tools: bool = False,
        supports_vision: bool = False,
        capabilities: dict | None = None,
    ) -> Model:
        """Register a new model in the registry."""
        # Check for duplicate
        existing = await self._repo.get_by_provider_and_model_id(provider, model_id)
        if existing:
            raise ConflictError(
                message=f"Model {provider}/{model_id} is already registered",
                details={"provider": provider, "model_id": model_id},
            )

        model = Model(
            provider=provider,
            model_id=model_id,
            display_name=display_name,
            internal_alias=internal_alias,
            quality_tier=quality_tier,
            latency_tier=latency_tier,
            context_window=context_window,
            input_price_per_1k=input_price_per_1k,
            output_price_per_1k=output_price_per_1k,
            supports_streaming=supports_streaming,
            supports_tools=supports_tools,
            supports_vision=supports_vision,
            capabilities=capabilities or {},
        )
        return await self._repo.create(model)

    async def resolve_model(self, model_identifier: str) -> Model:
        """
        Resolve a model identifier to a Model record.

        Resolution order:
        1. Try as internal alias (e.g., "smart-default")
        2. Try as provider/model_id (e.g., "openai/gpt-4o")
        3. Raise ModelNotFoundError
        """
        # 1. Try alias
        model = await self._repo.get_by_alias(model_identifier)
        if model:
            return model

        # 2. Try provider/model_id format
        if "/" in model_identifier:
            parts = model_identifier.split("/", 1)
            model = await self._repo.get_by_provider_and_model_id(parts[0], parts[1])
            if model:
                return model

        raise ModelNotFoundError(
            message=f"Model '{model_identifier}' not found in registry",
            details={"model": model_identifier},
        )

    async def get_model(self, model_id: UUID) -> Model:
        """Get model by ID."""
        model = await self._repo.get_by_id(model_id)
        if not model:
            raise NotFoundError(message="Model not found")
        return model

    async def list_models(
        self,
        provider: str | None = None,
        quality_tier: str | None = None,
        include_inactive: bool = False,
    ) -> list[Model]:
        """List models with optional filters."""
        if include_inactive:
            return await self._repo.list_all()
        return await self._repo.list_active(provider=provider, quality_tier=quality_tier)

    async def update_model(
        self,
        model_id: UUID,
        display_name: str | None = None,
        internal_alias: str | None = None,
        quality_tier: str | None = None,
        latency_tier: str | None = None,
        input_price_per_1k: Decimal | None = None,
        output_price_per_1k: Decimal | None = None,
        is_active: bool | None = None,
        supports_streaming: bool | None = None,
        supports_tools: bool | None = None,
        supports_vision: bool | None = None,
    ) -> Model:
        """Update model fields. Only provided fields are changed."""
        model = await self.get_model(model_id)

        if display_name is not None:
            model.display_name = display_name
        if internal_alias is not None:
            model.internal_alias = internal_alias
        if quality_tier is not None:
            model.quality_tier = quality_tier
        if latency_tier is not None:
            model.latency_tier = latency_tier
        if input_price_per_1k is not None:
            model.input_price_per_1k = input_price_per_1k
        if output_price_per_1k is not None:
            model.output_price_per_1k = output_price_per_1k
        if is_active is not None:
            model.is_active = is_active
        if supports_streaming is not None:
            model.supports_streaming = supports_streaming
        if supports_tools is not None:
            model.supports_tools = supports_tools
        if supports_vision is not None:
            model.supports_vision = supports_vision

        return await self._repo.update(model)

    async def deactivate_model(self, model_id: UUID) -> Model:
        """Soft-delete a model."""
        return await self.update_model(model_id, is_active=False)
