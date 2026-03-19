"""
Routing Module — SQLAlchemy Models
====================================

RoutingPolicy is a per-project configuration that determines
the default routing behavior for that project's requests.
"""

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base, TimestampMixin


class RoutingPolicy(TimestampMixin, Base):
    """
    A project's routing configuration.

    Examples:
    - name="Cost Optimizer", strategy="cheapest", priority=1
    - name="Quality First", strategy="quality", priority=2
    - name="Custom Fallback", strategy="fallback",
      config={"fallback_models": ["openai/gpt-4o", "anthropic/claude-sonnet-4-20250514"]}
    """

    __tablename__ = "routing_policies"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    strategy: Mapped[str] = mapped_column(
        String(50), nullable=False, default="quality"
    )
    config: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    def __repr__(self) -> str:
        return f"<RoutingPolicy {self.name} strategy={self.strategy}>"
