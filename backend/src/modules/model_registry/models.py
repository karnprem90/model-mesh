"""
Model Registry Module — SQLAlchemy Models
==========================================

WHY THIS MODULE EXISTS:
    The model registry is the source of truth for "what models can ModelMesh use?"
    It maps internal aliases (like "smart-default") to real provider models
    (like "openai/gpt-4o"), stores pricing, and flags capabilities.

    The routing engine queries this to decide which model to use.
    Cost tracking uses the pricing data to estimate costs.
    The UI shows this as a browsable catalog.

DESIGN DECISIONS:
    1. provider + model_id is unique — prevents duplicate registrations
    2. internal_alias is optional + unique — for friendly names like "fast"
    3. Pricing is per 1K tokens — matches how providers publish pricing
    4. quality_tier / latency_tier are string enums — routing strategies filter on these
    5. capabilities is JSONB — extensible without migrations for new capability flags

HOW TO THINK ABOUT quality_tier and latency_tier:
    These are subjective labels that YOU assign when registering a model.
    - quality: "high" (GPT-4o, Claude Sonnet), "medium" (GPT-4o-mini), "low" (free models)
    - latency: "fast" (distilled models), "medium" (standard), "slow" (large models)
    The routing engine uses these to pick models for "cheapest" or "highest quality" strategies.
"""

from decimal import Decimal

from sqlalchemy import Boolean, Index, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base, TimestampMixin


class Model(TimestampMixin, Base):
    """
    A registered LLM model available for routing.

    Examples:
    - provider="openai", model_id="gpt-4o", internal_alias="smart-default"
    - provider="anthropic", model_id="claude-sonnet-4-20250514", internal_alias="quality-default"
    - provider="google", model_id="gemini-2.0-flash", internal_alias="budget-default"
    """

    __tablename__ = "models"

    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_id: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    internal_alias: Mapped[str | None] = mapped_column(
        String(100), unique=True, nullable=True
    )

    # Classification for routing
    quality_tier: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium"
    )  # high, medium, low
    latency_tier: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium"
    )  # fast, medium, slow

    # Technical specs
    context_window: Mapped[int] = mapped_column(Integer, nullable=False, default=4096)

    # Pricing per 1K tokens (in USD)
    input_price_per_1k: Mapped[Decimal] = mapped_column(
        Numeric(10, 6), nullable=False, default=Decimal("0.0")
    )
    output_price_per_1k: Mapped[Decimal] = mapped_column(
        Numeric(10, 6), nullable=False, default=Decimal("0.0")
    )

    # Status + capabilities
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    supports_streaming: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    supports_tools: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    supports_vision: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    capabilities: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)

    # Composite indexes for routing queries
    __table_args__ = (
        Index("ix_models_provider_model_id", "provider", "model_id", unique=True),
        Index("ix_models_active_quality", "is_active", "quality_tier"),
        Index("ix_models_active_provider", "is_active", "provider"),
    )

    def __repr__(self) -> str:
        return f"<Model {self.provider}/{self.model_id}>"
