"""
CapEx Models

This module contains SQLAlchemy models for CapEx (Capital Expenditure) proposals,
AOP (Annual Operating Plan) projects, and related functionality using TenantScopedWithMetadata pattern.
"""

from datetime import datetime
from typing import Optional, List
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Text, 
    ForeignKey, UniqueConstraint, Index, Enum, JSON, Numeric
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
import uuid
import enum

from .base import Base, TenantScopedWithMetadata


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
    """CapEx approval status"""
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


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


class AOPProject(TenantScopedWithMetadata):
    """
    Annual Operating Plan Project model - represents budgeted projects from Excel imports.
    These are reference data for CapEx decisions and represent the approved budget.
    """
    __tablename__ = "aop_projects"
    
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
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_by = Column(UUID(as_uuid=True), nullable=True)
    
    # Relationships
    account = relationship("Account", foreign_keys='[AOPProject.account_id]')
    organization = relationship("Organization", foreign_keys='[AOPProject.organization_id]')
    capex_proposals = relationship("CapExProposal", back_populates="aop_project")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('account_id', 'organization_id', 'project_name', 'fiscal_year', name='uq_aop_project_account_org_name_year'),
        Index('idx_aop_project_name_dept', 'project_name', 'department'),
        Index('idx_aop_fiscal_year', 'fiscal_year'),
        Index('idx_aop_is_active', 'is_active'),
        Index('idx_aop_created_at', 'created_at'),
        Index('idx_aop_import_batch', 'import_batch_id'),
        {'extend_existing': True}
    )


class CapExProposal(TenantScopedWithMetadata):
    """
    CapEx Proposal model - represents actual capital expenditure proposals/requests.
    These are the actual requests that need approval and can be linked to AOP projects.
    """
    __tablename__ = "capex_proposals"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    proposal_id = Column(String(50), unique=True, nullable=False, index=True)
    
    # Proposal Details
    project_name = Column(String(255), nullable=False, index=True)
    department = Column(String(100), nullable=False, index=True)
    amount = Column(Numeric(15, 2), nullable=False)
    description = Column(Text, nullable=True)
    
    # Link to AOP Project (optional - for approved budget items)
    aop_project_id = Column(UUID(as_uuid=True), ForeignKey("aop_projects.id"), nullable=True)
    
    # Project Classification
    project_type = Column(Enum(ProjectType), nullable=True)
    category = Column(String(100), nullable=True)
    risk_level = Column(Enum(RiskLevel), nullable=True)
    
    # Timeline and Planning
    timeline_months = Column(Integer, nullable=True)
    start_date = Column(DateTime, nullable=True)
    end_date = Column(DateTime, nullable=True)
    
    # Processing Results (JSON storage for agent results)
    validation_result = Column(JSON, nullable=True)
    budget_result = Column(JSON, nullable=True)
    aop_match_result = Column(JSON, nullable=True)
    overall_status = Column(String(50), nullable=True)
    
    # Approval
    approval_level = Column(Enum(ApprovalLevel), nullable=True)
    approval_status = Column(Enum(ApprovalStatus), default=ApprovalStatus.DRAFT, nullable=False)
    
    # Analysis and Recommendations
    recommendations = Column(JSON, nullable=True)
    compliance_notes = Column(Text, nullable=True)
    business_case = Column(Text, nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_by = Column(UUID(as_uuid=True), nullable=True)
    
    # Relationships
    account = relationship("Account", foreign_keys='[CapExProposal.account_id]')
    organization = relationship("Organization", foreign_keys='[CapExProposal.organization_id]')
    aop_project = relationship("AOPProject", back_populates="capex_proposals")
    approvals = relationship("CapExApproval", back_populates="proposal", cascade="all, delete-orphan")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('account_id', 'organization_id', 'proposal_id', name='uq_capex_proposal_account_org_id'),
        Index('idx_capex_proposal_id', 'proposal_id'),
        Index('idx_capex_project_name', 'project_name'),
        Index('idx_capex_department', 'department'),
        Index('idx_capex_status', 'approval_status'),
        Index('idx_capex_amount', 'amount'),
        Index('idx_capex_created_at', 'created_at'),
        Index('idx_capex_aop_project', 'aop_project_id'),
        {'extend_existing': True}
    )


class CapExApproval(TenantScopedWithMetadata):
    """CapEx Approval model - manages approval workflow for proposals"""
    __tablename__ = "capex_approvals"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Proposal Reference
    proposal_id = Column(UUID(as_uuid=True), ForeignKey("capex_proposals.id"), nullable=False)
    
    # Approval Details
    approver_id = Column(UUID(as_uuid=True), nullable=False)
    approver_name = Column(String(255), nullable=False)
    approval_level = Column(Enum(ApprovalLevel), nullable=False)
    status = Column(Enum(ApprovalStatus), nullable=False)
    
    # Approval Content
    comments = Column(Text, nullable=True)
    conditions = Column(Text, nullable=True)
    approved_amount = Column(Numeric(15, 2), nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    account = relationship("Account", foreign_keys='[CapExApproval.account_id]')
    organization = relationship("Organization", foreign_keys='[CapExApproval.organization_id]')
    proposal = relationship("CapExProposal", back_populates="approvals")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('account_id', 'organization_id', 'proposal_id', 'approval_level', name='uq_capex_approval_account_org_level'),
        Index('idx_approval_proposal_id', 'proposal_id'),
        Index('idx_approval_status', 'status'),
        Index('idx_approval_level', 'approval_level'),
        Index('idx_approval_created_at', 'created_at'),
        {'extend_existing': True}
    )
