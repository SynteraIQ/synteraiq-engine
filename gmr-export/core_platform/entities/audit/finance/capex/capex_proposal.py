"""
CapEx Proposal Audit Table

Immutable audit log for all changes to CapEx proposals.
Tracks every field change with before/after values and full context.
"""

from typing import Any, Dict, List, Optional
from uuid import UUID as UUID_TYPE
from sqlalchemy import String, Text, ForeignKey, Index, Integer
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.audit.base import BaseAuditLog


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


class CapExProposalAudit(BaseAuditLog):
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
        # Performance indexes
        Index('ix_capex_audit_proposal', 'proposal_id', 'performed_at'),
        Index('ix_capex_audit_entity_time', 'entity_id', 'performed_at'),
        Index('ix_capex_audit_action', 'action', 'performed_at'),
        Index('ix_capex_audit_workspace', 'workspace_id', 'performed_at'),
        Index('ix_capex_audit_account', 'account_id', 'performed_at'),

        # Covering index for audit reports
        Index('ix_capex_audit_report', 'proposal_id', 'action', 'performed_at',
              postgresql_include=['performed_by', 'old_values', 'new_values']),

        {"comment": "Audit trail for CapEx proposal changes"}
    )

    # ========== Entity Reference (entity_id is in BaseAuditLog) ==========
    proposal_id: Mapped[UUID_TYPE] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey('capex_proposals.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
        comment="The proposal being audited"
    )

    proposal_no: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="Proposal number for reference (denormalized for performance)"
    )

    # Playbook reference (denormalized from proposal for queries)
    playbook_id: Mapped[Optional[UUID_TYPE]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey('playbooks.id', ondelete='SET NULL'),
        nullable=True,
        index=True,
        comment="Playbook reference (denormalized from proposal)"
    )

    # action is in BaseAuditLog
    action_description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Human-readable description of the action"
    )

    # ========== Additional User Context (performed_by is in BaseAuditLog) ==========
    performed_by_email: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="User email at time of action (denormalized)"
    )

    performed_role: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="User's role at time of action"
    )

    on_behalf_of: Mapped[Optional[UUID_TYPE]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="If action was performed on behalf of another user"
    )

    # session_id, request_id, ip_address, user_agent are in BaseAuditLog
    # old_values, new_values, changed_fields are in BaseAuditLog

    # ========== Business Context ==========
    workspace_id: Mapped[UUID_TYPE] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey('workspaces.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
        comment="Workspace context"
    )

    account_id: Mapped[UUID_TYPE] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey('accounts.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
        comment="Account context"
    )

    # ========== Status Tracking ==========
    old_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Previous status if status changed"
    )

    new_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="New status if status changed"
    )

    # ========== Amount Tracking ==========
    old_amount: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Previous amount details: {currency, amount, exchange_rate, base}"
    )

    new_amount: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
        comment="New amount details: {currency, amount, exchange_rate, base}"
    )

    # ========== Workflow Context ==========
    workflow_instance_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Associated workflow instance if applicable"
    )

    workflow_step: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Workflow step where action occurred"
    )

    # ========== Performance Metrics ==========
    operation_duration_ms: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Time taken for the operation in milliseconds"
    )

    validation_duration_ms: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Time taken for validation in milliseconds"
    )

    # ========== Compliance & Security ==========
    compliance_flags: Mapped[Dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        comment="Compliance markers: {sox: true, gdpr: false, etc.}"
    )

    data_classification: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="internal",
        comment="Classification at time of action"
    )

    checksum_value: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        comment="SHA-256 checksum of the audit record for tamper detection"
    )

    # ========== Error Tracking ==========
    error_code: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Error code if action failed"
    )

    error_message: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Error message if action failed"
    )

    # ========== Additional Context ==========
    tags: Mapped[List[Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        comment="Tags for categorization and search"
    )

    audit_metadata: Mapped[Dict[str, Any]] = mapped_column(
        "metadata",  # Column name in database
        JSONB,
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
            'performed_at': self.performed_at.isoformat() if self.performed_at else None,
            'old_values': self.old_values,
            'new_values': self.new_values,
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
            'timestamp': self.performed_at.isoformat() if self.performed_at else None,
            'action': self.action,
            'description': self.action_description,
            'performed_by': self.performed_by_email,
            'role': self.performed_role,
            'old_values': self.old_values,
            'new_values': self.new_values,
            'changed_fields': self.changed_fields,
            'ip_address': self.ip_address,
            'session_id': self.session_id,
            'duration_ms': self.operation_duration_ms,
            'compliance': self.compliance_flags,
            'checksum': self.checksum
        }

    def __repr__(self):
        return f"<CapExProposalAudit({self.action} on {self.proposal_no} by {self.performed_by_email} at {self.performed_at})>"
