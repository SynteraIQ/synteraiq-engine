"""
CapEx Approval History Entity

Tracks the complete approval chain and decision history for CapEx proposals.
"""

from datetime import datetime
from typing import Optional
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    DateTime, Integer, DECIMAL, Index, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, validates

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class ApprovalAction(str):
    """Valid approval actions"""
    APPROVE = "approve"
    REJECT = "reject"
    HOLD = "hold"
    REQUEST_INFO = "request_info"
    DELEGATE = "delegate"
    ESCALATE = "escalate"
    AUTO_APPROVE = "auto_approve"
    SKIP = "skip"


class CapExApprovalHistory(BaseEntity, StandardEntityMixin):
    """
    Tracks every approval action taken on a CapEx proposal.
    
    Creates an immutable audit trail of the approval workflow including:
    - Who approved/rejected at each step
    - Notes and justifications
    - Time taken at each step
    - Delegations and escalations
    
    Production Features:
    - Immutable audit trail (no updates allowed)
    - SLA tracking for each step
    - Delegation chain tracking
    - Multi-currency amount tracking
    """
    
    __tablename__ = "capex_approval_history"
    __table_args__ = (
        Index('ix_capex_approval_proposal', 'proposal_id'),
        Index('ix_capex_approval_action', 'action'),
        Index('ix_capex_approval_step', 'proposal_id', 'step_sequence'),
        Index('ix_capex_approval_actor', 'action_by'),
        Index('ix_capex_approval_timestamp', 'action_at'),
        CheckConstraint("step_sequence > 0", name="ck_approval_positive_step"),
        CheckConstraint("sla_hours >= 0", name="ck_approval_non_negative_sla"),
    )
    
    # ========== Proposal Link ==========
    proposal_id = Column(
        UUID(as_uuid=True),
        ForeignKey('capex_proposals.id', ondelete='CASCADE'),
        nullable=False,
        comment="Link to the CapEx proposal"
    )
    
    # ========== Step Information ==========
    step_sequence = Column(
        Integer,
        nullable=False,
        comment="Order in the approval chain (1, 2, 3, etc.)"
    )
    
    step_name = Column(
        String(255),
        nullable=False,
        comment="Name of this approval step"
    )
    
    # ========== Action Details ==========
    action = Column(
        String(50),
        nullable=False,
        comment="Action taken: approve, reject, hold, etc."
    )
    
    action_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who took the action"
    )
    
    action_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        comment="When the action was taken"
    )
    
    # ========== Role and Delegation ==========
    role_required = Column(
        String(100),
        nullable=False,
        comment="Role that was required for this approval"
    )
    
    acting_role = Column(
        String(100),
        nullable=True,
        comment="Actual role of the person who approved (may differ if delegated)"
    )
    
    delegated_from = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="Original approver if this was delegated"
    )
    
    delegation_reason = Column(
        Text,
        nullable=True,
        comment="Reason for delegation"
    )
    
    # ========== Notes and Justification ==========
    notes = Column(
        Text,
        nullable=True,
        comment="Approval/rejection notes (required for rejections)"
    )
    
    conditions = Column(
        Text,
        nullable=True,
        comment="Any conditions attached to the approval"
    )
    
    # ========== Amount Information ==========
    amount_reviewed = Column(
        DECIMAL(15, 2),
        nullable=False,
        comment="Amount that was reviewed at this step"
    )
    
    amount_approved = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="Amount approved (may be less than requested)"
    )
    
    currency = Column(
        String(3),
        nullable=False,
        default="USD",
        comment="Currency of the amounts"
    )
    
    # ========== SLA Tracking ==========
    sla_hours = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Hours taken for this approval step"
    )
    
    sla_target_hours = Column(
        Integer,
        nullable=True,
        comment="Target SLA hours for this step"
    )
    
    is_sla_breached = Column(
        String(10),
        nullable=False,
        default="false",
        comment="Whether SLA was breached"
    )
    
    # ========== System Fields ==========
    notification_sent = Column(
        String(10),
        nullable=False,
        default="true",
        comment="Whether notification was sent"
    )
    
    system_notes = Column(
        Text,
        nullable=True,
        comment="System-generated notes (auto-approvals, escalations)"
    )
    
    # ========== Relationships ==========
    proposal = relationship(
        "CapExProposal",
        backref="approval_history"
    )
    
    approver = relationship(
        "User",
        foreign_keys=[action_by],
        backref="approval_actions"
    )
    
    delegator = relationship(
        "User",
        foreign_keys=[delegated_from]
    )
    
    # ========== Validations ==========
    @validates('action')
    def validate_action(self, key, value):
        """Validate action is from allowed set"""
        allowed_actions = [
            ApprovalAction.APPROVE, ApprovalAction.REJECT,
            ApprovalAction.HOLD, ApprovalAction.REQUEST_INFO,
            ApprovalAction.DELEGATE, ApprovalAction.ESCALATE,
            ApprovalAction.AUTO_APPROVE, ApprovalAction.SKIP
        ]
        if value not in allowed_actions:
            raise ValueError(f"Invalid action: {value}")
        return value
    
    @validates('notes')
    def validate_notes_required(self, key, value):
        """Ensure notes are provided for rejections"""
        if self.action == ApprovalAction.REJECT and not value:
            raise ValueError("Notes are required when rejecting")
        return value
    
    @validates('amount_approved')
    def validate_approved_amount(self, key, value):
        """Ensure approved amount doesn't exceed reviewed amount"""
        if value and self.amount_reviewed and value > self.amount_reviewed:
            raise ValueError("Approved amount cannot exceed reviewed amount")
        return value
    
    # ========== Properties ==========
    @property
    def is_final_approval(self) -> bool:
        """Check if this was the final approval"""
        return self.action == ApprovalAction.APPROVE and not self.conditions
    
    @property
    def turnaround_time_hours(self) -> float:
        """Calculate actual turnaround time"""
        if self.action_at and hasattr(self, 'created_at'):
            delta = self.action_at - self.created_at
            return delta.total_seconds() / 3600
        return 0.0
    
    @property
    def was_delegated(self) -> bool:
        """Check if this approval was delegated"""
        return self.delegated_from is not None
    
    def __repr__(self):
        return f"<CapExApprovalHistory(step={self.step_sequence}, action={self.action}, by={self.action_by})>"