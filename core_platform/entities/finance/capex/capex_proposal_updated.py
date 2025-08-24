"""
CapEx Proposal Entity - Updated with String Literals

Capital Expenditure proposal entity using string literals instead of enums
for better database compatibility and migration flexibility.
"""

from decimal import Decimal
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    DateTime, DECIMAL, JSON, Index, UniqueConstraint,
    CheckConstraint, text, Integer, Boolean
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, validates

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import WorkspaceEntityMixin
from core_platform.entities.mixins.locked_mixin import LockedMixin
from core_platform.constants import (
    ProposalStatus, ProposalPriority, ProposalCategory,
    PROPOSAL_STATUS_DRAFT, PROPOSAL_STATUS_PENDING_APPROVAL,
    PROPOSAL_PRIORITY_MEDIUM,
    validate_value
)


class CapExProposal(BaseEntity, WorkspaceEntityMixin, LockedMixin):
    """
    Capital Expenditure Proposal Entity
    
    Using string literals for all status/type fields for:
    - Better database migration compatibility
    - Easier backward compatibility
    - Simpler TypeScript generation
    - No enum constraints in database
    """
    
    # Fields that can be modified even when locked (by system/workflow)
    __allowed_when_locked__ = [
        'status', 'workflow_state', 'workflow_instance_id',
        'approved_by', 'approved_at', 'approval_notes', 'rejection_reason'
    ]
    
    __tablename__ = "capex_proposals"
    __table_args__ = (
        # Unique constraints
        UniqueConstraint('workspace_id', 'proposal_no', name='uq_capex_proposal_workspace_no'),
        
        # Check constraints using string values
        CheckConstraint('amount > 0', name='ck_capex_positive_amount'),
        CheckConstraint(
            "status IN ('draft', 'pending_approval', 'approved', 'rejected', 'on_hold', 'cancelled', 'withdrawn')",
            name='ck_capex_valid_status'
        ),
        CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'critical')",
            name='ck_capex_valid_priority'
        ),
        CheckConstraint(
            "category IN ('it', 'facilities', 'equipment', 'infrastructure', 'software', 'marketing', 'hr', 'other')",
            name='ck_capex_valid_category'
        ),
        CheckConstraint(
            "(status = 'draft' AND is_locked = false) OR (status != 'draft')",
            name='ck_capex_draft_not_locked'
        ),
        
        # Indexes for performance
        Index('ix_capex_proposal_status', 'status'),
        Index('ix_capex_proposal_priority', 'priority'),
        Index('ix_capex_proposal_category', 'category'),
        Index('ix_capex_proposal_fiscal_year', 'fiscal_year'),
        Index('ix_capex_proposal_submitted_at', 'submitted_at'),
        Index('ix_capex_proposal_approved_at', 'approved_at'),
        Index('ix_capex_proposal_department', 'department_id'),
        Index('ix_capex_proposal_submitted_by', 'submitted_by'),
        Index('ix_capex_proposal_aop_project', 'aop_project_id'),
        
        # Composite indexes for common queries
        Index('ix_capex_proposal_workspace_status', 'workspace_id', 'status'),
        Index('ix_capex_proposal_workspace_fiscal', 'workspace_id', 'fiscal_year'),
        Index('ix_capex_proposal_status_priority', 'status', 'priority'),
    )
    
    # ========================================================================
    # IDENTIFICATION FIELDS
    # ========================================================================
    
    proposal_no = Column(
        String(50),
        nullable=False,
        comment="Unique proposal number within workspace (e.g., CAP-2024-001)"
    )
    
    name = Column(
        String(255),
        nullable=False,
        comment="Proposal title/name"
    )
    
    description = Column(
        Text,
        nullable=True,
        comment="Detailed description of the proposal"
    )
    
    # ========================================================================
    # FINANCIAL FIELDS (Single Currency for MVP)
    # ========================================================================
    
    amount = Column(
        DECIMAL(15, 2),
        nullable=False,
        comment="Total requested amount in base currency"
    )
    
    currency = Column(
        String(3),
        nullable=False,
        server_default='INR',
        comment="Currency code (ISO 4217)"
    )
    
    cost_breakdown = Column(
        JSON,
        nullable=True,
        server_default=text("'[]'::json"),
        comment="Detailed cost breakdown as JSON array"
    )
    
    # ========================================================================
    # CATEGORIZATION & STATUS (Using String Literals)
    # ========================================================================
    
    status = Column(
        String(50),
        nullable=False,
        server_default=PROPOSAL_STATUS_DRAFT,
        comment="Proposal status (draft, pending_approval, approved, etc.)"
    )
    
    priority = Column(
        String(20),
        nullable=False,
        server_default=PROPOSAL_PRIORITY_MEDIUM,
        comment="Priority level (low, medium, high, critical)"
    )
    
    category = Column(
        String(50),
        nullable=False,
        comment="Proposal category (it, facilities, equipment, etc.)"
    )
    
    fiscal_year = Column(
        Integer,
        nullable=False,
        comment="Fiscal year for the proposal"
    )
    
    # ========================================================================
    # RELATIONSHIPS
    # ========================================================================
    
    department_id = Column(
        UUID(as_uuid=True),
        ForeignKey('departments.id', ondelete='SET NULL'),
        nullable=True,
        comment="Department making the request"
    )
    
    aop_project_id = Column(
        UUID(as_uuid=True),
        ForeignKey('aop_projects.id', ondelete='SET NULL'),
        nullable=True,
        comment="Linked AOP project for budgeted proposals"
    )
    
    # ========================================================================
    # JUSTIFICATION & DOCUMENTATION
    # ========================================================================
    
    justification = Column(
        Text,
        nullable=False,
        comment="Business justification for the expenditure"
    )
    
    roi_percentage = Column(
        DECIMAL(5, 2),
        nullable=True,
        comment="Expected ROI percentage"
    )
    
    payback_period_months = Column(
        Integer,
        nullable=True,
        comment="Expected payback period in months"
    )
    
    vendor_name = Column(
        String(255),
        nullable=True,
        comment="Preferred vendor if applicable"
    )
    
    # ========================================================================
    # WORKFLOW FIELDS
    # ========================================================================
    
    workflow_instance_id = Column(
        String(100),
        nullable=True,
        comment="Temporal workflow instance ID"
    )
    
    workflow_state = Column(
        JSON,
        nullable=True,
        server_default=text("'{}'::json"),
        comment="Current workflow state and metadata"
    )
    
    approval_level = Column(
        Integer,
        nullable=False,
        server_default='0',
        comment="Current approval level (0 = not started)"
    )
    
    total_approval_levels = Column(
        Integer,
        nullable=False,
        server_default='0',
        comment="Total approval levels required"
    )
    
    # ========================================================================
    # SUBMISSION & APPROVAL
    # ========================================================================
    
    submitted_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who submitted the proposal"
    )
    
    submitted_at = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="When proposal was submitted for approval"
    )
    
    approved_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="Final approver"
    )
    
    approved_at = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="When proposal was approved"
    )
    
    approval_notes = Column(
        Text,
        nullable=True,
        comment="Notes from approvers"
    )
    
    rejection_reason = Column(
        Text,
        nullable=True,
        comment="Reason for rejection if rejected"
    )
    
    # ========================================================================
    # DATES
    # ========================================================================
    
    expected_start_date = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="Expected project start date"
    )
    
    expected_completion_date = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="Expected project completion date"
    )
    
    actual_start_date = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="Actual project start date"
    )
    
    actual_completion_date = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="Actual project completion date"
    )
    
    # ========================================================================
    # ADDITIONAL METADATA
    # ========================================================================
    
    tags = Column(
        JSON,
        nullable=True,
        server_default=text("'[]'::json"),
        comment="Tags for categorization and search"
    )
    
    attachments = Column(
        JSON,
        nullable=True,
        server_default=text("'[]'::json"),
        comment="List of attachment references"
    )
    
    notes = Column(
        Text,
        nullable=True,
        comment="Additional notes"
    )
    
    # ========================================================================
    # RELATIONSHIPS
    # ========================================================================
    
    department = relationship(
        "Department",
        foreign_keys=[department_id],
        back_populates="capex_proposals"
    )
    
    aop_project = relationship(
        "AOPProject",
        foreign_keys=[aop_project_id],
        back_populates="capex_proposals"
    )
    
    submitter = relationship(
        "User",
        foreign_keys=[submitted_by],
        backref="submitted_proposals"
    )
    
    approver = relationship(
        "User",
        foreign_keys=[approved_by],
        backref="approved_proposals"
    )
    
    approval_history = relationship(
        "CapExApprovalHistory",
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="CapExApprovalHistory.created_at"
    )
    
    # ========================================================================
    # VALIDATION
    # ========================================================================
    
    @validates('status')
    def validate_status(self, key, value):
        """Validate status is a valid value."""
        return validate_value(value, ProposalStatus, "status")
    
    @validates('priority')
    def validate_priority(self, key, value):
        """Validate priority is a valid value."""
        return validate_value(value, ProposalPriority, "priority")
    
    @validates('category')
    def validate_category(self, key, value):
        """Validate category is a valid value."""
        return validate_value(value, ProposalCategory, "category")
    
    @validates('amount')
    def validate_amount(self, key, value):
        """Validate amount is positive."""
        if value is not None and value <= 0:
            raise ValueError("Amount must be positive")
        return value
    
    @validates('fiscal_year')
    def validate_fiscal_year(self, key, value):
        """Validate fiscal year is reasonable."""
        current_year = datetime.now().year
        if value < current_year - 1 or value > current_year + 5:
            raise ValueError(f"Fiscal year must be between {current_year - 1} and {current_year + 5}")
        return value
    
    # ========================================================================
    # PROPERTIES
    # ========================================================================
    
    @property
    def is_budgeted(self) -> bool:
        """Check if proposal is linked to an AOP project."""
        return self.aop_project_id is not None
    
    @property
    def is_approved(self) -> bool:
        """Check if proposal is approved."""
        return self.status == "approved"
    
    @property
    def is_editable(self) -> bool:
        """Check if proposal can be edited."""
        return self.status == "draft" and not self.is_locked
    
    @property
    def is_deletable(self) -> bool:
        """Check if proposal can be deleted."""
        return self.status in ["draft", "cancelled", "withdrawn"]
    
    @property
    def days_pending(self) -> Optional[int]:
        """Calculate days pending approval."""
        if self.submitted_at and self.status == "pending_approval":
            return (datetime.now(self.submitted_at.tzinfo) - self.submitted_at).days
        return None
    
    @property
    def approval_progress(self) -> float:
        """Calculate approval progress percentage."""
        if self.total_approval_levels == 0:
            return 0.0
        return (self.approval_level / self.total_approval_levels) * 100
    
    # ========================================================================
    # METHODS
    # ========================================================================
    
    def submit_for_approval(self, user_id: UUID):
        """Submit proposal for approval."""
        if self.status != "draft":
            raise ValueError(f"Cannot submit proposal in status: {self.status}")
        
        self.status = PROPOSAL_STATUS_PENDING_APPROVAL
        self.submitted_by = user_id
        self.submitted_at = datetime.now()
        self.lock(user_id, "Submitted for approval")
    
    def approve(self, user_id: UUID, notes: Optional[str] = None):
        """Approve the proposal."""
        if self.status != "pending_approval":
            raise ValueError(f"Cannot approve proposal in status: {self.status}")
        
        self.status = "approved"
        self.approved_by = user_id
        self.approved_at = datetime.now()
        self.approval_notes = notes
    
    def reject(self, user_id: UUID, reason: str):
        """Reject the proposal."""
        if self.status != "pending_approval":
            raise ValueError(f"Cannot reject proposal in status: {self.status}")
        
        self.status = "rejected"
        self.rejection_reason = reason
        self.unlock(user_id, "Rejected")
    
    def __repr__(self):
        return f"<CapExProposal {self.proposal_no}: {self.name} ({self.status})>"