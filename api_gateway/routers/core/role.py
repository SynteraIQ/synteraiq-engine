"""
Role Management Router

Endpoints for managing roles and organizational hierarchy.
Uses RoleService for all business logic - NO direct DB access.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_db
from core_platform.services.core.role_service import RoleService

router = APIRouter(prefix="/roles", tags=["roles"])


# ============================================================================
# Request/Response Models
# ============================================================================

class CreateRoleRequest(BaseModel):
    """Request to create a new role."""
    name: str = Field(..., description="Role name (e.g., GM, VP, CFO)")
    display_name: str = Field(..., description="Display name for UI")
    description: Optional[str] = Field(None, description="Role description")
    permissions: List[str] = Field(default_factory=list, description="Role permissions")
    parent_role_id: Optional[UUID] = Field(None, description="Parent role for hierarchy")
    approval_level: Optional[int] = Field(None, description="Level in approval hierarchy")
    is_system: bool = Field(False, description="System role that cannot be deleted")
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RoleResponse(BaseModel):
    """Role response model."""
    id: UUID
    account_id: UUID
    name: str
    display_name: str
    description: Optional[str]
    permissions: List[str]
    parent_role_id: Optional[UUID]
    approval_level: Optional[int]
    is_system: bool
    is_active: bool
    created_at: datetime
    metadata: Dict[str, Any]


class AssignRoleRequest(BaseModel):
    """Request to assign role to user."""
    user_id: UUID
    role_id: UUID
    workspace_id: Optional[UUID] = Field(None, description="Optional workspace scope")
    effective_from: Optional[datetime] = None
    effective_until: Optional[datetime] = None


class OrganizationalRoleMapping(BaseModel):
    """Maps template roles to actual organizational roles."""
    template_role: str = Field(..., description="Role in template (e.g., 'role:GM')")
    organization_role_id: UUID = Field(..., description="Actual role ID in organization")
    
    
class CreateOrganizationalRolesRequest(BaseModel):
    """Request to create standard organizational roles."""
    create_hierarchy: bool = Field(True, description="Create full hierarchy")
    roles: List[str] = Field(
        default=[
            "GM", "VP", "EVP", "DY_CEO", "CEO", "MD",
            "CFO", "CTO", "CMO", "COO", "CHRO",
            "DEPT_HEAD", "FINANCE_TEAM", "FINANCE_CONTROLLER",
            "FINANCE_BACKOFFICE", "FINANCE_APPROVER_L1", "FINANCE_APPROVER_L2"
        ],
        description="Roles to create"
    )


# ============================================================================
# Dependencies
# ============================================================================

def get_role_service(db: AsyncSession = Depends(get_async_db)) -> RoleService:
    """Get role service instance."""
    return RoleService(db)


# ============================================================================
# Endpoints
# ============================================================================

@router.post("/organizational-setup", status_code=201)
async def setup_organizational_roles(
    account_id: UUID,
    request: CreateOrganizationalRolesRequest,
    service: RoleService = Depends(get_role_service)
) -> Dict[str, Any]:
    """
    Setup standard organizational roles for CapEx workflow.
    
    Creates the hierarchy needed for the approval matrix:
    - Executive roles: GM, VP, EVP, Dy.CEO, CEO, MD
    - C-Suite roles: CFO, CTO, CMO, COO, CHRO
    - Functional roles: Department heads, Finance teams
    - Approval levels: L1, L2 approvers
    """
    try:
        result = await service.setup_organizational_roles(
            account_id=account_id,
            create_hierarchy=request.create_hierarchy
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create organizational roles: {str(e)}"
        )


@router.post("/{account_id}/roles", response_model=RoleResponse, status_code=201)
async def create_role(
    account_id: UUID,
    request: CreateRoleRequest,
    service: RoleService = Depends(get_role_service)
) -> RoleResponse:
    """Create a new role for an account."""
    try:
        role = await service.create_role(
            account_id=account_id,
            name=request.name,
            display_name=request.display_name,
            description=request.description,
            permissions=request.permissions,
            parent_role_id=request.parent_role_id,
            approval_level=request.approval_level,
            is_system=request.is_system,
            metadata=request.metadata
        )
        
        return RoleResponse(
            id=role.id,
            account_id=role.account_id,
            name=role.name,
            display_name=role.display_name,
            description=role.description,
            permissions=role.permissions,
            parent_role_id=role.parent_role_id,
            approval_level=role.approval_level,
            is_system=role.is_system,
            is_active=role.is_active,
            created_at=role.created_at,
            metadata=role.metadata or {}
        )
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{account_id}/roles", response_model=List[RoleResponse])
async def list_roles(
    account_id: UUID,
    include_inactive: bool = False,
    service: RoleService = Depends(get_role_service)
) -> List[RoleResponse]:
    """List all roles for an account."""
    roles = await service.list_roles(
        account_id=account_id,
        include_inactive=include_inactive
    )
    
    return [
        RoleResponse(
            id=role.id,
            account_id=role.account_id,
            name=role.name,
            display_name=role.display_name,
            description=role.description,
            permissions=role.permissions,
            parent_role_id=role.parent_role_id,
            approval_level=role.approval_level,
            is_system=role.is_system,
            is_active=role.is_active,
            created_at=role.created_at,
            metadata=role.metadata or {}
        )
        for role in roles
    ]


@router.post("/{account_id}/assign-role", status_code=201)
async def assign_role_to_user(
    account_id: UUID,
    request: AssignRoleRequest,
    assigned_by: UUID,  # Should come from auth context
    service: RoleService = Depends(get_role_service)
) -> Dict[str, Any]:
    """Assign a role to a user."""
    try:
        user_role = await service.assign_role_to_user(
            user_id=request.user_id,
            role_id=request.role_id,
            account_id=account_id,
            assigned_by=assigned_by,
            workspace_id=request.workspace_id,
            effective_from=request.effective_from,
            effective_until=request.effective_until
        )
        
        # Get role and user details for response
        role = await service.get_role_by_id(request.role_id)
        
        return {
            "id": str(user_role.id),
            "user_id": str(user_role.user_id),
            "role_id": str(user_role.role_id),
            "role_name": role.name if role else "Unknown",
            "message": f"Role assigned successfully"
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{account_id}/role-mappings")
async def get_role_mappings(
    account_id: UUID,
    service: RoleService = Depends(get_role_service)
) -> Dict[str, Any]:
    """
    Get mapping of template roles to organizational roles.
    
    This is used by the workflow engine to resolve roles like 'role:GM'
    to actual role IDs in the organization.
    """
    return await service.get_role_mappings(account_id)


@router.delete("/{account_id}/roles/{role_id}", status_code=204)
async def delete_role(
    account_id: UUID,
    role_id: UUID,
    service: RoleService = Depends(get_role_service)
):
    """Delete a role (soft delete by marking inactive)."""
    try:
        # Verify role belongs to account
        role = await service.get_role_by_id(role_id)
        if not role or role.account_id != account_id:
            raise HTTPException(status_code=404, detail="Role not found")
        
        await service.deactivate_role(role_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))