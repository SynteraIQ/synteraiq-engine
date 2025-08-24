"""
Role Router for API Gateway - Simplified
"""

import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from api_gateway.dependencies.auth import get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.entities.core.rbac import Role
from core_platform.services.core.rbac_service import RbacService
from core_platform.exceptions import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/roles", tags=["Roles"])

# ============================================================================
# Request/Response Models
# ============================================================================

class RoleCreate(BaseModel):
    name: str
    description: Optional[str] = None
    permissions: List[str] = []

class RoleResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str]
    permissions: List[str]
    is_system_role: bool
    is_active: bool
    account_id: Optional[UUID]
    created_at: str
    updated_at: str

class UserRoleAssignment(BaseModel):
    user_id: UUID
    role_id: UUID
    scope: str = "account"  # global, account, workspace
    workspace_id: Optional[UUID] = None

# ============================================================================
# Endpoints
# ============================================================================

@router.get("/", response_model=List[RoleResponse])
async def list_roles(
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """List all roles available to the current account."""
    try:
        account_id = UUID(current_user["account_id"])
        
        # Query roles directly - both system roles and account-specific roles
        stmt = select(Role).where(
            (Role.account_id == account_id) | (Role.is_system_role == True)
        )
        result = await session.execute(stmt)
        roles = result.scalars().all()
        
        return [
            RoleResponse(
                id=role.id,
                name=role.name,
                description=role.description,
                permissions=role.permissions or [],
                is_system_role=role.is_system_role,
                is_active=role.is_active,
                account_id=role.account_id,
                created_at=role.created_at.isoformat(),
                updated_at=role.updated_at.isoformat()
            )
            for role in roles
        ]
    except Exception as e:
        logger.error(f"Error listing roles: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{role_id}", response_model=RoleResponse)
async def get_role(
    role_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Get a specific role by ID."""
    try:
        # Query role directly
        stmt = select(Role).where(Role.id == role_id)
        result = await session.execute(stmt)
        role = result.scalar_one_or_none()
        
        if not role:
            raise HTTPException(
                status_code=404,
                detail=f"Role {role_id} not found"
            )
        
        # Check access - system roles are accessible to all, custom roles only to same account
        if not role.is_system_role and role.account_id:
            if str(role.account_id) != current_user["account_id"]:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied to this role"
                )
        
        return RoleResponse(
            id=role.id,
            name=role.name,
            description=role.description,
            permissions=role.permissions or [],
            is_system_role=role.is_system_role,
            is_active=role.is_active,
            account_id=role.account_id,
            created_at=role.created_at.isoformat(),
            updated_at=role.updated_at.isoformat()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting role: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/", response_model=RoleResponse, status_code=201)
async def create_role(
    role_data: RoleCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Create a new custom role for the account."""
    try:
        service = RbacService(session)
        
        role = await service.create_role(
            name=role_data.name,
            description=role_data.description,
            permissions=role_data.permissions,
            account_id=UUID(current_user["account_id"]),
            created_by=UUID(current_user["user_id"])
        )
        
        return RoleResponse(
            id=role.id,
            name=role.name,
            description=role.description,
            permissions=role.permissions or [],
            is_system_role=role.is_system_role,
            is_active=role.is_active,
            account_id=role.account_id,
            created_at=role.created_at.isoformat(),
            updated_at=role.updated_at.isoformat()
        )
    except DuplicateResourceException as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValidationException as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating role: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/assign", status_code=204)
async def assign_role_to_user(
    assignment: UserRoleAssignment,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Assign a role to a user."""
    try:
        service = RbacService(session)
        
        await service.assign_role_to_user(
            user_id=assignment.user_id,
            role_id=assignment.role_id,
            scope=assignment.scope,
            workspace_id=assignment.workspace_id,
            assigned_by=UUID(current_user["user_id"])
        )
    except ValidationException as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error assigning role: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/assign", status_code=204)
async def remove_role_from_user(
    user_id: UUID,
    role_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Remove a role from a user."""
    try:
        service = RbacService(session)
        
        await service.remove_role_from_user(
            user_id=user_id,
            role_id=role_id
        )
    except ResourceNotFoundException as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error removing role: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/user/{user_id}", response_model=List[RoleResponse])
async def get_user_roles(
    user_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Get all roles assigned to a user."""
    try:
        service = RbacService(session)
        
        roles = await service.get_user_roles(user_id)
        
        return [
            RoleResponse(
                id=role.id,
                name=role.name,
                description=role.description,
                permissions=role.permissions or [],
                is_system_role=role.is_system_role,
                is_active=role.is_active,
                account_id=role.account_id,
                created_at=role.created_at.isoformat(),
                updated_at=role.updated_at.isoformat()
            )
            for role in roles
        ]
    except Exception as e:
        logger.error(f"Error getting user roles: {e}")
        raise HTTPException(status_code=500, detail=str(e))