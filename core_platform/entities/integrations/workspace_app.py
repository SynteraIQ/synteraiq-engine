"""
WorkspaceApp entity - Workspace-scoped app installations.
"""

from sqlalchemy import Column, String, Index, UniqueConstraint, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from typing import Dict, Any, Optional

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins.base import TenantScopedMixin


class WorkspaceApp(BaseEntity, TenantScopedMixin):
    """
    Workspace-scoped app installation.

    Represents an app (e.g., HighLevel, Google Drive, Slack) enabled/disabled at the workspace level.
    This is a ChatGPT-style model where apps are workspace-scoped and admin-managed.

    Attributes:
        workspace_id: Workspace where the app is installed (required, not nullable)
        app_slug: App identifier (e.g., 'highlevel', 'googledrive', 'slack')
        status: App status (enabled, disabled, error)
        config: Per-app instance configuration (JSONB)
    """

    __tablename__ = "workspace_apps"

    # Workspace scoping (required, not nullable for workspace apps)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)

    # App identification
    app_slug = Column(String(100), nullable=False, index=True)
    # Examples: 'highlevel', 'googledrive', 'slack'

    # App status
    status = Column(String(50), nullable=False, default="disabled", index=True)
    # Values: enabled, disabled, error

    # App configuration (per-app instance config)
    config = Column(JSONB, nullable=False, default=dict)
    # Example: {"location_id": "abc123", "api_base": "https://services.leadconnectorhq.com"}

    __table_args__ = (
        # Unique constraint: one app per workspace
        UniqueConstraint('workspace_id', 'app_slug', name='uq_workspace_apps_workspace_app'),
        # Indexes
        Index('ix_workspace_apps_workspace_status', 'workspace_id', 'status'),
    )

    # Relationships
    workspace = relationship("Workspace", foreign_keys=[workspace_id])

    def __repr__(self) -> str:
        return f"<WorkspaceApp(workspace_id='{self.workspace_id}', app_slug='{self.app_slug}', status='{self.status}')>"

    def is_enabled(self) -> bool:
        """Check if app is enabled"""
        return self.status == "enabled"

    def is_disabled(self) -> bool:
        """Check if app is disabled"""
        return self.status == "disabled"

    def is_error(self) -> bool:
        """Check if app is in error state"""
        return self.status == "error"

    def get_config(self, key: str, default: Any = None) -> Any:
        """Get config value by key"""
        return (self.config or {}).get(key, default)

    def set_config(self, key: str, value: Any) -> None:
        """Set config value"""
        if self.config is None:
            self.config = {}
        self.config[key] = value

