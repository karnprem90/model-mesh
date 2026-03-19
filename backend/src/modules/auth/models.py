"""
Auth Module — SQLAlchemy Models
================================

WHY THIS MODULE EXISTS:
    API key authentication is the entry point for every request.
    Every call to /chat/completions must authenticate via an API key.
    The key resolves to a project, which determines:
    - Which routing policies apply
    - Where usage is tracked
    - Which rate limits apply

SECURITY DESIGN:
    - We NEVER store plaintext API keys
    - We store a SHA-256 hash (see core/security.py for why not bcrypt)
    - We store a prefix (first 14 chars) for user-facing display
    - The full key is shown ONLY once at creation time

    This is the same approach used by Stripe, GitHub, AWS.

WHY APIKey doesn't use TimestampMixin's updated_at:
    API keys are mostly immutable after creation. The only changes are:
    - is_active (revocation)
    - last_used_at (updated on each request)
    We track created_at but not a general updated_at.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.database import Base


class APIKey(Base):
    """
    API key for authenticating requests.

    Belongs to a project. Requests authenticated with this key
    are attributed to the key's project.
    """

    __tablename__ = "api_keys"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False
    )

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="api_keys")

    def __repr__(self) -> str:
        return f"<APIKey {self.key_prefix} project={self.project_id}>"
