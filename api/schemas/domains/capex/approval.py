from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ApprovalRequestResponse(BaseModel):
    """Response model for approval requests"""

    id: str
    workflow_id: str
    proposal_name: str
    department: str
    amount: float
    requester_name: str
    requester_email: str
    request_date: str
    due_date: Optional[str] = None
    priority: str
    status: str
    description: Optional[str] = None
    attachments: List[Dict[str, Any]] = []
    comments: List[Dict[str, Any]] = []
    approval_level: str
    current_step: int
    total_steps: int
    approvers: List[Dict[str, str]] = []


class ApprovalStatsResponse(BaseModel):
    """Response model for approval statistics"""

    total: int
    pending: int
    approved: int
    rejected: int
    expired: int
    my_pending: int
    avg_response_time: float


class ApprovalDecisionRequest(BaseModel):
    """Request model for approval decisions"""

    comments: Optional[str] = Field(
        None, description="Comments for the approval decision"
    )


class ApprovalDecisionResponse(BaseModel):
    """Response model for approval decisions"""

    id: str
    request_id: str
    step_number: int
    approval_level: str
    approver_id: str
    decision: str
    comments: Optional[str] = None
    decided_at: str
