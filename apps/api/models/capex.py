from datetime import datetime
from typing import Optional, List
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Text, 
    ForeignKey, UniqueConstraint, Index, Enum, JSON, Numeric, Date
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
import uuid
import enum

from .base import Base, TenantScopedWithMetadata


class ProjectCategory(enum.Enum):
    """CapEx project category enumeration"""
    EQUIPMENT = "equipment"
    SOFTWARE = "software"
    INFRASTRUCTURE = "infrastructure"
    BUILDING = "building"
    VEHICLE = "vehicle"
    TECHNOLOGY = "technology"
    OTHER = "other"


class RiskLevel(enum.Enum):
    """Project risk level enumeration"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AOPStatus(enum.Enum):
    """AOP Plan status enumeration"""
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ACTIVE = "active"
    CLOSED = "closed"


class ProposalStatus(enum.Enum):
    """Proposal status enumeration"""
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    CONVERTED_TO_PROJECT = "converted_to_project"


class ApprovalStatus(enum.Enum):
    """Approval status enumeration"""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class WBSStatus(enum.Enum):
    """WBS status enumeration"""
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ON_HOLD = "on_hold"
    CANCELLED = "cancelled"


class CapExApprovalThreshold(TenantScopedWithMetadata):
    """CapEx approval threshold model - defines approval levels by amount"""
    __tablename__ = "capex_approval_thresholds"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Threshold Configuration
    min_amount = Column(Numeric(15, 2), nullable=False)
    max_amount = Column(Numeric(15, 2), nullable=True)  # NULL means unlimited
    currency = Column(String(3), default="USD", nullable=False)
    
    # Approval Requirements
    required_approvals = Column(JSON, nullable=False)  # Array of approval roles
    auto_approve = Column(Boolean, default=False, nullable=False)
    
    # Additional Settings
    requires_financial_analysis = Column(Boolean, default=True, nullable=False)
    requires_risk_assessment = Column(Boolean, default=True, nullable=False)
    requires_business_case = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    account = relationship("Account", foreign_keys='[CapExApprovalThreshold.account_id]')
    organization = relationship("Organization", foreign_keys='[CapExApprovalThreshold.organization_id]')
    
    # Constraints
    __table_args__ = (
        Index('idx_capex_approval_thresholds_account_id', 'account_id'),
        Index('idx_capex_approval_thresholds_organization_id', 'organization_id'),
        Index('idx_capex_approval_thresholds_min_amount', 'min_amount'),
        Index('idx_capex_approval_thresholds_max_amount', 'max_amount'),
    )


class CapExFinancialModel(TenantScopedWithMetadata):
    """CapEx financial model - stores financial analysis parameters"""
    __tablename__ = "capex_financial_models"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Model Configuration
    model_name = Column(String(255), nullable=False)
    discount_rate = Column(Numeric(5, 2), nullable=False)  # Percentage
    tax_rate = Column(Numeric(5, 2), nullable=True)  # Percentage
    inflation_rate = Column(Numeric(5, 2), nullable=True)  # Percentage
    
    # Cash Flow Assumptions
    cash_flow_years = Column(Integer, default=5, nullable=False)
    salvage_value_percentage = Column(Numeric(5, 2), nullable=True)  # Percentage of initial cost
    
    # Risk Adjustments
    risk_premium = Column(Numeric(5, 2), nullable=True)  # Additional discount for risk
    
    # Relationships
    account = relationship("Account", foreign_keys='[CapExFinancialModel.account_id]')
    organization = relationship("Organization", foreign_keys='[CapExFinancialModel.organization_id]')
    
    # Constraints
    __table_args__ = (
        Index('idx_capex_financial_models_account_id', 'account_id'),
        Index('idx_capex_financial_models_organization_id', 'organization_id'),
        Index('idx_capex_financial_models_name', 'model_name'),
    )


# ============================================================================
# AOP PLANS MODULE
# ============================================================================

class AOPPlan(TenantScopedWithMetadata):
    """Annual Operating Plan model - strategic planning for CapEx"""
    __tablename__ = "aop_plans"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Plan Details
    plan_name = Column(String(255), nullable=False, index=True)
    plan_description = Column(Text, nullable=True)
    fiscal_year = Column(Integer, nullable=False, index=True)
    planning_period = Column(String(50), nullable=False)  # e.g., "Q1", "Q2", "Annual"
    
    # Financial Targets
    total_budget = Column(Numeric(15, 2), nullable=False)
    currency = Column(String(3), default="USD", nullable=False)
    budget_allocation = Column(JSON, nullable=True)  # Category-wise allocation
    
    # Strategic Objectives
    strategic_objectives = Column(JSON, nullable=True)  # Array of objectives
    key_priorities = Column(JSON, nullable=True)  # Priority areas
    
    # Status and Timeline
    status = Column(Enum(AOPStatus), nullable=False, default=AOPStatus.DRAFT)
    planning_start_date = Column(Date, nullable=True)
    planning_end_date = Column(Date, nullable=True)
    approval_date = Column(Date, nullable=True)
    
    # AI Assistant Tracking
    assistant_id = Column(UUID(as_uuid=True), ForeignKey("assistants.id"), nullable=True)  # AI assistant that helped create/modify
    
    # Relationships
    account = relationship("Account", foreign_keys='[AOPPlan.account_id]')
    organization = relationship("Organization", foreign_keys='[AOPPlan.organization_id]')
    assistant = relationship("Assistant", foreign_keys='[AOPPlan.assistant_id]')
    aop_items = relationship("AOPItem", back_populates="aop_plan", cascade="all, delete-orphan")
    
    # Constraints
    __table_args__ = (
        Index('idx_aop_plans_account_id', 'account_id'),
        Index('idx_aop_plans_organization_id', 'organization_id'),
        Index('idx_aop_plans_fiscal_year', 'fiscal_year'),
        Index('idx_aop_plans_status', 'status'),
        Index('idx_aop_plans_assistant_id', 'assistant_id'),
        Index('idx_aop_plans_created_at', 'created_at'),
    )


class AOPItem(TenantScopedWithMetadata):
    """AOP Item model - individual items within an AOP plan"""
    __tablename__ = "aop_items"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    aop_plan_id = Column(UUID(as_uuid=True), ForeignKey("aop_plans.id"), nullable=False)
    
    # Core/Explicit Fields
    project_no = Column(String(100), nullable=True, index=True)  # Project No.
    department = Column(String(100), nullable=True)  # Dept
    item_name = Column(String(255), nullable=False)  # Project Name
    item_description = Column(Text, nullable=True)  # Project Description
    project_type = Column(String(50), nullable=True)  # Project Type (New, Carryforward)
    nature_of_project = Column(String(100), nullable=True)  # Nature of Project
    priority_level = Column(Integer, default=1, nullable=False)  # 1 = High, 2 = Medium, 3 = Low
    io_wbs_issued = Column(Boolean, nullable=True)  # IO/WBS Issued (Yes/No)
    wbs_number = Column(String(100), nullable=True)  # WBS Number
    project_cost = Column(Numeric(15, 2), nullable=True)  # Project Cost (INR Lacs)
    category = Column(Enum(ProjectCategory), nullable=False)  # Project Category
    
    # Financial Information
    budgeted_amount = Column(Numeric(15, 2), nullable=False)
    budget_status = Column(String(50), default="budgeted", nullable=False)  # "budgeted", "unbudgeted", "partially_budgeted"
    
    # Timeline
    planned_start_date = Column(Date, nullable=True)
    planned_end_date = Column(Date, nullable=True)
    
    # Status
    status = Column(String(50), default="planned", nullable=False)
    
    # Proposal Tracking
    has_proposal = Column(Boolean, default=False, nullable=False)  # Whether a proposal has been created from this item
    proposal_count = Column(Integer, default=0, nullable=False)  # Number of proposals created from this item
    
    # AI Assistant Tracking
    assistant_id = Column(UUID(as_uuid=True), ForeignKey("assistants.id"), nullable=True)  # AI assistant that helped create/modify
    
    # Dynamic/Extra Fields
    extra_metadata = Column(JSON, nullable=True)  # All other fields from upload
    
    # Relationships
    account = relationship("Account", foreign_keys='[AOPItem.account_id]')
    organization = relationship("Organization", foreign_keys='[AOPItem.organization_id]')
    assistant = relationship("Assistant", foreign_keys='[AOPItem.assistant_id]')
    aop_plan = relationship("AOPPlan", back_populates="aop_items")
    proposals = relationship("CapExProposal", back_populates="source_aop_item")
    
    # Constraints
    __table_args__ = (
        Index('idx_aop_items_aop_plan_id', 'aop_plan_id'),
        Index('idx_aop_items_category', 'category'),
        Index('idx_aop_items_status', 'status'),
        Index('idx_aop_items_project_no', 'project_no'),
        Index('idx_aop_items_wbs_number', 'wbs_number'),
        Index('idx_aop_items_budget_status', 'budget_status'),
        Index('idx_aop_items_has_proposal', 'has_proposal'),
        Index('idx_aop_items_assistant_id', 'assistant_id'),
    )


# ============================================================================
# PROPOSALS MODULE
# ============================================================================

class CapExProposal(TenantScopedWithMetadata):
    """CapEx Proposal model - project proposals before approval"""
    __tablename__ = "capex_proposals"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Source Information
    source_aop_item_id = Column(UUID(as_uuid=True), ForeignKey("aop_items.id"), nullable=True)  # Link to AOP item if created from AOP
    proposal_source = Column(String(50), default="manual", nullable=False)  # "aop_item", "manual", "template"
    
    # Proposal Details
    proposal_title = Column(String(255), nullable=False, index=True)
    proposal_description = Column(Text, nullable=True)
    proposal_category = Column(Enum(ProjectCategory), nullable=False)
    
    # Business Case
    business_case = Column(Text, nullable=True)
    problem_statement = Column(Text, nullable=True)
    proposed_solution = Column(Text, nullable=True)
    expected_benefits = Column(Text, nullable=True)
    
    # Financial Information
    estimated_cost = Column(Numeric(15, 2), nullable=False)
    currency = Column(String(3), default="USD", nullable=False)
    expected_roi = Column(Numeric(5, 2), nullable=True)  # Percentage
    payback_period_months = Column(Integer, nullable=True)
    
    # Budget Information (if created from AOP)
    aop_budgeted_amount = Column(Numeric(15, 2), nullable=True)  # Original AOP budgeted amount
    budget_variance = Column(Numeric(15, 2), nullable=True)  # Difference between estimated and budgeted
    budget_status = Column(String(50), nullable=True)  # "within_budget", "over_budget", "under_budget"
    
    # Timeline
    proposed_start_date = Column(Date, nullable=True)
    proposed_end_date = Column(Date, nullable=True)
    timeline_months = Column(Integer, nullable=True)
    
    # Risk Assessment
    risk_level = Column(Enum(RiskLevel), nullable=True)
    risk_assessment = Column(Text, nullable=True)
    mitigation_strategy = Column(Text, nullable=True)
    
    # Status
    status = Column(Enum(ProposalStatus), nullable=False, default=ProposalStatus.DRAFT)
    
    # AI Assistant Tracking
    assistant_id = Column(UUID(as_uuid=True), ForeignKey("assistants.id"), nullable=True)  # AI assistant that helped create/modify
    
    # Additional Data
    attachments = Column(JSON, nullable=True)  # File attachments
    extra_metadata = Column(JSON, nullable=True)  # Additional proposal data
    
    # Relationships
    account = relationship("Account", foreign_keys='[CapExProposal.account_id]')
    organization = relationship("Organization", foreign_keys='[CapExProposal.organization_id]')
    assistant = relationship("Assistant", foreign_keys='[CapExProposal.assistant_id]')
    source_aop_item = relationship("AOPItem", back_populates="proposals")
    proposal_approvals = relationship("CapExApproval", back_populates="proposal", cascade="all, delete-orphan")
    
    # Constraints
    __table_args__ = (
        Index('idx_capex_proposals_account_id', 'account_id'),
        Index('idx_capex_proposals_organization_id', 'organization_id'),
        Index('idx_capex_proposals_source_aop_item_id', 'source_aop_item_id'),
        Index('idx_capex_proposals_proposal_source', 'proposal_source'),
        Index('idx_capex_proposals_category', 'proposal_category'),
        Index('idx_capex_proposals_status', 'status'),
        Index('idx_capex_proposals_estimated_cost', 'estimated_cost'),
        Index('idx_capex_proposals_budget_status', 'budget_status'),
        Index('idx_capex_proposals_assistant_id', 'assistant_id'),
        Index('idx_capex_proposals_created_at', 'created_at'),
    )


# ============================================================================
# APPROVALS MODULE
# ============================================================================

class CapExApproval(TenantScopedWithMetadata):
    """CapEx Approval model - tracks approval process for proposals and projects"""
    __tablename__ = "capex_approvals"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Approval Details
    approval_title = Column(String(255), nullable=False, index=True)
    approval_description = Column(Text, nullable=True)
    
    # Related Entities
    proposal_id = Column(UUID(as_uuid=True), ForeignKey("capex_proposals.id"), nullable=True)
    
    # Approval Process
    approval_type = Column(String(100), nullable=False)  # "proposal", "change_request"
    approval_level = Column(Integer, default=1, nullable=False)  # 1, 2, 3, etc.
    required_approvers = Column(JSON, nullable=False)  # Array of user IDs or roles
    
    # Financial Information
    amount = Column(Numeric(15, 2), nullable=False)
    currency = Column(String(3), default="USD", nullable=False)
    
    # Status and Timeline
    status = Column(Enum(ApprovalStatus), nullable=False, default=ApprovalStatus.PENDING)
    submitted_at = Column(DateTime, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    rejected_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    
    # Approval Decisions
    approval_decisions = Column(JSON, nullable=True)  # Array of individual decisions
    
    # AI Assistant Tracking
    assistant_id = Column(UUID(as_uuid=True), ForeignKey("assistants.id"), nullable=True)  # AI assistant that helped process
    
    # Relationships
    account = relationship("Account", foreign_keys='[CapExApproval.account_id]')
    organization = relationship("Organization", foreign_keys='[CapExApproval.organization_id]')
    assistant = relationship("Assistant", foreign_keys='[CapExApproval.assistant_id]')
    proposal = relationship("CapExProposal", back_populates="proposal_approvals")
    
    # Constraints
    __table_args__ = (
        Index('idx_capex_approvals_account_id', 'account_id'),
        Index('idx_capex_approvals_organization_id', 'organization_id'),
        Index('idx_capex_approvals_proposal_id', 'proposal_id'),
        Index('idx_capex_approvals_status', 'status'),
        Index('idx_capex_approvals_amount', 'amount'),
        Index('idx_capex_approvals_assistant_id', 'assistant_id'),
        Index('idx_capex_approvals_created_at', 'created_at'),
    )


# ============================================================================
# APPROVED PROJECTS MODULE
# ============================================================================

class ApprovedProject(TenantScopedWithMetadata):
    """Approved Project model - projects that have been approved and are ready for execution"""
    __tablename__ = "approved_projects"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Project Details
    project_name = Column(String(255), nullable=False, index=True)
    project_description = Column(Text, nullable=True)
    project_category = Column(Enum(ProjectCategory), nullable=False)
    
    # Approval Information
    approval_id = Column(UUID(as_uuid=True), ForeignKey("capex_approvals.id"), nullable=True)
    approved_amount = Column(Numeric(15, 2), nullable=False)
    currency = Column(String(3), default="USD", nullable=False)
    approval_date = Column(Date, nullable=False)
    
    # Execution Details
    project_manager = Column(UUID(as_uuid=True), nullable=True)  # User ID
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    timeline_months = Column(Integer, nullable=True)
    
    # Financial Tracking
    budget_allocated = Column(Numeric(15, 2), nullable=False)
    budget_spent = Column(Numeric(15, 2), default=0, nullable=False)
    budget_remaining = Column(Numeric(15, 2), nullable=False)
    
    # Status
    execution_status = Column(String(50), default="ready", nullable=False)  # ready, in_progress, completed, on_hold
    
    # Additional Data
    extra_metadata = Column(JSON, nullable=True)  # Additional project data
    
    # Relationships
    account = relationship("Account", foreign_keys='[ApprovedProject.account_id]')
    organization = relationship("Organization", foreign_keys='[ApprovedProject.organization_id]')
    approval = relationship("CapExApproval", foreign_keys='[ApprovedProject.approval_id]')
    wbs_items = relationship("WBSItem", back_populates="approved_project", cascade="all, delete-orphan")
    
    # Constraints
    __table_args__ = (
        Index('idx_approved_projects_account_id', 'account_id'),
        Index('idx_approved_projects_organization_id', 'organization_id'),
        Index('idx_approved_projects_approval_id', 'approval_id'),
        Index('idx_approved_projects_category', 'project_category'),
        Index('idx_approved_projects_execution_status', 'execution_status'),
        Index('idx_approved_projects_approval_date', 'approval_date'),
    )


# ============================================================================
# IO / WBS TRACKER MODULE
# ============================================================================

class WBSItem(TenantScopedWithMetadata):
    """Work Breakdown Structure Item model - tracks project execution"""
    __tablename__ = "wbs_items"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    approved_project_id = Column(UUID(as_uuid=True), ForeignKey("approved_projects.id"), nullable=False)
    
    # WBS Details
    wbs_code = Column(String(50), nullable=False, index=True)  # e.g., "1.1", "1.2.1"
    item_name = Column(String(255), nullable=False)
    item_description = Column(Text, nullable=True)
    
    # Hierarchy
    parent_wbs_id = Column(UUID(as_uuid=True), ForeignKey("wbs_items.id"), nullable=True)
    level = Column(Integer, default=1, nullable=False)  # Hierarchy level
    
    # Financial Information
    budgeted_amount = Column(Numeric(15, 2), nullable=False)
    actual_amount = Column(Numeric(15, 2), default=0, nullable=False)
    committed_amount = Column(Numeric(15, 2), default=0, nullable=False)
    
    # Timeline
    planned_start_date = Column(Date, nullable=True)
    planned_end_date = Column(Date, nullable=True)
    actual_start_date = Column(Date, nullable=True)
    actual_end_date = Column(Date, nullable=True)
    
    # Progress Tracking
    progress_percentage = Column(Numeric(5, 2), default=0, nullable=False)  # 0-100%
    status = Column(Enum(WBSStatus), nullable=False, default=WBSStatus.PLANNED)
    
    # Resource Assignment
    assigned_to = Column(UUID(as_uuid=True), nullable=True)  # User ID
    resource_hours = Column(Numeric(10, 2), nullable=True)  # Planned hours
    
    # Additional Data
    extra_metadata = Column(JSON, nullable=True)  # Additional WBS data
    
    # Relationships
    account = relationship("Account", foreign_keys='[WBSItem.account_id]')
    organization = relationship("Organization", foreign_keys='[WBSItem.organization_id]')
    approved_project = relationship("ApprovedProject", back_populates="wbs_items")
    parent_wbs = relationship("WBSItem", remote_side=[id])
    child_wbs_items = relationship("WBSItem", back_populates="parent_wbs")
    
    # Constraints
    __table_args__ = (
        Index('idx_wbs_items_approved_project_id', 'approved_project_id'),
        Index('idx_wbs_items_wbs_code', 'wbs_code'),
        Index('idx_wbs_items_parent_wbs_id', 'parent_wbs_id'),
        Index('idx_wbs_items_status', 'status'),
        Index('idx_wbs_items_assigned_to', 'assigned_to'),
    )


class InvestmentOrder(TenantScopedWithMetadata):
    """Investment Order model - tracks financial commitments and spending"""
    __tablename__ = "investment_orders"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # IO Details
    io_number = Column(String(50), nullable=False, unique=True, index=True)
    io_title = Column(String(255), nullable=False)
    io_description = Column(Text, nullable=True)
    
    # Related Entities
    approved_project_id = Column(UUID(as_uuid=True), ForeignKey("approved_projects.id"), nullable=True)
    wbs_item_id = Column(UUID(as_uuid=True), ForeignKey("wbs_items.id"), nullable=True)
    
    # Financial Information
    order_amount = Column(Numeric(15, 2), nullable=False)
    currency = Column(String(3), default="USD", nullable=False)
    committed_amount = Column(Numeric(15, 2), default=0, nullable=False)
    spent_amount = Column(Numeric(15, 2), default=0, nullable=False)
    
    # Vendor Information
    vendor_name = Column(String(255), nullable=True)
    vendor_id = Column(String(100), nullable=True)
    purchase_order_number = Column(String(100), nullable=True)
    
    # Timeline
    order_date = Column(Date, nullable=False)
    expected_delivery_date = Column(Date, nullable=True)
    actual_delivery_date = Column(Date, nullable=True)
    
    # Status
    status = Column(String(50), default="draft", nullable=False)  # draft, submitted, approved, ordered, received, closed
    
    # Additional Data
    extra_metadata = Column(JSON, nullable=True)  # Additional IO data
    
    # Relationships
    account = relationship("Account", foreign_keys='[InvestmentOrder.account_id]')
    organization = relationship("Organization", foreign_keys='[InvestmentOrder.organization_id]')
    approved_project = relationship("ApprovedProject", foreign_keys='[InvestmentOrder.approved_project_id]')
    wbs_item = relationship("WBSItem", foreign_keys='[InvestmentOrder.wbs_item_id]')
    
    # Constraints
    __table_args__ = (
        Index('idx_investment_orders_account_id', 'account_id'),
        Index('idx_investment_orders_organization_id', 'organization_id'),
        Index('idx_investment_orders_approved_project_id', 'approved_project_id'),
        Index('idx_investment_orders_wbs_item_id', 'wbs_item_id'),
        Index('idx_investment_orders_status', 'status'),
        Index('idx_investment_orders_order_date', 'order_date'),
    ) 