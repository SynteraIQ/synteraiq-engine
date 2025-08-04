import enum
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from ..core.base import Base, TenantScopedWithMetadata
from ..core.enums import ApprovalLevel, UserRole


class ApprovalWorkflow(TenantScopedWithMetadata):
    """Approval workflow model - defines multi-step approval processes"""

    __tablename__ = "approval_workflows"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Workflow details
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)  # Workflow settings
    requires_all_approvals = Column(
        Boolean, default=True, nullable=False
    )  # True = all levels, False = any level
    auto_approve_on_timeout = Column(Boolean, default=False, nullable=False)
    timeout_hours = Column(
        Integer, default=72, nullable=False
    )  # 72 hours default  # Relationships
    account = relationship("Account", foreign_keys="[ApprovalWorkflow.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[ApprovalWorkflow.organization_id]"
    )
    workflow_steps = relationship(
        "ApprovalWorkflowStep", back_populates="workflow", cascade="all, delete-orphan"
    )
    # user_groups = relationship("# UserGroup", back_populates="approval_workflow")  # Removed - no proper foreign key  # Constraints
    __table_args__ = (
        Index("idx_approval_workflows_account_id", "account_id"),
        Index("idx_approval_workflows_organization_id", "organization_id"),
        Index("idx_approval_workflows_created_at", "created_at"),
        {"extend_existing": True},
    )


class ApprovalWorkflowStep(Base):
    """Approval workflow step model - defines individual steps in approval process"""

    __tablename__ = "approval_workflow_steps"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_id = Column(
        UUID(as_uuid=True), ForeignKey("approval_workflows.id"), nullable=False
    )  # Step details
    step_number = Column(Integer, nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)  # Approval settings
    approval_level = Column(Enum(ApprovalLevel), nullable=False)
    required_approvers = Column(
        Integer, default=1, nullable=False
    )  # Number of approvers needed
    timeout_hours = Column(
        Integer, nullable=True
    )  # Override workflow timeout  # Approver assignment
    approver_group_id = Column(
        UUID(as_uuid=True), nullable=True
    )  # Removed FK to user_groups
    approver_role = Column(
        Enum(UserRole), nullable=True
    )  # If not group-based  # Step settings
    is_required = Column(Boolean, default=True, nullable=False)
    can_escalate = Column(Boolean, default=False, nullable=False)  # Relationships
    workflow = relationship("ApprovalWorkflow", back_populates="workflow_steps")
    # approver_group = relationship("# UserGroup")  # Removed for demo simplicity  # Constraints
    __table_args__ = (
        UniqueConstraint("workflow_id", "step_number", name="uq_workflow_step_number"),
        Index("idx_workflow_steps_workflow_id", "workflow_id"),
        Index("idx_workflow_steps_approval_level", "approval_level"),
        {"extend_existing": True},
    )


class ApprovalRequest(TenantScopedWithMetadata):
    """Approval request model - tracks individual approval requests"""

    __tablename__ = "approval_requests"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Request details
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    request_type = Column(
        String(100), nullable=False
    )  # e.g., "expense", "purchase", "time_off"  # Workflow and group
    workflow_id = Column(
        UUID(as_uuid=True), ForeignKey("approval_workflows.id"), nullable=False
    )
    requester_group_id = Column(
        UUID(as_uuid=True), nullable=True
    )  # Removed FK to user_groups  # Requestor
    requester_id = Column(
        UUID(as_uuid=True), nullable=False
    )  # References users table  # Status tracking
    current_step = Column(Integer, default=1, nullable=False)
    status = Column(
        String(50), default="pending", nullable=False
    )  # pending, approved, rejected, cancelled  # Timestamps
    requested_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)  # Relationships
    account = relationship("Account", foreign_keys="[ApprovalRequest.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[ApprovalRequest.organization_id]"
    )
    workflow = relationship(
        "ApprovalWorkflow"
    )  # requester_group = relationship("# UserGroup")  # Removed for demo simplicity
    approval_decisions = relationship(
        "ApprovalDecision", back_populates="request", cascade="all, delete-orphan"
    )  # Constraints
    __table_args__ = (
        Index("idx_approval_requests_account_id", "account_id"),
        Index("idx_approval_requests_organization_id", "organization_id"),
        Index("idx_approval_requests_workflow_id", "workflow_id"),
        Index("idx_approval_requests_requester_id", "requester_id"),
        Index("idx_approval_requests_status", "status"),
        Index("idx_approval_requests_requested_at", "requested_at"),
        {"extend_existing": True},
    )


class ApprovalDecision(Base):
    """Approval decision model - tracks individual approval decisions"""

    __tablename__ = "approval_decisions"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = Column(
        UUID(as_uuid=True), ForeignKey("approval_requests.id"), nullable=False
    )  # Decision details
    step_number = Column(Integer, nullable=False)
    approval_level = Column(Enum(ApprovalLevel), nullable=False)  # Approver
    approver_id = Column(UUID(as_uuid=True), nullable=False)  # References users table
    approver_group_id = Column(
        UUID(as_uuid=True), nullable=True
    )  # Removed FK to user_groups  # Decision
    decision = Column(String(20), nullable=False)  # approved, rejected, escalated
    comments = Column(Text, nullable=True)  # Timestamps
    decided_at = Column(
        DateTime, default=datetime.utcnow, nullable=False
    )  # Relationships
    request = relationship("ApprovalRequest", back_populates="approval_decisions")
    # approver_group = relationship("# UserGroup")  # Removed for demo simplicity  # Constraints
    __table_args__ = (
        UniqueConstraint(
            "request_id",
            "step_number",
            "approver_id",
            name="uq_approval_decision_request_step_approver",
        ),
        Index("idx_approval_decisions_request_id", "request_id"),
        Index("idx_approval_decisions_approver_id", "approver_id"),
        Index("idx_approval_decisions_decision", "decision"),
        Index("idx_approval_decisions_decided_at", "decided_at"),
        {"extend_existing": True},
    )
