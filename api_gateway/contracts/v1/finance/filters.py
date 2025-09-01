"""
Finance Module Filter Contracts

Specific filters for finance entities that extend BaseListFilters.
"""

from typing import Optional
from uuid import UUID
from pydantic import Field
from datetime import datetime

from api_gateway.contracts.v1.common.pagination import BaseListFilters


class ProposalFilters(BaseListFilters):
    """Filters specific to CapEx Proposals."""
    status: Optional[str] = Field(None, description="Filter by status (draft, submitted, approved, rejected)")
    category: Optional[str] = Field(None, description="Filter by category (budgeted, unbudgeted)")
    priority: Optional[str] = Field(None, description="Filter by priority (low, medium, high, critical)")
    department_id: Optional[UUID] = Field(None, description="Filter by department")
    aop_project_id: Optional[UUID] = Field(None, description="Filter by AOP project")
    fiscal_year: Optional[str] = Field(None, description="Filter by fiscal year")
    min_amount: Optional[float] = Field(None, ge=0, description="Minimum amount")
    max_amount: Optional[float] = Field(None, ge=0, description="Maximum amount")
    submitted_after: Optional[datetime] = Field(None, description="Submitted after date")
    submitted_before: Optional[datetime] = Field(None, description="Submitted before date")
    has_attachments: Optional[bool] = Field(None, description="Has attachments")
    workflow_status: Optional[str] = Field(None, description="Workflow execution status")


class AOPProjectFilters(BaseListFilters):
    """Filters specific to AOP Projects."""
    status: Optional[str] = Field(None, description="Filter by status (draft, active, closed)")
    department_id: Optional[UUID] = Field(None, description="Filter by department")
    fiscal_year: Optional[str] = Field(None, description="Filter by fiscal year")
    has_budget: Optional[bool] = Field(None, description="Has allocated budget")
    min_budget: Optional[float] = Field(None, ge=0, description="Minimum budget")
    max_budget: Optional[float] = Field(None, ge=0, description="Maximum budget")
    has_proposals: Optional[bool] = Field(None, description="Has associated proposals")


class ApprovalFilters(BaseListFilters):
    """Filters specific to Approvals."""
    status: Optional[str] = Field(None, description="Filter by status (pending, approved, rejected)")
    approver_id: Optional[UUID] = Field(None, description="Filter by approver")
    proposal_id: Optional[UUID] = Field(None, description="Filter by proposal")
    level: Optional[int] = Field(None, ge=1, le=10, description="Approval level")
    approved_after: Optional[datetime] = Field(None, description="Approved after date")
    approved_before: Optional[datetime] = Field(None, description="Approved before date")