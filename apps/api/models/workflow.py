import enum
from datetime import datetime
from typing import Optional, Dict, Any
from uuid import UUID
from sqlalchemy import Column, String, DateTime, Text, JSON, ForeignKey, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID as PostgresUUID
from sqlalchemy.orm import relationship

from apps.api.models.base import TenantScopedWithMetadata


class WorkflowType(enum.Enum):
    """Workflow type enumeration"""
    CAPEX_APPROVAL = "capex_approval"
    OPEX_APPROVAL = "opex_approval"
    GENERAL_APPROVAL = "general_approval"
    DOCUMENT_REVIEW = "document_review"
    CONTRACT_APPROVAL = "contract_approval"


class WorkflowStatus(enum.Enum):
    """Workflow status enumeration"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    ESCALATED = "escalated"


class WorkflowRequest(TenantScopedWithMetadata):
    """Workflow request model"""
    __tablename__ = "workflow_requests"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True)
    created_by = Column(PostgresUUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    workflow_type = Column(SQLEnum(WorkflowType), nullable=False)
    status = Column(SQLEnum(WorkflowStatus), default=WorkflowStatus.PENDING, nullable=False)
    
    title = Column(String(255), nullable=False)
    description = Column(Text)
    amount = Column(String(50))  # Store as string to handle different currencies
    currency = Column(String(3), default="USD")
    
    workflow_metadata = Column(JSON, default=dict)
    workflow_data = Column(JSON, default=dict)  # Store workflow-specific data
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime)
    
    # Relationships
    account = relationship("Account", foreign_keys='[WorkflowRequest.account_id]')
    organization = relationship("Organization", foreign_keys='[WorkflowRequest.organization_id]')
    creator = relationship("User", foreign_keys='[WorkflowRequest.created_by]')
    
    def __repr__(self):
        return f"<WorkflowRequest(id={self.id}, type={self.workflow_type}, status={self.status})>" 