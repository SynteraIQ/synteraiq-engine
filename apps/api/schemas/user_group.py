from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, validator
from uuid import UUID
from enum import Enum

from .enums import UserRole


class GroupType(str, Enum):
    DEPARTMENT = "department"
    TEAM = "team"
    PROJECT = "project"
    APPROVAL_WORKFLOW = "approval_workflow"
    CUSTOM = "custom"


class ApprovalLevel(str, Enum):
    LEVEL_1 = "level_1"
    LEVEL_2 = "level_2"
    LEVEL_3 = "level_3"
    LEVEL_4 = "level_4"
    LEVEL_5 = "level_5"
    FINAL = "final"


# UserGroup schemas
class UserGroupBase(BaseModel):
    name: str
    slug: str
    description: Optional[str] = None
    group_type: GroupType = GroupType.CUSTOM
    parent_group_id: Optional[UUID] = None
    requires_approval: bool = False
    approval_workflow_id: Optional[UUID] = None
    is_active: bool = True
    max_members: Optional[int] = None

    @validator('slug')
    def validate_slug(cls, v):
        if not v.replace('-', '').replace('_', '').isalnum():
            raise ValueError('Slug must contain only alphanumeric characters, hyphens, and underscores')
        return v.lower()

    @validator('max_members')
    def validate_max_members(cls, v):
        if v is not None and v <= 0:
            raise ValueError('Max members must be greater than 0')
        return v


class UserGroupCreate(UserGroupBase):
    account_id: UUID
    organization_id: UUID


class UserGroupUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    group_type: Optional[GroupType] = None
    parent_group_id: Optional[UUID] = None
    requires_approval: Optional[bool] = None
    approval_workflow_id: Optional[UUID] = None
    is_active: Optional[bool] = None
    max_members: Optional[int] = None

    @validator('max_members')
    def validate_max_members(cls, v):
        if v is not None and v <= 0:
            raise ValueError('Max members must be greater than 0')
        return v


class UserGroupResponse(UserGroupBase):
    id: UUID
    account_id: UUID
    organization_id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# UserGroupMember schemas
class UserGroupMemberBase(BaseModel):
    group_id: UUID
    user_id: UUID
    role: UserRole = UserRole.USER
    can_approve: bool = False
    approval_level: Optional[ApprovalLevel] = None
    is_active: bool = True


class UserGroupMemberCreate(UserGroupMemberBase):
    account_id: UUID
    organization_id: UUID


class UserGroupMemberUpdate(BaseModel):
    role: Optional[UserRole] = None
    can_approve: Optional[bool] = None
    approval_level: Optional[ApprovalLevel] = None
    is_active: Optional[bool] = None


class UserGroupMemberResponse(UserGroupMemberBase):
    id: UUID
    account_id: UUID
    organization_id: UUID
    joined_at: datetime
    created_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ApprovalWorkflow schemas
class ApprovalWorkflowBase(BaseModel):
    name: str
    description: Optional[str] = None
    is_active: bool = True
    requires_all_approvals: bool = True
    auto_approve_on_timeout: bool = False
    timeout_hours: int = 72

    @validator('timeout_hours')
    def validate_timeout_hours(cls, v):
        if v <= 0:
            raise ValueError('Timeout hours must be greater than 0')
        return v


class ApprovalWorkflowCreate(ApprovalWorkflowBase):
    account_id: UUID
    organization_id: UUID


class ApprovalWorkflowUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    requires_all_approvals: Optional[bool] = None
    auto_approve_on_timeout: Optional[bool] = None
    timeout_hours: Optional[int] = None

    @validator('timeout_hours')
    def validate_timeout_hours(cls, v):
        if v is not None and v <= 0:
            raise ValueError('Timeout hours must be greater than 0')
        return v


class ApprovalWorkflowResponse(ApprovalWorkflowBase):
    id: UUID
    account_id: UUID
    organization_id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ApprovalWorkflowStep schemas
class ApprovalWorkflowStepBase(BaseModel):
    step_number: int
    name: str
    description: Optional[str] = None
    approval_level: ApprovalLevel
    required_approvers: int = 1
    timeout_hours: Optional[int] = None
    approver_group_id: Optional[UUID] = None
    approver_role: Optional[UserRole] = None
    is_required: bool = True
    can_escalate: bool = False

    @validator('step_number')
    def validate_step_number(cls, v):
        if v <= 0:
            raise ValueError('Step number must be greater than 0')
        return v

    @validator('required_approvers')
    def validate_required_approvers(cls, v):
        if v <= 0:
            raise ValueError('Required approvers must be greater than 0')
        return v

    @validator('timeout_hours')
    def validate_timeout_hours(cls, v):
        if v is not None and v <= 0:
            raise ValueError('Timeout hours must be greater than 0')
        return v


class ApprovalWorkflowStepCreate(ApprovalWorkflowStepBase):
    workflow_id: UUID


class ApprovalWorkflowStepUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    approval_level: Optional[ApprovalLevel] = None
    required_approvers: Optional[int] = None
    timeout_hours: Optional[int] = None
    approver_group_id: Optional[UUID] = None
    approver_role: Optional[UserRole] = None
    is_required: Optional[bool] = None
    can_escalate: Optional[bool] = None

    @validator('required_approvers')
    def validate_required_approvers(cls, v):
        if v is not None and v <= 0:
            raise ValueError('Required approvers must be greater than 0')
        return v

    @validator('timeout_hours')
    def validate_timeout_hours(cls, v):
        if v is not None and v <= 0:
            raise ValueError('Timeout hours must be greater than 0')
        return v


class ApprovalWorkflowStepResponse(ApprovalWorkflowStepBase):
    id: UUID
    workflow_id: UUID

    class Config:
        from_attributes = True


# ApprovalRequest schemas
class ApprovalRequestBase(BaseModel):
    title: str
    description: Optional[str] = None
    request_type: str
    workflow_id: UUID
    requester_group_id: Optional[UUID] = None


class ApprovalRequestCreate(ApprovalRequestBase):
    account_id: UUID
    organization_id: UUID
    requester_id: UUID


class ApprovalRequestUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None


class ApprovalRequestResponse(ApprovalRequestBase):
    id: UUID
    account_id: UUID
    organization_id: UUID
    requester_id: UUID
    current_step: int
    status: str
    requested_at: datetime
    completed_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ApprovalDecision schemas
class ApprovalDecisionBase(BaseModel):
    request_id: UUID
    step_number: int
    approval_level: ApprovalLevel
    approver_id: UUID
    approver_group_id: Optional[UUID] = None
    decision: str  # approved, rejected, escalated
    comments: Optional[str] = None

    @validator('decision')
    def validate_decision(cls, v):
        valid_decisions = ['approved', 'rejected', 'escalated']
        if v not in valid_decisions:
            raise ValueError(f'Decision must be one of: {valid_decisions}')
        return v


class ApprovalDecisionCreate(ApprovalDecisionBase):
    pass


class ApprovalDecisionResponse(ApprovalDecisionBase):
    id: UUID
    decided_at: datetime

    class Config:
        from_attributes = True


# Detailed response schemas with relationships
class UserGroupWithMembers(UserGroupResponse):
    group_members: List[UserGroupMemberResponse] = []
    child_groups: List["UserGroupResponse"] = []


class ApprovalWorkflowWithSteps(ApprovalWorkflowResponse):
    workflow_steps: List[ApprovalWorkflowStepResponse] = []


class ApprovalRequestWithDecisions(ApprovalRequestResponse):
    approval_decisions: List[ApprovalDecisionResponse] = [] 