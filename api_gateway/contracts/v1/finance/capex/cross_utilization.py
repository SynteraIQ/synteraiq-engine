"""
Cross-utilization and business-role API contracts.

Note: Business role / role-map request and response types live here for historical
import paths; they are not specific to cross-utilization domain logic.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from api_gateway.contracts.v1.base import BaseRequest


# -----------------------------------------------------------------------------
# Business roles & role maps (used by /business-roles and /role-maps routers)
# -----------------------------------------------------------------------------


class BusinessRoleCreateRequest(BaseRequest):
    playbook_id: Optional[UUID] = Field(None, description="Playbook scope; omit for global role")
    code: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=100)
    category: Optional[str] = Field("approval", max_length=50)
    scope: str = Field("account", max_length=20)
    description: Optional[str] = None


class BusinessRoleUpdateRequest(BaseRequest):
    playbook_id: Optional[UUID] = None
    code: Optional[str] = Field(None, min_length=1, max_length=50)
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    category: Optional[str] = Field(None, max_length=50)
    scope: Optional[str] = Field(None, max_length=20)
    description: Optional[str] = None


class BusinessRoleResponse(BaseModel):
    """Data payload for a single business role (wrapped by API envelope)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    playbook_id: Optional[UUID] = None
    code: str
    name: str
    category: Optional[str] = None
    scope: str
    description: Optional[str] = None
    user_count: Optional[int] = None
    created_at: datetime


class RoleMapCreateRequest(BaseRequest):
    workspace_id: Optional[UUID] = None
    department_id: Optional[UUID] = None
    playbook_id: Optional[UUID] = None
    business_role_id: UUID
    user_id: UUID
    valid_from: Optional[datetime] = None
    valid_to: Optional[datetime] = None
    is_primary: bool = True
    notes: Optional[str] = Field(None, max_length=500)


class RoleMapUpdateRequest(BaseRequest):
    workspace_id: Optional[UUID] = None
    department_id: Optional[UUID] = None
    playbook_id: Optional[UUID] = None
    valid_from: Optional[datetime] = None
    valid_to: Optional[datetime] = None
    is_primary: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=500)


class RoleMapResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    workspace_id: Optional[UUID] = None
    department_id: Optional[UUID] = None
    playbook_id: Optional[UUID] = None
    business_role_id: UUID
    user_id: UUID
    valid_from: Optional[datetime] = None
    valid_to: Optional[datetime] = None
    is_primary: bool
    notes: Optional[str] = None
    created_at: datetime


class RoleResolveRequest(BaseRequest):
    role_code: str = Field(..., min_length=1, max_length=50)
    workspace_id: Optional[UUID] = None
    department_id: Optional[UUID] = None
    playbook_id: Optional[UUID] = None


class RoleResolveResponse(BaseModel):
    role_code: str
    user_id: UUID
    user_name: Optional[str] = None
    user_email: Optional[str] = None
    context: Dict[str, Any] = Field(default_factory=dict)


# -----------------------------------------------------------------------------
# Cross-utilization (mapper output)
# -----------------------------------------------------------------------------


class AllocationResponse(BaseModel):
    """Single allocation line; extra display keys come from BaseDisplayMapper."""

    model_config = ConfigDict(extra="allow", from_attributes=True)

    id: UUID
    donor_budget_id: UUID
    allocated_amount: Decimal
    allocated_amount_display: Optional[str] = None
    status: str
    allocated_by: UUID
    donor_name: Optional[str] = None
    donor_code: Optional[str] = None
    donor_available_budget: Optional[Decimal] = None
    donor_available_budget_display: Optional[str] = None
    created_at: datetime


class CrossUtilizationRequestResponse(BaseModel):
    """Cross-util request with optional dual-currency display fields."""

    model_config = ConfigDict(extra="allow", from_attributes=True)

    id: UUID
    account_id: UUID
    workspace_id: Optional[UUID] = None
    playbook_id: UUID
    triggering_entity_type: str
    triggering_entity_id: UUID
    requesting_entity_type: str
    requesting_entity_id: UUID
    type: str
    requested_amount: Decimal
    requested_amount_display: Optional[str] = None
    total_allocated: Decimal
    total_allocated_display: Optional[str] = None
    justification: Optional[str] = None
    status: str
    initiated_by: UUID
    created_at: datetime
    updated_at: datetime
    allocations: List[AllocationResponse] = Field(default_factory=list)
