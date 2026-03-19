"""
Request Logs Routes
===================

Endpoints for retrieving raw LLM request logs.
"""

from uuid import UUID
from typing import Optional

from fastapi import APIRouter, Depends, Query

from src.api.v1.schemas.common import SuccessResponse, PaginationMeta
from src.core.database import get_db_session
from src.modules.usage.models import LLMRequestLog
from sqlalchemy import select, desc, func

router = APIRouter(prefix="/logs", tags=["Logs"])


@router.get("", response_model=SuccessResponse)
async def list_logs(
    project_id: UUID,
    model: Optional[str] = None,
    status: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    session=Depends(get_db_session),
):
    """Retrieve paginated request logs for a project."""
    
    # Build query
    query = select(LLMRequestLog).where(LLMRequestLog.project_id == project_id)
    if model:
        query = query.where(LLMRequestLog.model == model)
    if status:
        query = query.where(LLMRequestLog.status == status)

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await session.execute(count_query)
    total = total_result.scalar() or 0

    # Paginate and fetch
    query = query.order_by(desc(LLMRequestLog.created_at))
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await session.execute(query)
    logs = result.scalars().all()

    meta = PaginationMeta(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )

    # Convert to dict for response
    data = []
    for log in logs:
        data.append({
            "id": str(log.id),
            "project_id": str(log.project_id),
            "api_key_id": str(log.api_key_id) if log.api_key_id else None,
            "request_id": str(log.request_id),
            "provider": log.provider,
            "model": log.model,
            "resolved_model": log.resolved_model,
            "routing_strategy": log.routing_strategy,
            "status": log.status,
            "input_tokens": log.input_tokens,
            "output_tokens": log.output_tokens,
            "total_tokens": log.total_tokens,
            "estimated_cost": log.estimated_cost,
            "latency_ms": log.latency_ms,
            "cache_hit": log.cache_hit,
            "retry_count": log.retry_count,
            "fallback_count": log.fallback_count,
            "error_message": log.error_message,
            "error_type": log.error_type,
            "created_at": str(log.created_at)
        })

    return SuccessResponse(data=data, meta=meta)
