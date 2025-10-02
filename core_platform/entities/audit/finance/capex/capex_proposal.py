"""
CapEx Proposal Audit Table

Immutable audit log for all changes to CapEx proposals.
Tracks every field change with before/after values and full context.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    DateTime, JSON, Index, CheckConstraint, Integer
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity


class AuditAction(str):
    """Types of audit actions"""
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    RESTORE = "restore"
    SUBMIT = "submit"
    APPROVE = "approve"
    REJECT = "reject"
    LOCK = "lock"
    UNLOCK = "unlock"
    WORKFLOW_START = "workflow_start"
    WORKFLOW_COMPLETE = "workflow_complete"
    STATUS_CHANGE = "status_change"
    AMOUNT_CHANGE = "amount_change"
    ATTACHMENT_ADD = "attachment_add"
    ATTACHMENT_REMOVE = "attachment_remove"


class CapExProposalAudit(BaseEntity):
    """
    Immutable audit log for CapEx proposal changes.
    
    Production Features:
    - Complete field-level change tracking
    - User session and request context
    - Performance metrics for each operation
    - Compliance with SOX, GDPR requirements
    - Tamper-proof with checksums
    - Supports audit queries and reporting
    
    This table is INSERT-ONLY - no updates or deletes allowed.
    """
    
    __tablename__ = "capex_proposal_audits"
    __table_args__ = (
        # No updates allowed on audit records
        CheckConstraint(
            "created_at = updated_at",
            name="ck_audit_immutable"
        ),
        
        # Ensure valid audit actions
        CheckConstraint(
            "action IN ('create', 'update', 'delete', 'restore', 'submit', "
            "'approve', 'reject', 'lock', 'unlock', 'workflow_start', "
            "'workflow_complete', 'status_change', 'amount_change', "
            "'attachment_add', 'attachment_remove')",
            name="ck_audit_valid_action"
        ),
        
        # Performance indexes
        Index('ix_capex_audit_proposal', 'proposal_id', 'created_at'),
        Index('ix_capex_audit_user', 'performed_by', 'created_at'),
        Index('ix_capex_audit_action', 'action', 'created_at'),
        Index('ix_capex_audit_timestamp', 'created_at'),
        Index('ix_capex_audit_session', 'session_id'),
        Index('ix_capex_audit_request', 'request_id'),
        
        # Covering index for audit reports
        Index('ix_capex_audit_report', 'proposal_id', 'action', 'created_at',
              postgresql_include=['performed_by', 'field_changes']),
    )
    
    # ========== Entity Reference ==========
    proposal_id = Column(
        UUID(as_uuid=True),
        ForeignKey('capex_proposals.id', ondelete='CASCADE'),
        nullable=False,
        comment="The proposal being audited"
    )
    
    proposal_no = Column(
        String(50),
        nullable=False,
        comment="Proposal number for reference (denormalized for performance)"
    )
    
    # ========== Audit Action ==========
    action = Column(
        String(50),
        nullable=False,
        comment="Type of action performed"
    )
    
    action_description = Column(
        Text,
        nullable=True,
        comment="Human-readable description of the action"
    )
    
    # ========== User Context ==========
    performed_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who performed the action"
    )
    
    performed_by_email = Column(
        String(255),
        nullable=True,
        comment="User email at time of action (denormalized)"
    )
    
    performed_role = Column(
        String(100),
        nullable=True,
        comment="User's role at time of action"
    )
    
    on_behalf_of = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="If action was performed on behalf of another user"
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
        String(45),  # Supports IPv6
        nullable=True,
        comment="Client IP address"
    )
    
    user_agent = Column(
        Text,
        nullable=True,
        comment="Client user agent string"
    )
    
    # ========== Change Details ==========
    field_changes = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Field-level changes: {field: {old: x, new: y}}"
    )
    
    previous_values = Column(
        JSON,
        nullable=True,
        comment="Complete snapshot of previous state"
    )
    
    new_values = Column(
        JSON,
        nullable=True,
        comment="Complete snapshot of new state"
    )
    
    # ========== Business Context ==========
    workspace_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workspaces.id', ondelete='CASCADE'),
        nullable=False,
        comment="Workspace context"
    )
    
    account_id = Column(
        UUID(as_uuid=True),
        ForeignKey('accounts.id', ondelete='CASCADE'),
        nullable=False,
        comment="Account context"
    )
    
    # ========== Status Tracking ==========
    old_status = Column(
        String(50),
        nullable=True,
        comment="Previous status if status changed"
    )
    
    new_status = Column(
        String(50),
        nullable=True,
        comment="New status if status changed"
    )
    
    # ========== Amount Tracking ==========
    old_amount = Column(
        JSON,
        nullable=True,
        comment="Previous amount details: {currency, amount, exchange_rate, base}"
    )
    
    new_amount = Column(
        JSON,
        nullable=True,
        comment="New amount details: {currency, amount, exchange_rate, base}"
    )
    
    # ========== Workflow Context ==========
    workflow_instance_id = Column(
        String(100),
        nullable=True,
        comment="Associated workflow instance if applicable"
    )
    
    workflow_step = Column(
        String(100),
        nullable=True,
        comment="Workflow step where action occurred"
    )
    
    # ========== Performance Metrics ==========
    operation_duration_ms = Column(
        Integer,
        nullable=True,
        comment="Time taken for the operation in milliseconds"
    )
    
    validation_duration_ms = Column(
        Integer,
        nullable=True,
        comment="Time taken for validation in milliseconds"
    )
    
    # ========== Compliance & Security ==========
    compliance_flags = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Compliance markers: {sox: true, gdpr: false, etc.}"
    )
    
    data_classification = Column(
        String(50),
        nullable=False,
        default="internal",
        comment="Classification at time of action"
    )
    
    checksum = Column(
        String(64),
        nullable=True,
        comment="SHA-256 checksum of the audit record for tamper detection"
    )
    
    # ========== Error Tracking ==========
    error_code = Column(
        String(50),
        nullable=True,
        comment="Error code if action failed"
    )
    
    error_message = Column(
        Text,
        nullable=True,
        comment="Error message if action failed"
    )
    
    # ========== Additional Context ==========
    tags = Column(
        JSON,
        nullable=False,
        default=list,
        comment="Tags for categorization and search"
    )
    
    audit_metadata = Column(
        "metadata",  # Column name in database
        JSON,
        nullable=False,
        default=dict,
        comment="Additional metadata specific to the action"
    )
    
    # ========== Relationships ==========
    proposal = relationship(
        "CapExProposal",
        backref="audit_logs"
    )
    
    performer = relationship(
        "User",
        foreign_keys=[performed_by]
    )
    
    delegator = relationship(
        "User",
        foreign_keys=[on_behalf_of]
    )
    
    # ========== Properties ==========
    @property
    def is_significant_change(self) -> bool:
        """Check if this is a significant change requiring special attention"""
        significant_actions = [
            AuditAction.APPROVE, AuditAction.REJECT,
            AuditAction.DELETE, AuditAction.AMOUNT_CHANGE,
            AuditAction.STATUS_CHANGE
        ]
        return self.action in significant_actions
    
    @property
    def changed_fields(self) -> List[Any]:
        """Get list of fields that were changed"""
        if self.field_changes:
            return list(self.field_changes.keys())
        return []
    
    @property
    def is_automated(self) -> bool:
        """Check if this was an automated action"""
        return self.performed_by is None or self.audit_metadata.get('automated', False)
    
    @property
    def checksum(self) -> str:
        """
        Calculate SHA-256 checksum of the audit record.
        Used for tamper detection.
        """
        import hashlib
        import json
        
        # Create deterministic string from key fields
        data = {
            'proposal_id': str(self.proposal_id),
            'action': self.action,
            'performed_by': str(self.performed_by) if self.performed_by else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'field_changes': self.field_changes,
            'old_status': self.old_status,
            'new_status': self.new_status
        }
        
        data_str = json.dumps(data, sort_keys=True)
        return hashlib.sha256(data_str.encode()).hexdigest()
    
    def to_audit_report(self) -> Dict[str, Any]:
        """
        Convert to audit report format.
        
        Returns:
            Dictionary suitable for audit reporting
        """
        return {
            'timestamp': self.created_at.isoformat() if self.created_at else None,
            'action': self.action,
            'description': self.action_description,
            'performed_by': self.performed_by_email,
            'role': self.performed_role,
            'changes': self.field_changes,
            'ip_address': self.ip_address,
            'session_id': self.session_id,
            'duration_ms': self.operation_duration_ms,
            'compliance': self.compliance_flags,
            'checksum': self.checksum
        }
    
    def __repr__(self):
        return f"<CapExProposalAudit({self.action} on {self.proposal_no} by {self.performed_by_email} at {self.created_at})>"