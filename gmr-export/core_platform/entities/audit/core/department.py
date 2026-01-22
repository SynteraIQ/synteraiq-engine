"""
Audit log for Department entities.

Tracks all changes to department configurations.
"""

from typing import Optional
from uuid import UUID

from sqlalchemy import String, Boolean, Integer, Index, ForeignKey
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class DepartmentAuditLog(BaseAuditLog):
    """
    Audit log for Department entities.
    
    Tracks organizational structure changes and department configurations.
    """
    __tablename__ = "department_audit_logs"
    
    # Department-specific fields
    department_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Department name at time of audit"
    )
    
    department_code: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        index=True,
        comment="Department code/identifier"
    )
    
    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Associated workspace"
    )
    
    account_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Parent account"
    )
    
    parent_department_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Parent department if hierarchical"
    )
    
    manager_user_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="Department manager"
    )
    
    manager_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Manager change details (old -> new)"
    )
    
    cost_center: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Cost center code"
    )
    
    budget_allocated: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Budget allocation details"
    )
    
    headcount: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Department headcount at time of audit"
    )
    
    is_active: Mapped[Optional[bool]] = mapped_column(
        Boolean,
        nullable=True,
        comment="Whether department was active"
    )
    
    hierarchy_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Organizational hierarchy changes"
    )
    
    metadata_changes: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Other metadata changes"
    )
    
    reorganization_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Reorganization event ID if part of reorg"
    )
    
    __table_args__ = (
        Index("ix_department_audit_entity", "entity_id", "performed_at"),
        Index("ix_department_audit_workspace", "workspace_id", "performed_at"),
        Index("ix_department_audit_account", "account_id", "performed_at"),
        Index("ix_department_audit_code", "department_code", "performed_at"),
        Index("ix_department_audit_parent", "parent_department_id", "performed_at"),
        {"comment": "Audit trail for department configuration changes"}
    )