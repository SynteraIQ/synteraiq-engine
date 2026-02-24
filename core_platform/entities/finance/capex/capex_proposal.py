"""
CapEx Proposal Entity

Capital Expenditure proposal entity with multi-currency support and workflow integration.
Supports both budgeted (linked to AOP) and unbudgeted proposals.
"""

import random
import string
from decimal import Decimal
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    Column, String, Text, ForeignKey,
    DateTime, DECIMAL, JSON, Index, UniqueConstraint,
    CheckConstraint, text, Integer
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, validates

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import WorkspaceEntityMixin
from core_platform.entities.mixins.locked_mixin import LockedMixin
from core_platform.constants import (
    ProposalStatus,
    ProposalPriority,
    validate_value
)

# Import string constants from core_platform.constants
from core_platform.constants import (
    PROPOSAL_STATUS_DRAFT,
    PROPOSAL_STATUS_PENDING_APPROVAL,
    PROPOSAL_STATUS_APPROVED,
    PROPOSAL_STATUS_REJECTED,
    PROPOSAL_STATUS_ON_HOLD,
    PROPOSAL_STATUS_CANCELLED,
    PROPOSAL_PRIORITY_LOW,
    PROPOSAL_PRIORITY_MEDIUM,
    PROPOSAL_PRIORITY_HIGH,
    PROPOSAL_PRIORITY_CRITICAL
)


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
        # Workflow Status Fields (System Updates)
        'status',
        'workflow_state',
        'workflow_run_id',
        'workflow_definition_id',

        # Submission Fields (System Updates)
        'submitted_by',
        'submitted_at',
        'submission_count',

        # Approval Fields (System Updates)
        'approved_by',
        'approved_at',
        'approval_notes',
        'rejection_reason',

        # Lock Management (System Updates)
        'is_locked',
        'locked_at',
        'locked_by',
        'lock_reason',
        'lock_timeout',
    ]

    __tablename__ = "capex_proposals"
    __table_args__ = (
        # Unique constraints
        UniqueConstraint('workspace_id', 'proposal_no', name='uq_capex_proposal_workspace_no'),

        # Check constraints for data integrity
        CheckConstraint('amount > 0', name='ck_capex_positive_amount'),
        CheckConstraint(
            "status IN ('draft', 'pending_approval', 'approved', 'rejected', 'on_hold', 'cancelled', 'withdrawn', 'failed')",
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

        # Performance indexes
        Index('ix_capex_proposals_account_status', 'account_id', 'status'),
        Index('ix_capex_proposals_aop_project', 'aop_project_id'),
        Index('ix_capex_proposals_department', 'department_id'),
        Index('ix_capex_proposals_fiscal_year', 'fiscal_year'),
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
        Index('ix_capex_dashboard', 'workspace_id', 'status', 'priority', 'amount',
              postgresql_include=['name', 'submitted_by', 'proposal_no']),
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
        default="budgeted",
        comment="Budgeted (linked to AOP) or Unbudgeted"
    )

    # Cross-utilization fields
    cross_util_type = Column(
        String(20),
        nullable=True,
        comment="Cross-utilization type: internal | external | none"
    )

    budget_shortfall = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="Budget shortfall amount for cross-utilization (in account's default currency unit)"
    )

    cross_util_initiator_selections = Column(
        JSONB,
        nullable=True,
        comment="Initiator's project selections for internal cross-util (JSON array with amounts in account currency unit)"
    )

    # Playbook reference (which playbook's workflow/rules to use)
    playbook_id = Column(
        UUID(as_uuid=True),
        ForeignKey('playbooks.id', ondelete='CASCADE'),
        nullable=False,
        comment="Playbook that defines workflow and approval rules"
    )

    # Link to AOP Project (nullable for unbudgeted proposals)
    aop_project_id = Column(
        UUID(as_uuid=True),
        ForeignKey('aop_projects.id', ondelete='SET NULL'),
        nullable=True,
        comment="Reference to AOP project if budgeted"
    )

    # Link to parent proposal when created from approval amount revision (linked workflow)
    parent_proposal_id = Column(
        UUID(as_uuid=True),
        ForeignKey('capex_proposals.id', ondelete='SET NULL'),
        nullable=True,
        comment="Parent proposal ID when this is a revision created from final approver's approved_amount override"
    )

    # Department that initiated the proposal
    department_id = Column(
        UUID(as_uuid=True),
        ForeignKey('departments.id', ondelete='SET NULL'),
        nullable=True,
        comment="Department initiating the proposal"
    )

    # Fiscal year for the proposal
    fiscal_year = Column(
        Integer,
        nullable=False,
        comment="Fiscal year for this proposal"
    )

    # ========== Basic Information ==========
    name = Column(
        String(255),
        nullable=False,
        comment="Proposal name"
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

    # ========== Notes for Approval ==========
    notes_for_approval = Column(
        Text,
        nullable=True,
        comment="Special notes or instructions for approvers"
    )

    # ========== Project Management Fields ==========
    pm_name = Column(
        String(255),
        nullable=True,
        comment="Project Manager name"
    )

    proposed_start_date = Column(
        DateTime,
        nullable=True,
        comment="Proposed project start date"
    )

    proposed_end_date = Column(
        DateTime,
        nullable=True,
        comment="Proposed project end date"
    )

    total_budget = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="Total project budget (uses same currency as amount field)"
    )

    # ========== Workflow Status ==========
    status = Column(
        String(50),
        nullable=False,
        default=PROPOSAL_STATUS_DRAFT,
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

    # ========== Budget Fields ==========
    amount = Column(
        DECIMAL(15, 2),
        nullable=False,
        comment="Budget amount requested (in account's base currency)"
    )

    currency = Column(
        String(10),
        nullable=False,
        default="Lacs",
        comment="Currency code for the budget amount (ISO 4217)"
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


    # ========== Workflow Integration ==========
    workflow_definition_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workflow_definitions.id', ondelete='SET NULL'),
        nullable=True,
        comment="Reference to the specific workflow definition version used"
    )

    workflow_run_id = Column(
        UUID(as_uuid=True),
        nullable=True,
        comment="ID of the workflow run handling this proposal"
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

    parent_proposal = relationship(
        "CapExProposal",
        remote_side="CapExProposal.id",
        foreign_keys=[parent_proposal_id],
        backref="child_revisions"
    )

    department = relationship(
        "Department",
        foreign_keys=[department_id]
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

    # Cross-utilization request relationship (viewonly)
    cross_util_request = relationship(
        "CrossUtilizationRequest",
        primaryjoin="and_(foreign(CapExProposal.id)==CrossUtilizationRequest.triggering_entity_id, "
                    "CrossUtilizationRequest.triggering_entity_type=='CapExProposal')",
        uselist=False,
        viewonly=True,
        lazy="selectin"
    )

    # ========== Validations ==========
    @validates('amount')
    def validate_amount(self, key, value) -> Any:
        """Ensure amount is positive"""
        if value is not None and value <= 0:
            raise ValueError("Amount must be greater than 0")
        return value

    @validates('status')
    def validate_status(self, key, value) -> Any:
        """Ensure status is valid"""
        return validate_value(value, ProposalStatus, "status")

    @validates('priority')
    def validate_priority(self, key, value) -> Any:
        """Ensure priority is valid"""
        return validate_value(value, ProposalPriority, "priority")

    @validates('category')
    def validate_category(self, key, value) -> Any:
        """Ensure category is valid"""
        valid_categories = ['budgeted', 'unbudgeted']
        if value and value not in valid_categories:
            raise ValueError(f"Invalid category: {value}")
        return value

    @validates('fiscal_year')
    def validate_fiscal_year(self, key, value) -> Any:
        """Ensure fiscal year is reasonable"""
        if value is not None:
            if value < 2020 or value > 2100:
                raise ValueError(f"Fiscal year must be between 2020 and 2100: {value}")
        return value

    @validates('currency')
    def validate_currency(self, key, value) -> Any:
        """Ensure currency is a valid ISO 4217 code or custom unit"""
        if value is not None:
            # Common currency codes and custom units
            common_currencies = [
                'USD', 'EUR', 'GBP', 'JPY', 'CHF', 'CAD', 'AUD', 'CNY', 'INR', 'BRL',
                'MXN', 'SGD', 'HKD', 'NOK', 'SEK', 'DKK', 'PLN', 'CZK', 'HUF', 'RUB',
                'ZAR', 'KRW', 'THB', 'MYR', 'IDR', 'PHP', 'VND', 'TRY', 'AED', 'SAR',
                'Lacs', 'CR'  # Added custom units for Indian currency notation
            ]
            value = value.upper()
            if len(value) > 10:  # Adjusted length check to allow custom units
                raise ValueError(f"Currency code must be 3-10 characters: {value}")
            if value not in common_currencies:
                # Log warning but don't fail - allow less common currencies
                pass
        return value

    # ========== Computed Properties ==========

    @property
    def is_budgeted(self) -> bool:
        """Check if proposal is budgeted (linked to AOP)"""
        return bool(self.category == 'budgeted' and self.aop_project_id is not None)

    @property
    def is_approved(self) -> bool:
        """Check if proposal is approved"""
        return bool(self.status == PROPOSAL_STATUS_APPROVED)

    @property
    def is_editable(self) -> bool:
        """Check if proposal can be edited (only DRAFT and not locked)"""
        return bool(self.status == PROPOSAL_STATUS_DRAFT and self.is_locked is False)

    @property
    def is_cross_util(self) -> bool:
        """Check if this proposal requires cross-utilization workflow"""
        return bool(self.cross_util_type in ['internal', 'external'])


    @property
    def total_capex(self) -> Decimal:
        """Calculate total CapEx from cost breakdown"""
        if self.cost_breakdown and isinstance(self.cost_breakdown, dict):
            capex_data = self.cost_breakdown.get('capex', {})
            if isinstance(capex_data, dict):
                return sum(Decimal(str(v)) for v in capex_data.values() if v is not None)
        return Decimal(0)

    @property
    def total_opex(self) -> Decimal:
        """Calculate total OpEx from cost breakdown"""
        if self.cost_breakdown and isinstance(self.cost_breakdown, dict):
            opex_data = self.cost_breakdown.get('opex', {})
            if isinstance(opex_data, dict):
                return sum(Decimal(str(v)) for v in opex_data.values() if v is not None)
        return Decimal(0)

    @property
    def total_cost(self) -> Decimal:
        """Calculate total cost (CapEx + OpEx)"""
        return self.total_capex + self.total_opex

    # ========== Methods ==========
    def can_transition_to(self, new_status: str) -> bool:
        """
        Check if transition to new status is allowed.
        This is just validation - actual transition logic should be in service.
        """
        valid_transitions = {
            PROPOSAL_STATUS_DRAFT: [PROPOSAL_STATUS_PENDING_APPROVAL, PROPOSAL_STATUS_CANCELLED],
            'submitted': [PROPOSAL_STATUS_PENDING_APPROVAL, PROPOSAL_STATUS_DRAFT, PROPOSAL_STATUS_CANCELLED],
            PROPOSAL_STATUS_PENDING_APPROVAL: [PROPOSAL_STATUS_APPROVED, PROPOSAL_STATUS_REJECTED, PROPOSAL_STATUS_ON_HOLD],
            PROPOSAL_STATUS_ON_HOLD: [PROPOSAL_STATUS_PENDING_APPROVAL, PROPOSAL_STATUS_REJECTED, PROPOSAL_STATUS_CANCELLED],
            PROPOSAL_STATUS_APPROVED: [],  # Final state
            PROPOSAL_STATUS_REJECTED: [PROPOSAL_STATUS_DRAFT],  # Can be revised
            PROPOSAL_STATUS_CANCELLED: []  # Final state
        }

        current = self.status if isinstance(self.status, str) else self.status.value
        allowed = valid_transitions.get(current, [])
        return new_status in allowed

    def generate_proposal_no(self, prefix: str = "CPX") -> str:
        """
        Generate a unique proposal number.
        Format: CPX-YYYY-MM-XXXXX
        """
        year = datetime.now().year
        month = datetime.now().month
        random_suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=5))

        return f"{prefix}-{year:04d}-{month:02d}-{random_suffix}"

    def __repr__(self) -> Any:
        return f"<CapExProposal(proposal_no={self.proposal_no}, name={self.name}, status={self.status})>"
