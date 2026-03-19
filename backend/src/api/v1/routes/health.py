"""
Health Check Routes
===================

WHY health endpoints first:
    These are the simplest routes and let us verify the entire stack works:
    FastAPI → route → response. Once /health returns 200, we know the
    framework, serialization, and routing are all working.

    In production:
    - /health = liveness probe (is the process alive?)
    - /ready = readiness probe (can it serve traffic? DB + Redis connected?)

    Kubernetes uses these to decide whether to send traffic to this instance.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.v1.schemas.common import HealthResponse, ReadinessResponse
from src.core.cache import redis_client
from src.core.database import get_db_session

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Liveness probe — is the application process running?

    This endpoint does NO external checks. If it responds, the process is alive.
    It should NEVER fail (unless the process is actually dead).
    """
    return HealthResponse(
        status="ok",
        service="modelmesh",
        version="0.1.0",
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_check(db: AsyncSession = Depends(get_db_session)):
    """
    Readiness probe — can the application serve real traffic?

    Checks external dependencies:
    - Database: runs a simple query
    - Redis: pings the server

    If any dependency is down, returns status="degraded" (still 200 —
    the probe response body tells you what's wrong).
    """
    db_status = "ok"
    redis_status = "ok"

    # Check database
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"

    # Check Redis
    try:
        await redis_client.client.ping()
    except Exception:
        redis_status = "unavailable"

    overall = "ok" if db_status == "ok" and redis_status == "ok" else "degraded"

    return ReadinessResponse(
        status=overall,
        database=db_status,
        redis=redis_status,
        timestamp=datetime.now(timezone.utc),
    )
