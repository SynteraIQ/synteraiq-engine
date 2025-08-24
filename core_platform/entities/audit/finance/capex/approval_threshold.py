"""
Approval Threshold Audit Table

Tracks all changes to approval threshold configurations.
Critical for compliance and understanding approval routing changes.
"""

from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    DateTime, JSON, Index, CheckConstraint, Integer, DECIMAL
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity


class ThresholdAuditAction(str):
    """Types of threshold audit actions"""
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    ACTIVATE = "activate"
    DEACTIVATE = "deactivate"
    AMOUNT_CHANGE = "amount_change"
    ROLE_CHANGE = "role_change"
    SLA_CHANGE = "sla_change"
    DELEGATION_CHANGE = "delegation_change"


class ApprovalThresholdAudit(BaseEntity):
    """
    Immutable audit log for approval threshold configuration changes.
    
    Critical for:
    - Understanding why approvals were routed certain ways
    - Compliance with financial controls
    - Detecting unauthorized configuration changes
    - Historical analysis of approval patterns
    """
    
    __tablename__ = "approval_threshold_audits"
    __table_args__ = (
        # Immutability constraint
        CheckConstraint(
            "created_at = updated_at",
            name="ck_threshold_audit_immutable"
        ),
        
        # Performance indexes
        Index('ix_threshold_audit_threshold', 'threshold_id', 'created_at'),
        Index('ix_threshold_audit_workspace', 'workspace_id', 'created_at'),
        Index('ix_threshold_audit_action', 'action', 'created_at'),
        Index('ix_threshold_audit_user', 'performed_by', 'created_at'),
        
        # Covering index for compliance reports
        Index('ix_threshold_audit_compliance', 'workspace_id', 'action', 'created_at',
              postgresql_include=['performed_by', 'change_summary']),
    )
    
    # ========== Entity Reference ==========
    threshold_id = Column(
        UUID(as_uuid=True),
        ForeignKey('approval_thresholds.id', ondelete='CASCADE'),
        nullable=False,
        comment="The threshold being audited"
    )
    
    # ========== Context ==========
    workspace_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workspaces.id', ondelete='CASCADE'),
        nullable=False,
        comment="Workspace where threshold applies"
    )
    
    account_id = Column(
        UUID(as_uuid=True),
        ForeignKey('accounts.id', ondelete='CASCADE'),
        nullable=False,
        comment="Account context"
    )
    
    # ========== Action Details ==========
    action = Column(
        String(50),
        nullable=False,
        comment="Type of change made"
    )
    
    change_summary = Column(
        Text,
        nullable=False,
        comment="Human-readable summary of the change"
    )
    
    # ========== User Context ==========
    performed_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who made the change"
    )
    
    performed_by_email = Column(
        String(255),
        nullable=True,
        comment="User email at time of change"
    )
    
    performed_role = Column(
        String(100),
        nullable=True,
        comment="User's role at time of change"
    )
    
    approval_required = Column(
        String(100),
        nullable=True,
        comment="Approval role that was required for this change"
    )
    
    approved_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="Who approved this configuration change"
    )
    
    # ========== Amount Range Changes ==========
    old_min_amount = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="Previous minimum amount"
    )
    
    new_min_amount = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="New minimum amount"
    )
    
    old_max_amount = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="Previous maximum amount"
    )
    
    new_max_amount = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="New maximum amount"
    )
    
    currency = Column(
        String(3),
        nullable=False,
        default="USD",
        comment="Currency for amounts"
    )
    
    # ========== Role Changes ==========
    old_approval_role = Column(
        String(50),
        nullable=True,
        comment="Previous approval role"
    )
    
    new_approval_role = Column(
        String(50),
        nullable=True,
        comment="New approval role"
    )
    
    old_approval_level = Column(
        Integer,
        nullable=True,
        comment="Previous approval level"
    )
    
    new_approval_level = Column(
        Integer,
        nullable=True,
        comment="New approval level"
    )
    
    # ========== SLA Changes ==========
    old_sla_hours = Column(
        Integer,
        nullable=True,
        comment="Previous SLA in hours"
    )
    
    new_sla_hours = Column(
        Integer,
        nullable=True,
        comment="New SLA in hours"
    )
    
    # ========== Complete Change Tracking ==========
    field_changes = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="All field changes: {field: {old: x, new: y}}"
    )
    
    previous_config = Column(
        JSON,
        nullable=True,
        comment="Complete previous configuration"
    )
    
    new_config = Column(
        JSON,
        nullable=True,
        comment="Complete new configuration"
    )
    
    # ========== Impact Analysis ==========
    affected_proposals_count = Column(
        Integer,
        nullable=True,
        comment="Number of proposals affected by this change"
    )
    
    affected_proposals = Column(
        JSON,
        nullable=False,
        default=list,
        comment="List of proposal IDs affected"
    )
    
    # ========== Compliance ==========
    change_reason = Column(
        Text,
        nullable=True,
        comment="Business reason for the change"
    )
    
    change_ticket = Column(
        String(50),
        nullable=True,
        comment="Change management ticket reference"
    )
    
    compliance_review = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Compliance review details"
    )
    
    risk_assessment = Column(
        String(20),
        nullable=True,
        comment="Risk level: low, medium, high, critical"
    )
    
    # ========== Session Context ==========
    session_id = Column(
        String(128),
        nullable=True,
        comment="User session ID"
    )
    
    request_id = Column(
        String(128),
        nullable=True,
        comment="Request ID for tracing"
    )
    
    ip_address = Column(
        String(45),
        nullable=True,
        comment="Client IP address"
    )
    
    # ========== Validation ==========
    validation_errors = Column(
        JSON,
        nullable=True,
        comment="Any validation errors encountered"
    )
    
    warnings = Column(
        JSON,
        nullable=True,
        comment="Warning messages generated"
    )
    
    # ========== Relationships ==========
    threshold = relationship(
        "ApprovalThreshold",
        backref="audit_logs"
    )
    
    performer = relationship(
        "User",
        foreign_keys=[performed_by]
    )
    
    approver = relationship(
        "User",
        foreign_keys=[approved_by]
    )
    
    # ========== Properties ==========
    @property
    def is_critical_change(self) -> bool:
        """Check if this is a critical configuration change"""
        # Amount changes over 50% are critical
        if self.old_min_amount and self.new_min_amount:
            change_pct = abs((self.new_min_amount - self.old_min_amount) / self.old_min_amount)
            if change_pct > 0.5:
                return True
        
        # Role changes to/from senior roles are critical
        critical_roles = ['cfo', 'ceo', 'board']
        if self.old_approval_role in critical_roles or self.new_approval_role in critical_roles:
            return True
        
        # Deactivation is critical
        if self.action == ThresholdAuditAction.DEACTIVATE:
            return True
        
        return self.risk_assessment == 'critical'
    
    @property
    def requires_notification(self) -> bool:
        """Check if this change requires notification"""
        return (
            self.is_critical_change or 
            self.affected_proposals_count > 0 or
            self.action in [ThresholdAuditAction.DELETE, ThresholdAuditAction.DEACTIVATE]
        )
    
    def to_compliance_report(self) -> Dict[str, Any]:
        """
        Format for compliance reporting.
        
        Returns:
            Dictionary suitable for compliance reports
        """
        return {
            'timestamp': self.created_at.isoformat() if self.created_at else None,
            'action': self.action,
            'summary': self.change_summary,
            'performed_by': self.performed_by_email,
            'approved_by': self.approved_by,
            'change_ticket': self.change_ticket,
            'risk_level': self.risk_assessment,
            'amount_change': {
                'old_range': f"{self.old_min_amount}-{self.old_max_amount}",
                'new_range': f"{self.new_min_amount}-{self.new_max_amount}"
            } if self.old_min_amount else None,
            'role_change': {
                'old': self.old_approval_role,
                'new': self.new_approval_role
            } if self.old_approval_role else None,
            'affected_proposals': self.affected_proposals_count,
            'compliance_review': self.compliance_review
        }
    
    def __repr__(self):
        return f"<ApprovalThresholdAudit({self.action} by {self.performed_by_email} at {self.created_at})>"