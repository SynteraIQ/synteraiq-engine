from datetime import datetime
from typing import Optional, List
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Text, 
    ForeignKey, UniqueConstraint, Index, Enum
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
import uuid
import enum

from .base import Base, TenantScopedWithMetadata
from .enums import UserRole


class GroupType(enum.Enum):
    """Group type enumeration"""
    DEPARTMENT = "department"
    TEAM = "team"
    PROJECT = "project"
    APPROVAL_WORKFLOW = "approval_workflow"
    CUSTOM = "custom"


class ApprovalLevel(enum.Enum):
    """Approval level enumeration"""
    LEVEL_1 = "level_1"
    LEVEL_2 = "level_2"
    LEVEL_3 = "level_3"
    LEVEL_4 = "level_4"
    LEVEL_5 = "level_5"
    FINAL = "final"


class UserGroup(TenantScopedWithMetadata):
    """User group model - represents groups within organizations for multi-step approvals"""
    __tablename__ = "user_groups"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Group details
    name = Column(String(255), nullable=False, index=True)
    slug = Column(String(100), nullable=False, index=True)
    description = Column(Text, nullable=True)
    group_type = Column(Enum(GroupType), nullable=False, default=GroupType.CUSTOM)
    
    # Hierarchy
    parent_group_id = Column(UUID(as_uuid=True), ForeignKey("user_groups.id"), nullable=True)
    
    # Approval settings
    requires_approval = Column(Boolean, default=False, nullable=False)
    # approval_workflow_id = Column(UUID(as_uuid=True), ForeignKey("approval_workflows.id"), nullable=True)
    
    # Group settings
    is_active = Column(Boolean, default=True, nullable=False)
    max_members = Column(Integer, nullable=True)  # None means unlimited
    

    
    # Relationships
    account = relationship("Account", foreign_keys='[UserGroup.account_id]')
    organization = relationship("Organization", foreign_keys='[UserGroup.organization_id]')
    parent_group = relationship("UserGroup", remote_side=[id], back_populates="child_groups")
    child_groups = relationship("UserGroup", back_populates="parent_group")
    group_members = relationship("UserGroupMember", back_populates="group", cascade="all, delete-orphan")
    # approval_workflow = relationship("ApprovalWorkflow", back_populates="user_groups")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('account_id', 'organization_id', 'slug', name='uq_user_group_account_org_slug'),
        Index('idx_user_groups_account_id', 'account_id'),
        Index('idx_user_groups_organization_id', 'organization_id'),
        Index('idx_user_groups_parent_id', 'parent_group_id'),
        Index('idx_user_groups_type', 'group_type'),
        Index('idx_user_groups_created_at', 'created_at'),
    )


class UserGroupMember(TenantScopedWithMetadata):
    """User group member model - manages group membership"""
    __tablename__ = "user_group_members"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id = Column(UUID(as_uuid=True), ForeignKey("user_groups.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), nullable=False)  # References users table
    
    # Member role within the group
    role = Column(Enum(UserRole), nullable=False, default=UserRole.USER)
    
    # Approval permissions
    can_approve = Column(Boolean, default=False, nullable=False)
    approval_level = Column(Enum(ApprovalLevel), nullable=True)
    
    # Membership settings
    is_active = Column(Boolean, default=True, nullable=False)
    joined_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    account = relationship("Account", foreign_keys='[UserGroupMember.account_id]')
    organization = relationship("Organization", foreign_keys='[UserGroupMember.organization_id]')
    group = relationship("UserGroup", back_populates="group_members")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('account_id', 'organization_id', 'group_id', 'user_id', name='uq_group_member_account_org_group_user'),
        Index('idx_group_members_account_id', 'account_id'),
        Index('idx_group_members_organization_id', 'organization_id'),
        Index('idx_group_members_group_id', 'group_id'),
        Index('idx_group_members_user_id', 'user_id'),
        Index('idx_group_members_can_approve', 'can_approve'),
        Index('idx_group_members_approval_level', 'approval_level'),
    ) 