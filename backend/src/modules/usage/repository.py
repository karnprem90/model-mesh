"""
Usage Module — Repository
==========================
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.usage.models import LLMRequestLog


class UsageRepository:
    """Data access for LLM request logs."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, log: LLMRequestLog) -> LLMRequestLog:
        self._session.add(log)
        await self._session.flush()
        return log

    async def get_by_id(self, log_id: UUID) -> LLMRequestLog | None:
        return await self._session.get(LLMRequestLog, log_id)

    async def get_by_request_id(self, request_id: str) -> LLMRequestLog | None:
        result = await self._session.execute(
            select(LLMRequestLog).where(LLMRequestLog.request_id == request_id)
        )
        return result.scalar_one_or_none()

    async def list_by_project(
        self,
        project_id: UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> list[LLMRequestLog]:
        result = await self._session.execute(
            select(LLMRequestLog)
            .where(LLMRequestLog.project_id == project_id)
            .order_by(LLMRequestLog.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def count_by_project(self, project_id: UUID) -> int:
        result = await self._session.execute(
            select(func.count(LLMRequestLog.id)).where(
                LLMRequestLog.project_id == project_id
            )
        )
        return result.scalar_one()
