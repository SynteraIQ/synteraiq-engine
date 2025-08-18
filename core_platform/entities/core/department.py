"""
Department Entity

Represents organizational departments within an account.
Departments can have their own budgets, projects, and hierarchies.
"""

from typing import Optional, List
from sqlalchemy import Column, String, Text, ForeignKey, Boolean, Integer, UniqueConstraint, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import TenantScopedMixin, SoftDeleteMixin


class Department(BaseEntity, TenantScopedMixin, SoftDeleteMixin):
    """
    Department entity representing organizational units.
    
    Key Features:
    - Unique department code within an account
    - Optional link to workspace (departments may or may not have dedicated workspaces)
    - Hierarchical structure support (parent departments)
    - Cost center and budget owner tracking
    """
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint('account_id', 'code', name='uq_department_code_per_account'),
        Index('ix_department_account_name', 'account_id', 'name'),
        Index('ix_department_workspace', 'workspace_id'),
    )
    
    # Department Identification
    code = Column(String(50), nullable=False, comment="Unique department code (e.g., IT, FIN, OPS)")
    name = Column(String(255), nullable=False, comment="Full department name")
    description = Column(Text, nullable=True)
    
    # Organizational Structure
    parent_department_id = Column(
        UUID(as_uuid=True),
        ForeignKey('departments.id', ondelete='SET NULL'),
        nullable=True,
        comment="Parent department for hierarchical structure"
    )
    
    # Workspace Association (optional)
    workspace_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workspaces.id', ondelete='SET NULL'),
        nullable=True,
        comment="Associated workspace if department has one"
    )
    
    # Financial Information
    cost_center = Column(String(100), nullable=True, comment="Cost center code for accounting")
    budget_owner_email = Column(String(255), nullable=True, comment="Primary budget owner email")
    budget_approver_email = Column(String(255), nullable=True, comment="Budget approver email")
    
    # Department Settings
    is_active = Column(Boolean, default=True, nullable=False)
    requires_approval = Column(Boolean, default=True, nullable=False, comment="Whether dept requires approval workflow")
    max_auto_approval_amount = Column(Integer, nullable=True, comment="Max amount for auto-approval in base currency")
    
    # Metadata
    external_id = Column(String(100), nullable=True, comment="ID from external system (ERP, etc.)")
    custom_metadata = Column(Text, nullable=True, comment="JSON metadata for custom fields")
    
    # Relationships
    parent_department = relationship(
        "Department",
        remote_side="Department.id",
        backref="sub_departments"
    )
    
    workspace = relationship(
        "Workspace",
        foreign_keys=[workspace_id],
        backref="department"
    )
    
    # These will be added via backref from AOPProject
    # aop_projects = relationship("AOPProject", back_populates="department")
    
    def __repr__(self):
        return f"<Department(code={self.code}, name={self.name})>"
    
    def to_dict(self) -> dict:
        """Convert to dictionary representation"""
        return {
            "id": str(self.id) if self.id else None,
            "code": self.code,
            "name": self.name,
            "description": self.description,
            "parent_department_id": str(self.parent_department_id) if self.parent_department_id else None,
            "workspace_id": str(self.workspace_id) if self.workspace_id else None,
            "cost_center": self.cost_center,
            "budget_owner_email": self.budget_owner_email,
            "is_active": self.is_active,
            "requires_approval": self.requires_approval,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
    
    @classmethod
    def find_by_code(cls, session, account_id: UUID, code: str) -> Optional["Department"]:
        """Find department by code within an account"""
        return session.query(cls).filter_by(
            account_id=account_id,
            code=code.upper(),
            deleted_at=None
        ).first()
    
    @classmethod
    def find_or_create(cls, session, account_id: UUID, code: str, name: str = None) -> "Department":
        """Find existing department or create new one"""
        dept = cls.find_by_code(session, account_id, code)
        if not dept:
            dept = cls(
                account_id=account_id,
                code=code.upper(),
                name=name or code,
                is_active=True
            )
            session.add(dept)
        return dept