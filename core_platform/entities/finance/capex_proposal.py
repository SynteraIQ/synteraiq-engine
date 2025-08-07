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
    Column, String, Text, Enum, ForeignKey, 
    DateTime, DECIMAL, JSON, Index, UniqueConstraint, Boolean
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, validates

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import TenantScopedMixin, SoftDeleteMixin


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


class CapExProposal(BaseEntity, TenantScopedMixin, SoftDeleteMixin):
    """
    Capital Expenditure Proposal Entity
    
    Represents a request for capital expenditure with full multi-currency support.
    Can be linked to AOP projects (budgeted) or standalone (unbudgeted).
    """
    
    __tablename__ = "capex_proposals"
    __table_args__ = (
        Index('ix_capex_proposals_account_status', 'account_id', 'status'),
        Index('ix_capex_proposals_aop_project', 'aop_project_id'),
        Index('ix_capex_proposals_submitted_by', 'submitted_by'),
        Index('ix_capex_proposals_proposal_no', 'proposal_no'),
        UniqueConstraint('account_id', 'proposal_no', name='uq_capex_proposal_no_per_account'),
    )
    
    # ========== Identification ==========
    proposal_no = Column(
        String(50), 
        nullable=False,
        comment="Auto-generated unique proposal number"
    )
    
    category = Column(
        Enum(ProposalCategory),
        nullable=False,
        default=ProposalCategory.BUDGETED,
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
    
    # ========== Workflow Status ==========
    status = Column(
        Enum(ProposalStatus),
        nullable=False,
        default=ProposalStatus.DRAFT,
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
    
    # ========== Multi-Currency Fields ==========
    budget_requested_currency = Column(
        String(3),
        nullable=False,
        default="USD",
        comment="Currency code for requested budget (ISO 4217)"
    )
    
    exchange_rate = Column(
        DECIMAL(10, 6),
        nullable=False,
        default=Decimal("1.0"),
        comment="Exchange rate to account base currency"
    )
    
    budget_requested_in_currency = Column(
        DECIMAL(15, 2),
        nullable=False,
        comment="Budget amount in original currency"
    )
    
    budget_requested_in_base = Column(
        DECIMAL(15, 2),
        nullable=False,
        comment="Budget amount converted to account base currency"
    )
    
    # ========== Cost Breakdown ==========
    cost_breakdown = Column(
        JSON,
        nullable=False,
        default=dict,
        comment='Cost breakdown by type and fiscal year, e.g. {"capex": {"FY26": 50000}, "opex": {"FY26": 5000, "FY27": 3000}}'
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
    department_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workspaces.id', ondelete='SET NULL'),
        nullable=True,
        comment="Department/workspace requesting the CapEx"
    )
    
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
    workflow_instance_id = Column(
        String(100),
        nullable=True,
        comment="External workflow engine instance ID (e.g., Temporal)"
    )
    
    workflow_state = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Current workflow state and metadata"
    )
    
    # ========== Relationships ==========
    aop_project = relationship(
        "AOPProject",
        back_populates="capex_proposals",
        foreign_keys=[aop_project_id]
    )
    
    submitter = relationship(
        "User",
        foreign_keys=[submitted_by],
        back_populates="submitted_proposals"
    )
    
    approver = relationship(
        "User",
        foreign_keys=[approved_by],
        back_populates="approved_proposals"
    )
    
    department = relationship(
        "Workspace",
        foreign_keys=[department_id],
        back_populates="capex_proposals"
    )
    
    attachment_records = relationship(
        "CapExProposalAttachment",
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="CapExProposalAttachment.uploaded_at.desc()"
    )
    
    # ========== Validations ==========
    @validates('budget_requested_in_currency')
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
        """Validate status transitions"""
        if not hasattr(self, '_original_status'):
            # New record, any status is valid
            return value
        
        # Define valid transitions
        valid_transitions = {
            ProposalStatus.DRAFT: [ProposalStatus.SUBMITTED, ProposalStatus.CANCELLED],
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
        
        return value
    
    # ========== Computed Properties ==========
    @property
    def computed_base_amount(self) -> Decimal:
        """Compute base amount from currency amount and exchange rate"""
        if self.budget_requested_in_currency and self.exchange_rate:
            return self.budget_requested_in_currency * self.exchange_rate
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
        """Check if proposal can be edited (only DRAFT)"""
        return self.status == ProposalStatus.DRAFT
    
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
    
    @property
    def has_attachments(self) -> bool:
        """Check if proposal has any attachments"""
        if hasattr(self, 'attachment_records'):
            return len(self.attachment_records) > 0
        return False
    
    @property
    def attachment_count(self) -> int:
        """Get count of attachments"""
        if hasattr(self, 'attachment_records'):
            return len(self.attachment_records)
        return 0
    
    @property
    def primary_sow(self):
        """Get primary Statement of Work attachment"""
        if hasattr(self, 'attachment_records'):
            for attachment in self.attachment_records:
                if attachment.file_type == "sow" and attachment.is_primary:
                    return attachment
        return None
    
    @property
    def primary_estimate(self):
        """Get primary estimate/quote attachment"""
        if hasattr(self, 'attachment_records'):
            for attachment in self.attachment_records:
                if attachment.file_type == "estimate" and attachment.is_primary:
                    return attachment
        return None
    
    # ========== Methods ==========
    def validate_currency_conversion(self) -> bool:
        """
        Validate that currency conversion is accurate.
        Returns True if valid, raises ValueError if not.
        """
        computed = self.computed_base_amount
        if self.budget_requested_in_base:
            # Allow small tolerance for rounding
            tolerance = Decimal("0.01")
            if abs(computed - self.budget_requested_in_base) > tolerance:
                raise ValueError(
                    f"Currency conversion mismatch: "
                    f"{self.budget_requested_in_currency} * {self.exchange_rate} = {computed}, "
                    f"but budget_requested_in_base is {self.budget_requested_in_base}"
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
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert entity to dictionary for serialization"""
        return {
            'id': str(self.id) if self.id else None,
            'proposal_no': self.proposal_no,
            'category': self.category.value if self.category else None,
            'aop_project_id': str(self.aop_project_id) if self.aop_project_id else None,
            'name': self.name,
            'description': self.description,
            'justification': self.justification,
            'payback_roi': self.payback_roi,
            'status': self.status.value if self.status else None,
            'submitted_by': str(self.submitted_by) if self.submitted_by else None,
            'submitted_at': self.submitted_at.isoformat() if self.submitted_at else None,
            'budget_requested_currency': self.budget_requested_currency,
            'exchange_rate': float(self.exchange_rate) if self.exchange_rate else None,
            'budget_requested_in_currency': float(self.budget_requested_in_currency) if self.budget_requested_in_currency else None,
            'budget_requested_in_base': float(self.budget_requested_in_base) if self.budget_requested_in_base else None,
            'cost_breakdown': self.cost_breakdown,
            'department_id': str(self.department_id) if self.department_id else None,
            'priority': self.priority,
            'total_capex': float(self.total_capex),
            'total_opex': float(self.total_opex),
            'total_cost': float(self.total_cost),
            'is_budgeted': self.is_budgeted,
            'is_approved': self.is_approved,
            'is_editable': self.is_editable,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
    
    def __repr__(self):
        return f"<CapExProposal(proposal_no={self.proposal_no}, name={self.name}, status={self.status})>"