from sqlalchemy import (
    Column,
    String,
    Text,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, validates
from .base import BaseEntity
from .mixins import StandardEntityMixin
from core_platform.entities.enums import WorkspaceType, validate_enum


class Workspace(BaseEntity, StandardEntityMixin):
    """Logical container for orgs, departments, or teams within an account"""
    __tablename__ = "workspaces"
    __table_args__ = (
        UniqueConstraint("account_id", "slug", name="uq_workspace_account_slug"),
    )

    # Basic Info
    name = Column(String(255), nullable=False, index=True)
    slug = Column(String(100), nullable=False, index=True)
    description = Column(Text, nullable=True)
    type = Column(String(50), nullable=False, default=WorkspaceType.TEAM.value)
    display_name_override = Column(String(100), nullable=True)  # e.g., "Business Unit"

    # Hierarchy
    parent_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=True)
    parent = relationship(
        "Workspace", 
        back_populates="children",
        remote_side="Workspace.id"
    )
    children = relationship(
        "Workspace",
        back_populates="parent",
        cascade="all, delete-orphan"
    )

    # Relationships
    account = relationship("Account", back_populates="workspaces")
    
    # DEFER TO V2: Workspace configuration
    # config = relationship(
    #     "core_platform.entities.core.workspace_config.WorkspaceConfig",
    #     back_populates="workspace",
    #     uselist=False,
    #     cascade="all, delete-orphan"
    # )
    
    @validates('type')
    def validate_type(self, key, value):
        """Validate workspace type"""
        return validate_enum(WorkspaceType, value)
