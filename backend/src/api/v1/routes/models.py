"""
Model Registry Routes
======================

CRUD endpoints for the model registry.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.api.v1.schemas.common import SuccessResponse
from src.api.v1.schemas.models import (
    ModelResponse,
    RegisterModelRequest,
    UpdateModelRequest,
)
from src.core.database import get_db_session
from src.modules.model_registry.service import ModelRegistryService

router = APIRouter(prefix="/models", tags=["Models"])


def _model_to_response(m) -> ModelResponse:
    """Convert a Model ORM object to a response schema."""
    return ModelResponse(
        id=str(m.id),
        provider=m.provider,
        model_id=m.model_id,
        display_name=m.display_name,
        internal_alias=m.internal_alias,
        quality_tier=m.quality_tier,
        latency_tier=m.latency_tier,
        context_window=m.context_window,
        input_price_per_1k=m.input_price_per_1k,
        output_price_per_1k=m.output_price_per_1k,
        is_active=m.is_active,
        supports_streaming=m.supports_streaming,
        supports_tools=m.supports_tools,
        supports_vision=m.supports_vision,
        capabilities=m.capabilities,
        created_at=str(m.created_at),
        updated_at=str(m.updated_at),
    )


@router.post("", response_model=SuccessResponse)
async def register_model(
    body: RegisterModelRequest,
    session=Depends(get_db_session),
):
    """Register a new model in the model registry."""
    service = ModelRegistryService(session)
    model = await service.register_model(
        provider=body.provider,
        model_id=body.model_id,
        display_name=body.display_name,
        internal_alias=body.internal_alias,
        quality_tier=body.quality_tier,
        latency_tier=body.latency_tier,
        context_window=body.context_window,
        input_price_per_1k=body.input_price_per_1k,
        output_price_per_1k=body.output_price_per_1k,
        supports_streaming=body.supports_streaming,
        supports_tools=body.supports_tools,
        supports_vision=body.supports_vision,
        capabilities=body.capabilities,
    )
    return SuccessResponse(data=_model_to_response(model))


@router.get("", response_model=SuccessResponse)
async def list_models(
    provider: str | None = Query(None),
    quality_tier: str | None = Query(None),
    include_inactive: bool = Query(False),
    session=Depends(get_db_session),
):
    """List models with optional filters."""
    service = ModelRegistryService(session)
    models = await service.list_models(
        provider=provider,
        quality_tier=quality_tier,
        include_inactive=include_inactive,
    )
    return SuccessResponse(data=[_model_to_response(m) for m in models])


@router.get("/{model_id}", response_model=SuccessResponse)
async def get_model(model_id: UUID, session=Depends(get_db_session)):
    """Get a model by its database ID."""
    service = ModelRegistryService(session)
    model = await service.get_model(model_id)
    return SuccessResponse(data=_model_to_response(model))


@router.patch("/{model_id}", response_model=SuccessResponse)
async def update_model(
    model_id: UUID,
    body: UpdateModelRequest,
    session=Depends(get_db_session),
):
    """Update a model's metadata."""
    service = ModelRegistryService(session)
    model = await service.update_model(
        model_id=model_id,
        display_name=body.display_name,
        internal_alias=body.internal_alias,
        quality_tier=body.quality_tier,
        latency_tier=body.latency_tier,
        input_price_per_1k=body.input_price_per_1k,
        output_price_per_1k=body.output_price_per_1k,
        is_active=body.is_active,
        supports_streaming=body.supports_streaming,
        supports_tools=body.supports_tools,
        supports_vision=body.supports_vision,
    )
    return SuccessResponse(data=_model_to_response(model))


@router.delete("/{model_id}", response_model=SuccessResponse)
async def deactivate_model(model_id: UUID, session=Depends(get_db_session)):
    """Deactivate a model (soft delete)."""
    service = ModelRegistryService(session)
    model = await service.deactivate_model(model_id)
    return SuccessResponse(data=_model_to_response(model))
