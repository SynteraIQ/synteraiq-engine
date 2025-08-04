"""
CapEx Approval Entities - Complete approval workflow system
"""

import enum
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from ..core.base import Base, TenantScopedWithMetadata
from ..core.enums import ApprovalLevel


class ApprovalStatus(enum.Enum):
    """Approval status enumeration"""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    RETURNED = "returned"  # Returned for revisions
    ESCALATED = "escalated"
    CANCELLED = "cancelled"  # ApprovalWorkflow moved to approval_workflow.py to avoid duplication


class Approval(TenantScopedWithMetadata):
    """Individual approval instance for a CapEx proposal"""

    __tablename__ = "approvals"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Link to proposal and workflow
    proposal_id = Column(
        UUID(as_uuid=True), ForeignKey("capex_proposals.id"), nullable=False
    )
    workflow_id = Column(
        UUID(as_uuid=True), ForeignKey("approval_workflows.id"), nullable=False
    )  # Approval details
    status = Column(
        Enum(ApprovalStatus), nullable=False, default=ApprovalStatus.PENDING
    )
    level = Column(Enum(ApprovalLevel), nullable=False)
    step_order = Column(
        Integer, nullable=False
    )  # Order in workflow  # Approver information
    approver_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    approver_email = Column(
        String(255), nullable=False
    )  # Fallback if user not in system
    approver_name = Column(String(200), nullable=False)  # Decision details
    approved_at = Column(DateTime, nullable=True)
    decision_notes = Column(Text, nullable=True)
    attachments = Column(JSON, nullable=True)  # File attachments  # Escalation tracking
    escalated_at = Column(DateTime, nullable=True)
    escalated_to = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    escalation_reason = Column(String(500), nullable=True)  # Notification tracking
    notification_sent_at = Column(DateTime, nullable=True)
    reminder_count = Column(Integer, default=0)
    last_reminder_sent = Column(DateTime, nullable=True)  # Relationships
    workflow = relationship(
        "api.entities.assistants.approval_workflow.ApprovalWorkflow"
    )
    approver = relationship("User", foreign_keys=[approver_id])
    escalated_user = relationship("User", foreign_keys=[escalated_to])


class ApprovalComment(TenantScopedWithMetadata):
    """Comments on approval decisions"""

    __tablename__ = "approval_comments"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    approval_id = Column(UUID(as_uuid=True), ForeignKey("approvals.id"), nullable=False)
    commenter_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    comment = Column(Text, nullable=False)
    is_internal = Column(
        Boolean, default=False
    )  # Internal note vs external comment  # Relationships
    approval = relationship("Approval")
    commenter = relationship("User")


class ApprovalTemplate(TenantScopedWithMetadata):
    """Pre-defined approval workflow templates"""

    __tablename__ = "approval_templates"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    category = Column(
        String(100), nullable=False
    )  # IT, Equipment, Infrastructure, etc.  # Template configuration
    template_config = Column(JSON, nullable=False)
    is_system_template = Column(Boolean, default=False)
    usage_count = Column(Integer, default=0)  # Version tracking
    version = Column(String(20), default="1.0")
    is_active = Column(Boolean, default=True)


class ApprovalAudit(Base):
    """Audit trail for approval actions"""

    __tablename__ = "approval_audit"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    approval_id = Column(UUID(as_uuid=True), ForeignKey("approvals.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    action = Column(
        String(100), nullable=False
    )  # created, approved, rejected, escalated, etc.
    old_status = Column(String(50), nullable=True)
    new_status = Column(String(50), nullable=True)

    details = Column(JSON, nullable=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)

    created_at = Column(
        DateTime, default=datetime.utcnow, nullable=False
    )  # Relationships
    approval = relationship("Approval")
    user = relationship("User")
