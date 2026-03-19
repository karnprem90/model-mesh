"""
Usage Module — Service Layer
=============================

Handles request logging and cost calculation.
Called by the chat orchestrator after each request completes.
"""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.usage.models import LLMRequestLog
from src.modules.usage.repository import UsageRepository


class UsageService:
    """Business logic for usage tracking."""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = UsageRepository(session)

    async def log_request(
        self,
        project_id: UUID,
        api_key_id: UUID,
        request_id: str,
        provider: str,
        model: str,
        resolved_model: str,
        routing_strategy: str,
        status: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        estimated_cost: Decimal = Decimal("0.0"),
        latency_ms: int = 0,
        cache_hit: bool = False,
        retry_count: int = 0,
        fallback_count: int = 0,
        error_message: str | None = None,
        error_type: str | None = None,
        request_metadata: dict | None = None,
        response_metadata: dict | None = None,
    ) -> LLMRequestLog:
        """Create an immutable request log entry."""
        log = LLMRequestLog(
            project_id=project_id,
            api_key_id=api_key_id,
            request_id=request_id,
            provider=provider,
            model=model,
            resolved_model=resolved_model,
            routing_strategy=routing_strategy,
            status=status,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            estimated_cost=estimated_cost,
            latency_ms=latency_ms,
            cache_hit=cache_hit,
            retry_count=retry_count,
            fallback_count=fallback_count,
            error_message=error_message,
            error_type=error_type,
            request_metadata=request_metadata,
            response_metadata=response_metadata,
        )
        return await self._repo.create(log)

    async def get_request_log(self, log_id: UUID) -> LLMRequestLog | None:
        return await self._repo.get_by_id(log_id)

    async def list_request_logs(
        self, project_id: UUID, limit: int = 50, offset: int = 0
    ) -> tuple[list[LLMRequestLog], int]:
        """List logs with total count for pagination."""
        logs = await self._repo.list_by_project(project_id, limit, offset)
        total = await self._repo.count_by_project(project_id)
        return logs, total

    @staticmethod
    def calculate_cost(
        input_tokens: int,
        output_tokens: int,
        input_price_per_1k: Decimal,
        output_price_per_1k: Decimal,
    ) -> Decimal:
        """Calculate cost based on token usage and pricing."""
        input_cost = (Decimal(input_tokens) / 1000) * input_price_per_1k
        output_cost = (Decimal(output_tokens) / 1000) * output_price_per_1k
        return round(input_cost + output_cost, 8)
