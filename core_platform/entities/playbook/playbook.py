"""
Playbook Entity

Represents a domain or module configuration container within AI Studio
(e.g., CapEx, HR, Procurement).
"""

from typing import Optional
from uuid import UUID
from sqlalchemy import String, Boolean, ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class Playbook(BaseEntity, StandardEntityMixin):
    """
    Represents a domain or module configuration container
    within AI Studio (e.g., CapEx, HR, Procurement).
    """

    __tablename__ = "playbooks"

    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True
    )
    department_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    version: Mapped[str] = mapped_column(String(20), nullable=False, default='1.0.0')
    domain: Mapped[Optional[str]] = mapped_column(String(50))   # finance, operations, procurement, hr, etc.
    description: Mapped[Optional[str]] = mapped_column(Text)
    is_custom: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default='active')

    # Playbook manifest - contains complete configuration
    manifest: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        comment="Complete playbook configuration (forms, workflows, agents, rules, integrations)"
    )

    # Manifest Structure:
    # {
    #   "forms": [{"entity": "...", "fields": [...]}],
    #   "workflows": [{"id": "...", "steps": [...]}],
    #   "triggers": [{"event": "...", "actions": [...]}],
    #   "agents": [{"id": "...", "model": "...", "prompt": "..."}],
    #   "prompts": [{"id": "...", "template": "..."}],
    #   "rules": [{"id": "...", "condition": {...}, "action": {...}}],
    #   "integrations": [{"id": "...", "type": "...", "config": {...}}],
    #   "templates": [{"id": "...", "type": "...", "format": "..."}],
    #   "dashboard": {"metrics": [...], "charts": [...]},
    #   "permissions": [...]
    # }

    workspace = relationship("Workspace", lazy="joined")

    def __repr__(self) -> str:
        return f"<Playbook(code={self.code}, name={self.name}, workspace={self.workspace_id})>"
