"""
Department Entity

Organizational departments within workspaces for better project categorization.
"""

from sqlalchemy import Column, String, Text, Boolean, Index
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import WorkspaceEntityMixin


class Department(BaseEntity, WorkspaceEntityMixin):
    """
    Department entity for organizational structure within workspaces.
    
    Departments help organize projects and users within a workspace.
    Each department belongs to a specific workspace and account.
    """
    __tablename__ = "departments"
    
    # Department Information
    name = Column(String(100), nullable=False, comment="Department name")
    code = Column(String(20), nullable=True, comment="Department code/abbreviation")
    description = Column(Text, nullable=True, comment="Department description")
    
    # Status
    is_active = Column(Boolean, nullable=False, default=True, comment="Whether department is active")
    
    # Indexes for performance
    __table_args__ = (
        Index('ix_departments_workspace_name', 'workspace_id', 'name'),
        Index('ix_departments_workspace_code', 'workspace_id', 'code'),
        Index('ix_departments_active', 'is_active'),
    )
    
    def __repr__(self):
        return f"<Department(id={self.id}, name='{self.name}', workspace_id={self.workspace_id})>"