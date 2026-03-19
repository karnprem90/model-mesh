"""
Prompts Module — SQLAlchemy Models
====================================

WHY THIS MODULE EXISTS:
    Prompt management is critical for production AI applications.
    Without versioning:
    - You can't roll back a bad prompt change
    - You can't A/B test different prompts
    - You can't audit what prompt generated a specific response
    - You lose the prompt that worked when someone "improves" it

DESIGN: Template + Version (two-table pattern)
    PromptTemplate = the prompt identity (name, project, category)
    PromptVersion  = a specific version of that template (content, semver)

    This mirrors how software releases work:
    - Template = the software (e.g., "ModelMesh")
    - Version  = a release (e.g., "v1.0.0")

    The active version is the one being used by the system.
    Old versions are kept for rollback and audit.

WHY NOT just one table with a "content" column:
    - No version history (you overwrite the old prompt)
    - No rollback capability
    - No A/B testing (can't have two versions active)
    - No audit trail
"""

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.database import Base, TimestampMixin


class PromptTemplate(TimestampMixin, Base):
    """
    A named prompt template belonging to a project.

    Examples:
    - name="System Prompt for Code Review", category="system"
    - name="Summarization Template", category="user"
    """

    __tablename__ = "prompt_templates"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(
        String(50), nullable=False, default="general"
    )  # system, user, general
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    versions: Mapped[list["PromptVersion"]] = relationship(
        back_populates="template", lazy="selectin", order_by="PromptVersion.version_number.desc()"
    )

    def __repr__(self) -> str:
        return f"<PromptTemplate {self.slug}>"


class PromptVersion(TimestampMixin, Base):
    """
    A specific version of a prompt template.

    Each version is immutable — to change a prompt, you create a new version.
    """

    __tablename__ = "prompt_versions"

    template_id: Mapped[str] = mapped_column(
        ForeignKey("prompt_templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    variables: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, default=dict
    )  # Variable metadata: {"language": {"type": "string", "required": true}}
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    change_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    template: Mapped["PromptTemplate"] = relationship(back_populates="versions")

    def __repr__(self) -> str:
        return f"<PromptVersion template={self.template_id} v{self.version_number}>"
