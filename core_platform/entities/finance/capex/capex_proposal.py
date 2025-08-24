"""
CapEx Proposal Entity

Capital Expenditure proposal entity with multi-currency support and workflow integration.
Supports both budgeted (linked to AOP) and unbudgeted proposals.
"""

import enum
from typing import Optional, Dict, Any
from decimal import Decimal
from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    DateTime, DECIMAL, JSON, Index, UniqueConstraint, Boolean,
    CheckConstraint, text, Integer
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, validates

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import WorkspaceEntityMixin
from core_platform.entities.mixins.locked_mixin import LockedMixin


class ProposalCategory(str, enum.Enum):
    """Category of CapEx proposal"""
    BUDGETED = "budgeted"      # Linked to AOP project
    UNBUDGETED = "unbudgeted"  # Not in AOP


class ProposalStatus(str, enum.Enum):
    """Workflow status of the proposal"""
    DRAFT = "draft"
    SUBMITTED = "submitted"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    ON_HOLD = "on_hold"
    CANCELLED = "cancelled"


class CapExProposal(BaseEntity, WorkspaceEntityMixin, LockedMixin):
    """
    Capital Expenditure Proposal Entity
    
    Represents a request for capital expenditure with full multi-currency support.
    Can be linked to AOP projects (budgeted) or standalone (unbudgeted).
    - Tracks complete history of changes
    - Supports draft/published/archived lifecycle
    - Locks automatically when submitted for approval
    """
    
    # Fields that can be modified even when locked (by system/workflow)
    __allowed_when_locked__ = [
        'status', 'workflow_state', 'workflow_instance_id',
        'approved_by', 'approved_at', 'approval_notes', 'rejection_reason',
        'current_approval_step', 'next_approver_role'
    ]
    
    __tablename__ = "capex_proposals"
    __table_args__ = (
        # Unique constraints
        UniqueConstraint('workspace_id', 'proposal_no', name='uq_capex_proposal_workspace_no'),
        
        # Check constraints for data integrity
        CheckConstraint('budget_requested > 0', name='ck_capex_positive_budget'),
        CheckConstraint('exchange_rate > 0', name='ck_capex_positive_exchange'),
        CheckConstraint('budget_base > 0', name='ck_capex_positive_base'),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'pending_approval', 'approved', 'rejected', 'on_hold', 'cancelled')",
            name='ck_capex_valid_status'
        ),
        CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'critical')",
            name='ck_capex_valid_priority'
        ),
        CheckConstraint(
            "category IN ('budgeted', 'unbudgeted')",
            name='ck_capex_valid_category'
        ),
        CheckConstraint(
            "(status = 'draft' AND is_locked = false) OR (status != 'draft')",
            name='ck_capex_draft_not_locked'
        ),
        CheckConstraint(
            "(status IN ('approved', 'cancelled') AND is_locked = true) OR (status NOT IN ('approved', 'cancelled'))",
            name='ck_capex_final_locked'
        ),
        CheckConstraint(
            "submission_count >= 0",
            name='ck_capex_non_negative_submission'
        ),
        CheckConstraint(
            "(current_approval_step IS NULL AND total_approval_steps IS NULL) OR "
            "(current_approval_step IS NOT NULL AND total_approval_steps IS NOT NULL AND "
            "current_approval_step > 0 AND current_approval_step <= total_approval_steps)",
            name='ck_capex_valid_approval_progress'
        ),
        
        # Performance indexes
        Index('ix_capex_proposals_account_status', 'account_id', 'status'),
        Index('ix_capex_proposals_aop_project', 'aop_project_id'),
        Index('ix_capex_proposals_submitted_by', 'submitted_by'),
        Index('ix_capex_proposals_proposal_no', 'proposal_no'),
        Index('ix_capex_proposals_workspace', 'workspace_id'),
        
        # Partial indexes for common queries
        Index('ix_capex_pending_approval', 'workspace_id', 'status', 'priority',
              postgresql_where=text("status = 'pending_approval'")),
        Index('ix_capex_draft', 'workspace_id', 'created_by',
              postgresql_where=text("status = 'draft'")),
        Index('ix_capex_approved', 'workspace_id', 'approved_at',
              postgresql_where=text("status = 'approved'")),
        
        # Covering index for dashboard queries
        Index('ix_capex_dashboard', 'workspace_id', 'status', 'priority', 'budget_base',
              postgresql_include=['name', 'submitted_by', 'current_approval_step', 'proposal_no']),
    )
    
    # ========== Identification ==========
    proposal_no = Column(
        String(50), 
        nullable=False,
        comment="Auto-generated unique proposal number"
    )
    
    category = Column(
        String(50),
        nullable=False,
        default=ProposalCategory.BUDGETED.value,
        comment="Budgeted (linked to AOP) or Unbudgeted"
    )
    
    # Link to AOP Project (nullable for unbudgeted proposals)
    aop_project_id = Column(
        UUID(as_uuid=True),
        ForeignKey('aop_projects.id', ondelete='SET NULL'),
        nullable=True,
        comment="Reference to AOP project if budgeted"
    )
    
    # ========== Basic Information ==========
    name = Column(
        String(255),
        nullable=False,
        comment="Proposal name/title"
    )
    
    description = Column(
        Text,
        nullable=True,
        comment="Detailed description of the proposal"
    )
    
    justification = Column(
        Text,
        nullable=True,
        comment="Business justification for the expenditure"
    )
    
    payback_roi = Column(
        Text,
        nullable=True,
        comment="Payback period and ROI details"
    )
    
    # ========== Instructions ==========
    instructions = Column(
        Text,
        nullable=True,
        comment="Implementation instructions and notes for approval"
    )
    
    # ========== Workflow Status ==========
    status = Column(
        String(50),
        nullable=False,
        default=ProposalStatus.DRAFT.value,
        comment="Current workflow status"
    )
    
    submitted_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who submitted the proposal"
    )
    
    submitted_at = Column(
        DateTime,
        nullable=True,
        comment="Timestamp when proposal was submitted"
    )
    
    submission_count = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="Number of times proposal has been submitted"
    )
    
    # ========== Approval Progress Tracking ==========
    current_approval_step = Column(
        Integer,
        nullable=True,
        comment="Current step in approval workflow (1-based)"
    )
    
    total_approval_steps = Column(
        Integer,
        nullable=True,
        comment="Total number of approval steps required"
    )
    
    next_approver_role = Column(
        String(100),
        nullable=True,
        comment="Role required for next approval"
    )
    
    # ========== Multi-Currency Fields ==========
    currency = Column(
        String(3),
        nullable=False,
        default="USD",
        comment="Currency code for requested budget (ISO 4217)"
    )
    
    budget_requested = Column(
        DECIMAL(15, 2),
        nullable=False,
        comment="Budget amount in original currency"
    )
    
    exchange_rate = Column(
        DECIMAL(10, 6),
        nullable=False,
        default=Decimal("1.0"),
        comment="Exchange rate to account base currency"
    )
    
    budget_base = Column(
        DECIMAL(15, 2),
        nullable=False,
        comment="Budget amount converted to account base currency"
    )
    
    # ========== Cost Breakdown ==========
    cost_breakdown = Column(
        JSON,
        nullable=False,
        default=dict,
        comment='Cost breakdown by type and fiscal year'
    )
    
    # ========== Approval Details ==========
    approved_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who approved the proposal"
    )
    
    approved_at = Column(
        DateTime,
        nullable=True,
        comment="Timestamp when proposal was approved"
    )
    
    approval_notes = Column(
        Text,
        nullable=True,
        comment="Notes from approver"
    )
    
    rejection_reason = Column(
        Text,
        nullable=True,
        comment="Reason for rejection if rejected"
    )
    
    # ========== Additional Metadata ==========
    priority = Column(
        String(20),
        nullable=False,
        default="medium",
        comment="Priority level: low, medium, high, critical"
    )
    
    expected_completion_date = Column(
        DateTime,
        nullable=True,
        comment="Expected date for project completion"
    )
    
    vendor_details = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Vendor information if applicable"
    )
    
    # ========== Workflow Integration ==========
    workflow_definition_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workflow_definitions.id', ondelete='SET NULL'),
        nullable=True,
        comment="Reference to the specific workflow definition version used"
    )
    
    workflow_instance_id = Column(
        String(100),
        nullable=True,
        comment="External workflow engine instance ID"
    )
    
    workflow_state = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Current workflow state and metadata"
    )
    
    # ========== Audit & Compliance ==========
    audit_metadata = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Audit metadata: IP, user agent, session ID, request ID"
    )
    
    changes_history = Column(
        JSON,
        nullable=False,
        default=list,
        comment="Complete history of all changes made to this record"
    )
    
    data_classification = Column(
        String(50),
        nullable=False,
        default="internal",
        server_default="internal",
        comment="Data classification: public, internal, confidential, restricted"
    )
    
    # ========== Monitoring & Observability ==========
    trace_id = Column(
        String(64),
        nullable=True,
        comment="Distributed trace ID for request tracking"
    )
    
    performance_metrics = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Performance metrics: processing time, validation time, etc."
    )
    
    # ========== Error Handling ==========
    retry_count = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="Number of retry attempts for failed operations"
    )
    
    last_error = Column(
        Text,
        nullable=True,
        comment="Last error message if any operation failed"
    )
    
    last_error_at = Column(
        DateTime,
        nullable=True,
        comment="Timestamp of last error"
    )
    
    # ========== Relationships ==========
    aop_project = relationship(
        "AOPProject",
        back_populates="capex_proposals",
        foreign_keys=[aop_project_id]
    )
    
    workflow_definition = relationship(
        "WorkflowDefinition",
        foreign_keys=[workflow_definition_id]
    )
    
    submitter = relationship(
        "User",
        foreign_keys=[submitted_by]
    )
    
    approver = relationship(
        "User",
        foreign_keys=[approved_by]
    )
    
    # Attachments relationship
    attachments = relationship(
        "CapExAttachment",
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="CapExAttachment.uploaded_at"
    )
    
    # ========== Validations ==========
    @validates('budget_requested')
    def validate_budget_amount(self, key, value):
        """Ensure budget amount is positive"""
        if value is not None and value <= 0:
            raise ValueError("Budget requested must be greater than 0")
        return value
    
    @validates('exchange_rate')
    def validate_exchange_rate(self, key, value):
        """Ensure exchange rate is positive"""
        if value is not None and value <= 0:
            raise ValueError("Exchange rate must be greater than 0")
        return value
    
    @validates('status')
    def validate_status_transition(self, key, value):
        """Validate status transitions and handle locking"""
        if not hasattr(self, '_original_status'):
            # New record, any status is valid
            return value
        
        # Define valid transitions
        valid_transitions = {
            ProposalStatus.DRAFT: [ProposalStatus.PENDING_APPROVAL, ProposalStatus.CANCELLED],
            ProposalStatus.SUBMITTED: [ProposalStatus.PENDING_APPROVAL, ProposalStatus.DRAFT, ProposalStatus.CANCELLED],
            ProposalStatus.PENDING_APPROVAL: [ProposalStatus.APPROVED, ProposalStatus.REJECTED, ProposalStatus.ON_HOLD],
            ProposalStatus.ON_HOLD: [ProposalStatus.PENDING_APPROVAL, ProposalStatus.REJECTED, ProposalStatus.CANCELLED],
            ProposalStatus.APPROVED: [],  # Final state
            ProposalStatus.REJECTED: [ProposalStatus.DRAFT],  # Can be revised
            ProposalStatus.CANCELLED: []  # Final state
        }
        
        current_status = self._original_status if hasattr(self, '_original_status') else self.status
        if current_status and value not in valid_transitions.get(current_status, []):
            raise ValueError(f"Invalid status transition from {current_status} to {value}")
        
        # Handle locking/unlocking based on status changes
        if value == ProposalStatus.PENDING_APPROVAL and current_status == ProposalStatus.DRAFT:
            # Lock when submitting for approval
            if not self.is_locked:
                self.lock(
                    user_id=self.submitted_by or self.updated_by,
                    reason="submitted_for_approval"
                )
            # Increment submission count
            self.submission_count = (self.submission_count or 0) + 1
            self.current_approval_step = 1
            
        elif value == ProposalStatus.DRAFT and current_status == ProposalStatus.REJECTED:
            # Unlock when going back to draft after rejection
            if self.is_locked:
                self.unlock(
                    user_id=self.updated_by,
                    force=True  # Allow unlock even if locked by different user
                )
            # Reset approval tracking
            self.current_approval_step = None
            self.total_approval_steps = None
            self.next_approver_role = None
            
        elif value in [ProposalStatus.APPROVED, ProposalStatus.CANCELLED]:
            # Ensure locked for final states
            if not self.is_locked:
                self.lock(
                    user_id=self.updated_by,
                    reason=f"finalized_as_{value}"
                )
        
        return value
    
    # ========== Computed Properties ==========
    @property
    def computed_base_amount(self) -> Decimal:
        """Compute base amount from currency amount and exchange rate"""
        if self.budget_requested and self.exchange_rate:
            return self.budget_requested * self.exchange_rate
        return Decimal("0")
    
    @property
    def is_budgeted(self) -> bool:
        """Check if proposal is budgeted (linked to AOP)"""
        return self.category == ProposalCategory.BUDGETED and self.aop_project_id is not None
    
    @property
    def is_approved(self) -> bool:
        """Check if proposal is approved"""
        return self.status == ProposalStatus.APPROVED
    
    @property
    def is_editable(self) -> bool:
        """Check if proposal can be edited (only DRAFT and not locked)"""
        return self.status == ProposalStatus.DRAFT and not self.is_locked
    
    @property
    def approval_progress_percentage(self) -> float:
        """Calculate approval progress as percentage"""
        if not self.total_approval_steps or not self.current_approval_step:
            return 0.0
        return (self.current_approval_step / self.total_approval_steps) * 100
    
    @property
    def total_capex(self) -> Decimal:
        """Calculate total CapEx from cost breakdown"""
        if self.cost_breakdown and 'capex' in self.cost_breakdown:
            return sum(Decimal(str(v)) for v in self.cost_breakdown['capex'].values())
        return Decimal("0")
    
    @property
    def total_opex(self) -> Decimal:
        """Calculate total OpEx from cost breakdown"""
        if self.cost_breakdown and 'opex' in self.cost_breakdown:
            return sum(Decimal(str(v)) for v in self.cost_breakdown['opex'].values())
        return Decimal("0")
    
    @property
    def total_cost(self) -> Decimal:
        """Calculate total cost (CapEx + OpEx)"""
        return self.total_capex + self.total_opex
    
    # ========== Methods ==========
    def validate_currency_conversion(self) -> bool:
        """
        Validate that currency conversion is accurate.
        Returns True if valid, raises ValueError if not.
        """
        computed = self.computed_base_amount
        if self.budget_base:
            # Allow small tolerance for rounding
            tolerance = Decimal("0.01")
            if abs(computed - self.budget_base) > tolerance:
                raise ValueError(
                    f"Currency conversion mismatch: "
                    f"{self.budget_requested} * {self.exchange_rate} = {computed}, "
                    f"but budget_base is {self.budget_base}"
                )
        return True
    
    def generate_proposal_no(self, prefix: str = "CPX") -> str:
        """
        Generate a unique proposal number.
        Format: CPX-YYYY-MM-XXXXX
        """
        from datetime import datetime
        import random
        import string
        
        year = datetime.now().year
        month = datetime.now().month
        random_suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=5))
        
        return f"{prefix}-{year:04d}-{month:02d}-{random_suffix}"
    
    def __repr__(self):
        return f"<CapExProposal(proposal_no={self.proposal_no}, name={self.name}, status={self.status})>"