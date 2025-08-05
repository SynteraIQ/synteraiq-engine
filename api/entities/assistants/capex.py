"""
CapEx Models

This module contains SQLAlchemy models for CapEx (Capital Expenditure) proposals,
AOP (Annual Operating Plan) projects, and related functionality using TenantScopedWithMetadata pattern.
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


class ProjectType(enum.Enum):
    """CapEx project type enumeration"""

    EQUIPMENT = "equipment"
    SOFTWARE = "software"
    INFRASTRUCTURE = "infrastructure"
    BUILDING = "building"
    VEHICLE = "vehicle"
    TECHNOLOGY = "technology"
    RENOVATION = "renovation"
    OTHER = "other"


class ApprovalStatus(enum.Enum):
    """Simplified CapEx approval status for Temporal-driven workflow"""
    
    # Core workflow states
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    IN_REVIEW = "IN_REVIEW"
    HOLD = "HOLD"  # Proposal on hold with specific reason
    AWAITING_INFO = "AWAITING_INFO"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    REVISION_REQUIRED = "REVISION_REQUIRED"
    WITHDRAWN = "WITHDRAWN"
    EXPIRED = "EXPIRED"


class HoldReason(enum.Enum):
    """Reasons for holding a proposal"""
    
    SCHEDULE_MEETING = "SCHEDULE_MEETING"
    MORE_INFO_REQUIRED = "MORE_INFO_REQUIRED"
    BUDGET_CLARIFICATION = "BUDGET_CLARIFICATION"
    TECHNICAL_REVIEW = "TECHNICAL_REVIEW"
    COMPLIANCE_REVIEW = "COMPLIANCE_REVIEW"
    EXECUTIVE_REVIEW = "EXECUTIVE_REVIEW"


class ApprovalLevel(enum.Enum):
    """Approval level for CapEx requests"""

    AUTO = "auto"
    MANAGER = "manager"
    DIRECTOR = "director"
    EXECUTIVE = "executive"


class RiskLevel(enum.Enum):
    """Risk level for CapEx projects"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ProjectPriority(enum.Enum):
    """Project priority levels"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    URGENT = "urgent"


class ProjectStatus(enum.Enum):
    """Project status enumeration"""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    IN_PROGRESS = "in_progress"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    ON_HOLD = "on_hold"


class AOPStatus(enum.Enum):
    """AOP (Annual Operating Plan) status enumeration"""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    ACTIVE = "active"
    COMPLETED = "completed"


class ProposalStatus(enum.Enum):
    """Proposal status enumeration"""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"


class WBSStatus(enum.Enum):
    """WBS (Work Breakdown Structure) status enumeration"""

    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ON_HOLD = "on_hold"
    CANCELLED = "cancelled"
    DELAYED = "delayed"


class AOPProject(TenantScopedWithMetadata):
    """
    Annual Operating Plan Project model - represents budgeted projects from Excel imports.
    These are reference data for CapEx decisions and represent the approved budget.
    """

    __tablename__ = "aop_projects"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Project Details (from Excel import)
    project_name = Column(String(255), nullable=False, index=True)
    department = Column(String(100), nullable=False, index=True)
    budget_amount = Column(Numeric(15, 2), nullable=False)
    project_type = Column(Enum(ProjectType), nullable=True)

    # Excel Import Metadata
    excel_row_number = Column(Integer, nullable=True)  # Track which row from Excel
    excel_sheet_name = Column(String(100), nullable=True)  # Track which sheet
    import_batch_id = Column(String(50), nullable=True)  # Track import batch

    # Additional Details
    description = Column(Text, nullable=True)
    fiscal_year = Column(Integer, nullable=True)
    priority = Column(String(50), nullable=True)

    # Status
    is_active = Column(Boolean, default=True, nullable=False)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)

    # Relationships
    account = relationship("Account", foreign_keys="[AOPProject.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[AOPProject.organization_id]"
    )
    capex_proposals = relationship("CapExProposal", back_populates="aop_project")

    # Constraints
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "organization_id",
            "project_name",
            "fiscal_year",
            name="uq_aop_project_account_org_name_year",
        ),
        Index("idx_aop_project_name_dept", "project_name", "department"),
        Index("idx_aop_fiscal_year", "fiscal_year"),
        Index("idx_aop_is_active", "is_active"),
        Index("idx_aop_created_at", "created_at"),
        Index("idx_aop_import_batch", "import_batch_id"),
        {"extend_existing": True},
    )


class CapExProposal(TenantScopedWithMetadata):
    """
    CapEx Proposal model - represents actual capital expenditure proposals/requests.
    These are the actual requests that need approval and can be linked to AOP projects.
    """

    __tablename__ = "capex_proposals"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    proposal_id = Column(
        String(50), unique=True, nullable=False, index=True
    )  # Proposal Details
    project_name = Column(String(255), nullable=False, index=True)
    department = Column(String(100), nullable=False, index=True)
    amount = Column(Numeric(15, 2), nullable=False)
    description = Column(
        Text, nullable=True
    )  # Link to AOP Project (optional - for approved budget items)
    aop_project_id = Column(
        UUID(as_uuid=True), ForeignKey("aop_projects.id"), nullable=True
    )  # Project Classification
    project_type = Column(Enum(ProjectType), nullable=True)
    category = Column(String(100), nullable=True)
    risk_level = Column(Enum(RiskLevel), nullable=True)  # Timeline and Planning
    timeline_months = Column(Integer, nullable=True)
    start_date = Column(DateTime, nullable=True)
    end_date = Column(
        DateTime, nullable=True
    )  # Processing Results (JSON storage for agent results)
    validation_result = Column(JSON, nullable=True)
    budget_result = Column(JSON, nullable=True)
    aop_match_result = Column(JSON, nullable=True)
    overall_status = Column(String(50), nullable=True)  # Approval
    approval_level = Column(Enum(ApprovalLevel), nullable=True)
    approval_status = Column(
        Enum(ApprovalStatus), default=ApprovalStatus.DRAFT, nullable=False
    )
    # Temporal workflow tracking
    workflow_id = Column(String(255), nullable=True)
    workflow_run_id = Column(String(255), nullable=True)
    current_step = Column(Integer, default=0, nullable=False)
    total_steps = Column(Integer, nullable=True)
    current_approver = Column(String(255), nullable=True)
    
    # Status context fields
    hold_reason = Column(Enum(HoldReason), nullable=True)  # Specific hold reason
    hold_notes = Column(Text, nullable=True)  # Additional hold details
    awaiting_info_reason = Column(Text, nullable=True)
    revision_notes = Column(Text, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    
    # Timestamps
    submitted_at = Column(DateTime, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    rejected_at = Column(DateTime, nullable=True)
    status_changed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    status_changed_by = Column(String(255), nullable=True)  # Analysis and Recommendations
    recommendations = Column(JSON, nullable=True)
    compliance_notes = Column(Text, nullable=True)
    business_case = Column(Text, nullable=True)  # Financial Analysis
    expected_roi = Column(Numeric(5, 2), nullable=True)  # ROI percentage
    cost_details = Column(JSON, nullable=True)  # Detailed cost breakdown
    attachments = Column(JSON, nullable=True)  # File attachments  # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)  # Relationships
    account = relationship("Account", foreign_keys="[CapExProposal.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[CapExProposal.organization_id]"
    )
    aop_project = relationship("AOPProject", back_populates="capex_proposals")
    approvals = relationship(
        "CapExApproval", back_populates="proposal", cascade="all, delete-orphan"
    )  # Constraints
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "organization_id",
            "proposal_id",
            name="uq_capex_proposal_account_org_id",
        ),
        Index("idx_capex_proposal_id", "proposal_id"),
        Index("idx_capex_project_name", "project_name"),
        Index("idx_capex_department", "department"),
        Index("idx_capex_status", "approval_status"),
        Index("idx_capex_amount", "amount"),
        Index("idx_capex_created_at", "created_at"),
        Index("idx_capex_aop_project", "aop_project_id"),
        {"extend_existing": True},
    )


class CapExApproval(TenantScopedWithMetadata):
    """CapEx Approval model - manages approval workflow for proposals"""

    __tablename__ = "capex_approvals"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Proposal Reference
    proposal_id = Column(
        UUID(as_uuid=True), ForeignKey("capex_proposals.id"), nullable=False
    )  # Approval Details
    approver_id = Column(UUID(as_uuid=True), nullable=False)
    approver_name = Column(String(255), nullable=False)
    approval_level = Column(Enum(ApprovalLevel), nullable=False)  # Approval Content
    comments = Column(Text, nullable=True)
    conditions = Column(Text, nullable=True)
    approved_amount = Column(Numeric(15, 2), nullable=True)  # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )  # Relationships
    account = relationship("Account", foreign_keys="[CapExApproval.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[CapExApproval.organization_id]"
    )
    proposal = relationship("CapExProposal", back_populates="approvals")  # Constraints
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "organization_id",
            "proposal_id",
            "approver_id",
            name="uq_capex_approval_account_org_proposal_approver",
        ),
        Index("idx_capex_approval_proposal", "proposal_id"),
        Index("idx_capex_approval_approver", "approver_id"),
        Index("idx_capex_approval_created_at", "created_at"),
        {"extend_existing": True},
    )


class CapExProject(TenantScopedWithMetadata):
    """CapEx Project model - represents approved and executed projects"""

    __tablename__ = "capex_projects"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Project Details
    project_name = Column(String(255), nullable=False, index=True)
    project_description = Column(Text, nullable=True)
    project_category = Column(Enum(ProjectType), nullable=True)
    business_case = Column(Text, nullable=True)  # Financial Information
    total_cost = Column(Numeric(15, 2), nullable=False)
    currency = Column(String(3), default="USD", nullable=False)
    expected_roi = Column(Numeric(5, 2), nullable=True)  # Percentage
    payback_period_months = Column(Integer, nullable=True)
    annual_savings = Column(Numeric(15, 2), nullable=True)  # Timeline
    start_date = Column(DateTime, nullable=True)
    end_date = Column(DateTime, nullable=True)
    timeline_months = Column(Integer, nullable=True)  # Risk Assessment
    risk_level = Column(Enum(RiskLevel), nullable=True)
    risk_assessment = Column(Text, nullable=True)
    mitigation_strategy = Column(Text, nullable=True)  # Status and Progress
    status = Column(
        Enum(ProjectStatus), default=ProjectStatus.DRAFT, nullable=False
    )  # Financial Analysis Results
    npv = Column(Numeric(15, 2), nullable=True)  # Net Present Value
    irr = Column(Numeric(5, 2), nullable=True)  # Internal Rate of Return
    payback_period = Column(
        Numeric(5, 2), nullable=True
    )  # Payback period in years  # Attachments and Metadata
    attachments = Column(JSON, nullable=True)  # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)  # Relationships
    account = relationship("Account", foreign_keys="[CapExProject.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[CapExProject.organization_id]"
    )
    # Relationships to workflows are managed via workflow_id foreign key in proposals
    
    # Constraints
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "organization_id",
            "project_name",
            name="uq_capex_project_account_org_name",
        ),
        Index("idx_capex_project_status", "status"),
        Index("idx_capex_project_category", "project_category"),
        Index("idx_capex_project_created_at", "created_at"),
        {"extend_existing": True},
    )


class CapExBudgetAllocation(TenantScopedWithMetadata):
    """CapEx Budget Allocation model - manages budget allocations for projects"""

    __tablename__ = "capex_budget_allocations"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id = Column(
        UUID(as_uuid=True), ForeignKey("capex_projects.id"), nullable=False
    )  # Budget Details
    budget_category = Column(String(100), nullable=False)
    allocated_amount = Column(Numeric(15, 2), nullable=False)
    description = Column(Text, nullable=True)  # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)  # Relationships
    account = relationship("Account", foreign_keys="[CapExBudgetAllocation.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[CapExBudgetAllocation.organization_id]"
    )
    project = relationship("CapExProject")  # Constraints
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "organization_id",
            "project_id",
            "budget_category",
            name="uq_capex_budget_allocation_account_org_project_category",
        ),
        Index("idx_capex_budget_allocation_project", "project_id"),
        Index("idx_capex_budget_allocation_category", "budget_category"),
        Index("idx_capex_budget_allocation_created_at", "created_at"),
        {"extend_existing": True},
    )


class CapExApprovalThreshold(TenantScopedWithMetadata):
    """CapEx Approval Threshold model - manages approval thresholds for different amounts"""

    __tablename__ = "capex_approval_thresholds"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Threshold Details
    min_amount = Column(Numeric(15, 2), nullable=False)
    max_amount = Column(Numeric(15, 2), nullable=True)  # NULL means no upper limit
    currency = Column(String(3), default="USD", nullable=False)  # Approval Requirements
    required_approvals = Column(JSON, nullable=False)  # List of approval levels
    auto_approve = Column(
        Boolean, default=False, nullable=False
    )  # Analysis Requirements
    requires_financial_analysis = Column(Boolean, default=True, nullable=False)
    requires_risk_assessment = Column(Boolean, default=True, nullable=False)
    requires_business_case = Column(Boolean, default=True, nullable=False)  # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)  # Relationships
    account = relationship(
        "Account", foreign_keys="[CapExApprovalThreshold.account_id]"
    )
    organization = relationship(
        "Organization", foreign_keys="[CapExApprovalThreshold.organization_id]"
    )  # Constraints
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "organization_id",
            "min_amount",
            "max_amount",
            name="uq_capex_approval_threshold_account_org_amount_range",
        ),
        Index("idx_capex_approval_threshold_min_amount", "min_amount"),
        Index("idx_capex_approval_threshold_max_amount", "max_amount"),
        Index("idx_capex_approval_threshold_created_at", "created_at"),
        {"extend_existing": True},
    )


class CapExFinancialModel(TenantScopedWithMetadata):
    """CapEx Financial Model - manages financial analysis parameters"""

    __tablename__ = "capex_financial_models"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Model Details
    model_name = Column(String(255), nullable=False)
    discount_rate = Column(Numeric(5, 2), nullable=False)  # Percentage
    tax_rate = Column(Numeric(5, 2), nullable=True)  # Percentage
    inflation_rate = Column(Numeric(5, 2), nullable=True)  # Percentage
    cash_flow_years = Column(Integer, default=5, nullable=False)
    salvage_value_percentage = Column(Numeric(5, 2), nullable=True)  # Percentage
    risk_premium = Column(Numeric(5, 2), nullable=True)  # Percentage  # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)  # Relationships
    account = relationship("Account", foreign_keys="[CapExFinancialModel.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[CapExFinancialModel.organization_id]"
    )  # Constraints
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "organization_id",
            "model_name",
            name="uq_capex_financial_model_account_org_name",
        ),
        Index("idx_capex_financial_model_name", "model_name"),
        Index("idx_capex_financial_model_created_at", "created_at"),
        {"extend_existing": True},
    )
