from sqlalchemy import Column, Boolean, Integer, String, JSON, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity


class WorkspaceConfig(BaseEntity):
    """Configuration for a workspace (workflow & AI preferences)"""
    __tablename__ = "workspace_configs"

    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), unique=True, nullable=False)

    # Display & Coding
    code_prefix = Column(String(20), nullable=True)  # For budget/project codes

    # Workflow overrides
    custom_approval_flow = Column(String(50), nullable=True)  # Override account default
    sla_days = Column(Integer, nullable=True)  # SLA for approvals
    auto_assign_roles = Column(JSON, default=dict, nullable=False)  # e.g., {"ProjectInitiator": [user_ids]}

    # AI Preferences
    ai_enabled = Column(Boolean, default=True, nullable=False)
    ai_suggestions = Column(Boolean, default=True, nullable=False)

    workspace = relationship("Workspace", back_populates="config")
