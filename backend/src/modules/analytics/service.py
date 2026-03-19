"""
Analytics Module — Service
===========================

WHY THIS EXISTS:
    Analytics answers the business questions:
    - "How much did we spend on LLM calls this week?"
    - "Which provider has the highest error rate?"
    - "What's our P95 latency?"
    - "How many requests per model per day?"

    All analytics derive from the LLM_REQUEST_LOG table (single source of truth).
    This service runs aggregation queries against that table.

WHY NOT a separate analytics database:
    For MVP, aggregating on the OLTP database (PostgreSQL) is fine.
    At scale, you'd replicate to a data warehouse (BigQuery, ClickHouse)
    and run analytics there. The service interface stays the same — only
    the repository implementation changes.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.usage.models import LLMRequestLog


class AnalyticsService:
    """Aggregation queries on LLM request logs."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_usage_summary(
        self,
        project_id: UUID,
        days: int = 7,
    ) -> dict:
        """
        Get a usage summary for a project over the last N days.

        Returns:
            {
                "total_requests": int,
                "total_tokens": int,
                "total_cost": float,
                "avg_latency_ms": float,
                "cache_hit_rate": float,
                "error_rate": float,
            }
        """
        since = datetime.now(timezone.utc) - timedelta(days=days)

        result = await self._session.execute(
            select(
                func.count(LLMRequestLog.id).label("total_requests"),
                func.coalesce(func.sum(LLMRequestLog.total_tokens), 0).label("total_tokens"),
                func.coalesce(func.sum(LLMRequestLog.estimated_cost), Decimal("0")).label("total_cost"),
                func.coalesce(func.avg(LLMRequestLog.latency_ms), 0).label("avg_latency_ms"),
                func.count(LLMRequestLog.id).filter(LLMRequestLog.cache_hit.is_(True)).label("cache_hits"),
                func.count(LLMRequestLog.id).filter(LLMRequestLog.status == "error").label("error_count"),
            ).where(
                LLMRequestLog.project_id == project_id,
                LLMRequestLog.created_at >= since,
            )
        )

        row = result.one()
        total = row.total_requests or 1  # avoid division by zero

        return {
            "total_requests": row.total_requests,
            "total_tokens": int(row.total_tokens),
            "total_cost": float(row.total_cost),
            "avg_latency_ms": round(float(row.avg_latency_ms), 1),
            "cache_hit_rate": round(row.cache_hits / total, 4),
            "error_rate": round(row.error_count / total, 4),
            "period_days": days,
        }

    async def get_usage_by_model(
        self,
        project_id: UUID,
        days: int = 7,
    ) -> list[dict]:
        """
        Usage breakdown by model.

        Returns list of:
            {"model": str, "provider": str, "requests": int, "tokens": int, "cost": float}
        """
        since = datetime.now(timezone.utc) - timedelta(days=days)

        result = await self._session.execute(
            select(
                LLMRequestLog.resolved_model,
                LLMRequestLog.provider,
                func.count(LLMRequestLog.id).label("requests"),
                func.sum(LLMRequestLog.total_tokens).label("tokens"),
                func.sum(LLMRequestLog.estimated_cost).label("cost"),
                func.avg(LLMRequestLog.latency_ms).label("avg_latency"),
            )
            .where(
                LLMRequestLog.project_id == project_id,
                LLMRequestLog.created_at >= since,
            )
            .group_by(LLMRequestLog.resolved_model, LLMRequestLog.provider)
            .order_by(func.count(LLMRequestLog.id).desc())
        )

        return [
            {
                "model": row.resolved_model,
                "provider": row.provider,
                "requests": row.requests,
                "tokens": int(row.tokens or 0),
                "cost": float(row.cost or 0),
                "avg_latency_ms": round(float(row.avg_latency or 0), 1),
            }
            for row in result.all()
        ]

    async def get_usage_by_day(
        self,
        project_id: UUID,
        days: int = 30,
    ) -> list[dict]:
        """
        Daily usage breakdown for time-series charts.

        Returns list of:
            {"date": str, "requests": int, "tokens": int, "cost": float}
        """
        since = datetime.now(timezone.utc) - timedelta(days=days)

        result = await self._session.execute(
            select(
                func.date_trunc("day", LLMRequestLog.created_at).label("day"),
                func.count(LLMRequestLog.id).label("requests"),
                func.sum(LLMRequestLog.total_tokens).label("tokens"),
                func.sum(LLMRequestLog.estimated_cost).label("cost"),
            )
            .where(
                LLMRequestLog.project_id == project_id,
                LLMRequestLog.created_at >= since,
            )
            .group_by(func.date_trunc("day", LLMRequestLog.created_at))
            .order_by(func.date_trunc("day", LLMRequestLog.created_at))
        )

        return [
            {
                "date": str(row.day.date()) if row.day else "",
                "requests": row.requests,
                "tokens": int(row.tokens or 0),
                "cost": float(row.cost or 0),
            }
            for row in result.all()
        ]

    async def get_provider_health(
        self,
        days: int = 1,
    ) -> list[dict]:
        """
        Provider health breakdown (error rate, latency by provider).

        Returns list of:
            {"provider": str, "requests": int, "error_rate": float, "avg_latency_ms": float}
        """
        since = datetime.now(timezone.utc) - timedelta(days=days)

        result = await self._session.execute(
            select(
                LLMRequestLog.provider,
                func.count(LLMRequestLog.id).label("requests"),
                func.count(LLMRequestLog.id).filter(LLMRequestLog.status == "error").label("errors"),
                func.avg(LLMRequestLog.latency_ms).label("avg_latency"),
            )
            .where(LLMRequestLog.created_at >= since)
            .group_by(LLMRequestLog.provider)
            .order_by(func.count(LLMRequestLog.id).desc())
        )

        stats = []
        for row in result.all():
            total = row.requests or 1
            stats.append({
                "provider": row.provider,
                "requests": row.requests,
                "error_rate": round(row.errors / total, 4),
                "avg_latency_ms": round(float(row.avg_latency or 0), 1),
            })
        return stats
