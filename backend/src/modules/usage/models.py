"""
Usage Module — SQLAlchemy Models
=================================

WHY THIS MODULE EXISTS:
    Every LLM request that flows through ModelMesh gets logged here.
    This is THE source of truth for:
    - Token and cost tracking ("how much did we spend on GPT-4o this week?")
    - Request analytics ("what's our P95 latency?")
    - Error tracking ("which provider has the most failures?")
    - Cache effectiveness ("what's our cache hit rate?")

    Think of it as an immutable event store — each record captures
    a complete snapshot of what happened during one request lifecycle.

WHY NOT just a log file?
    Log files can't be queried efficiently. We need:
    - SUM(estimated_cost) WHERE project_id = X AND created_at > '2024-01-01'
    - COUNT(*) GROUP BY provider, status
    - AVG(latency_ms) WHERE model = 'gpt-4o' AND cache_hit = false

    That's SQL's strength. A table with proper indexes makes these fast.

PERFORMANCE CONCERNS:
    This table grows fast (one row per request). For production at scale:
    1. Partition by created_at (range partitioning by month)
    2. Add materialized views for common aggregations
    3. Offload old data to cold storage (S3/data warehouse)
    For MVP, simple indexes on (project_id, created_at) are sufficient.
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base


class LLMRequestLog(Base):
    """
    Immutable log of a single LLM request through the gateway.

    Created after each request (success or failure) by the usage service.
    """

    __tablename__ = "llm_request_logs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(nullable=False)
    api_key_id: Mapped[UUID] = mapped_column(nullable=False)
    request_id: Mapped[str] = mapped_column(
        String(36), unique=True, nullable=False
    )  # UUID str for tracing

    # What was called
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(255), nullable=False)  # What user requested
    resolved_model: Mapped[str] = mapped_column(String(255), nullable=False)  # What actually ran
    routing_strategy: Mapped[str] = mapped_column(String(50), nullable=False)

    # Result
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="success"
    )  # success, error, timeout

    # Token usage
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Cost + performance
    estimated_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 8), nullable=False, default=Decimal("0.0")
    )
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Cache + reliability
    cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fallback_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Extensible metadata
    request_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    response_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Error info (populated only on failure)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_type: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Timestamp
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False
    )

    # Indexes for analytics queries
    __table_args__ = (
        Index("ix_request_logs_project_created", "project_id", "created_at"),
        Index("ix_request_logs_provider_created", "provider", "created_at"),
        Index("ix_request_logs_status", "status"),
        Index("ix_request_logs_model", "model"),
    )

    def __repr__(self) -> str:
        return f"<LLMRequestLog {self.request_id} {self.status}>"
