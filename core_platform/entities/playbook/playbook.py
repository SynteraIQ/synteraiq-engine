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

    @property
    def current_fiscal_year(self) -> int:
        """
        Get current fiscal year for this playbook.
        Uses backend utility to calculate based on Indian fiscal year (April-March).
        """
        from core_platform.utils.fiscal_year import get_current_fiscal_year
        return get_current_fiscal_year()

    @property
    def current_fiscal_year_display(self) -> str:
        """
        Get formatted display string for current fiscal year.
        Returns format: "FY2026"
        """
        return f"FY{self.current_fiscal_year}"

    @property
    def fiscal_years(self) -> list[int]:
        """
        Get list of fiscal years for this playbook.
        Returns a range around current fiscal year: [current-2, current-1, current, current+1, current+2]

        This provides a 5-year window for budget planning and historical analysis.
        Example: If current FY is 2026, returns [2024, 2025, 2026, 2027, 2028]
        """
        current_fy = self.current_fiscal_year
        return [
            current_fy - 2,
            current_fy - 1,
            current_fy,
            current_fy + 1,
            current_fy + 2
        ]

    def __repr__(self) -> str:
        return f"<Playbook(code={self.code}, name={self.name}, workspace={self.workspace_id})>"
