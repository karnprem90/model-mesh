"""
Projects Module — SQLAlchemy Models
====================================

WHY THIS MODULE EXISTS:
    Projects are the primary organizational unit in ModelMesh.
    Every API key, every request, every usage metric belongs to a project.
    Projects belong to workspaces (think: organization → team → project).

    This is the multi-tenancy foundation. Even though MVP may have one workspace,
    designing for multi-tenancy from day one means we never have to retrofit it.

ENTITY HIERARCHY:
    Workspace (org level)
    └── Project (team/app level)
        ├── API Keys
        ├── Usage Logs
        ├── Routing Policies
        └── Prompt Templates

WHY WORKSPACE + PROJECT (not just Project):
    Real-world AI platforms serve multiple teams/orgs. A workspace is the isolation
    boundary for billing, access control, and data. Without it, adding multi-tenancy
    later requires a painful migration of every table.

    Alternative: Just projects with no workspace. Simple, but locks you into single-tenant.
"""

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.database import Base, TimestampMixin


class Workspace(TimestampMixin, Base):
    """
    Top-level organizational unit — equivalent to an "organization" or "team".

    In production: controls billing, SSO, RBAC boundaries.
    In MVP: we create one default workspace. The table exists so we don't
    have to retrofit multi-tenancy later.
    """

    __tablename__ = "workspaces"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    projects: Mapped[list["Project"]] = relationship(
        back_populates="workspace", lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<Workspace {self.slug}>"


class Project(TimestampMixin, Base):
    """
    A project is the working unit — API keys are scoped to projects,
    usage is tracked per project, and routing policies are per project.

    Think of it as one "application" or "service" that uses ModelMesh.
    """

    __tablename__ = "projects"

    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    settings: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    workspace: Mapped["Workspace"] = relationship(back_populates="projects")
    api_keys: Mapped[list["APIKey"]] = relationship(
        "APIKey", back_populates="project", lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<Project {self.slug}>"
