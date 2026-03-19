"""
Analytics Routes
=================

Aggregation endpoints for usage metrics.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.api.v1.schemas.common import SuccessResponse
from src.core.database import get_db_session
from src.modules.analytics.service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/usage/summary", response_model=SuccessResponse)
async def usage_summary(
    project_id: UUID,
    days: int = Query(default=7, ge=1, le=365),
    session=Depends(get_db_session),
):
    """Get a high-level usage summary for a project."""
    service = AnalyticsService(session)
    summary = await service.get_usage_summary(project_id, days)
    return SuccessResponse(data=summary)


@router.get("/usage/by-model", response_model=SuccessResponse)
async def usage_by_model(
    project_id: UUID,
    days: int = Query(default=7, ge=1, le=365),
    session=Depends(get_db_session),
):
    """Usage breakdown by model."""
    service = AnalyticsService(session)
    breakdown = await service.get_usage_by_model(project_id, days)
    return SuccessResponse(data=breakdown)


@router.get("/usage/by-day", response_model=SuccessResponse)
async def usage_by_day(
    project_id: UUID,
    days: int = Query(default=30, ge=1, le=365),
    session=Depends(get_db_session),
):
    """Daily usage time series for charts."""
    service = AnalyticsService(session)
    daily = await service.get_usage_by_day(project_id, days)
    return SuccessResponse(data=daily)


@router.get("/providers/health", response_model=SuccessResponse)
async def provider_health(
    days: int = Query(default=1, ge=1, le=30),
    session=Depends(get_db_session),
):
    """Provider health metrics (error rate, latency)."""
    service = AnalyticsService(session)
    health = await service.get_provider_health(days)
    return SuccessResponse(data=health)
