from datetime import datetime
from typing import Optional, List
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Text, 
    ForeignKey, UniqueConstraint, Index, Enum, JSON
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
import uuid
import enum

from .base import Base, TenantScopedWithMetadata


class WorkflowType(enum.Enum):
    """Workflow type enumeration"""
    CAPEX_APPROVAL = "capex_approval"
    OPEX_APPROVAL = "opex_approval"
    CAPEX_ANALYSIS = "capex_analysis"
    OPEX_ANALYSIS = "opex_analysis"
    CUSTOM = "custom"


class WorkflowStatus(enum.Enum):
    """Workflow status enumeration"""
    DRAFT = "draft"
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"


class AssistantWorkflow(TenantScopedWithMetadata):
    """Workflow model - defines approval and analysis workflows for assistants"""
    __tablename__ = "assistant_workflows"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assistant_id = Column(UUID(as_uuid=True), ForeignKey("assistants.id"), nullable=False)
    
    # Workflow Details
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    workflow_type = Column(Enum(WorkflowType), nullable=False, default=WorkflowType.CUSTOM)
    status = Column(Enum(WorkflowStatus), nullable=False, default=WorkflowStatus.DRAFT)
    
    # Workflow Configuration
    steps = Column(JSON, nullable=False)  # Array of workflow steps
    triggers = Column(JSON, nullable=True)  # When to start this workflow
    conditions = Column(JSON, nullable=True)  # Conditional logic
    settings = Column(JSON, nullable=True)  # Workflow-specific settings
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_by = Column(UUID(as_uuid=True), nullable=True)
    
    # Relationships
    account = relationship("Account", foreign_keys='[AssistantWorkflow.account_id]')
    organization = relationship("Organization", foreign_keys='[AssistantWorkflow.organization_id]')
    assistant = relationship("Assistant", back_populates="workflows")
    requests = relationship("WorkflowRequest", back_populates="workflow", cascade="all, delete-orphan")
    
    # Constraints
    __table_args__ = (
        Index('idx_assistant_workflows_account_id', 'account_id'),
        Index('idx_assistant_workflows_organization_id', 'organization_id'),
        Index('idx_assistant_workflows_assistant_id', 'assistant_id'),
        Index('idx_assistant_workflows_type', 'workflow_type'),
        Index('idx_assistant_workflows_status', 'status'),
        Index('idx_assistant_workflows_created_at', 'created_at'),
    )


class WorkflowRequest(TenantScopedWithMetadata):
    """Workflow request model - tracks individual workflow executions"""
    __tablename__ = "workflow_requests"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_id = Column(UUID(as_uuid=True), ForeignKey("assistant_workflows.id"), nullable=False)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id"), nullable=True)
    
    # Request Details
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    request_type = Column(String(100), nullable=False)  # e.g., "capex_project", "opex_expense"
    
    # Request Data
    request_data = Column(JSON, nullable=False)  # Form data or conversation context
    extra_metadata = Column(JSON, nullable=True)  # Additional context
    
    # Status Tracking
    current_step = Column(Integer, default=1, nullable=False)
    status = Column(String(50), default="pending", nullable=False)  # pending, approved, rejected, cancelled, completed
    
    # Timestamps
    requested_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    
    # Relationships
    account = relationship("Account", foreign_keys='[WorkflowRequest.account_id]')
    organization = relationship("Organization", foreign_keys='[WorkflowRequest.organization_id]')
    workflow = relationship("AssistantWorkflow", back_populates="requests")
    conversation = relationship("Conversation", back_populates="workflow_requests")
    decisions = relationship("WorkflowDecision", back_populates="request", cascade="all, delete-orphan")
    
    # Constraints
    __table_args__ = (
        Index('idx_workflow_requests_account_id', 'account_id'),
        Index('idx_workflow_requests_organization_id', 'organization_id'),
        Index('idx_workflow_requests_workflow_id', 'workflow_id'),
        Index('idx_workflow_requests_conversation_id', 'conversation_id'),
        Index('idx_workflow_requests_status', 'status'),
        Index('idx_workflow_requests_requested_at', 'requested_at'),
    )


class WorkflowDecision(Base):
    """Workflow decision model - tracks individual approval decisions"""
    __tablename__ = "workflow_decisions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = Column(UUID(as_uuid=True), ForeignKey("workflow_requests.id"), nullable=False)
    
    # Decision Details
    step_number = Column(Integer, nullable=False)
    step_name = Column(String(255), nullable=False)
    approver_id = Column(UUID(as_uuid=True), nullable=False)  # References users table
    approver_role = Column(String(100), nullable=True)
    
    # Decision
    decision = Column(String(20), nullable=False)  # approved, rejected, escalated, delegated
    comments = Column(Text, nullable=True)
    extra_metadata = Column(JSON, nullable=True)  # Additional decision context
    
    # Timestamps
    decided_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    request = relationship("WorkflowRequest", back_populates="decisions")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('request_id', 'step_number', 'approver_id', name='uq_workflow_decision_request_step_approver'),
        Index('idx_workflow_decisions_request_id', 'request_id'),
        Index('idx_workflow_decisions_approver_id', 'approver_id'),
        Index('idx_workflow_decisions_decision', 'decision'),
        Index('idx_workflow_decisions_decided_at', 'decided_at'),
    ) 