"""
RBAC Enforcement Layer
Provides decorators and dependency functions to enforce role-based access control
"""

import logging
from typing import List, Optional, Set
from functools import wraps
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.entities.core import Role, Permission, UserRole, RolePermission
from api_gateway.routers.finance.capex.approval import get_user_id, get_account_id

logger = logging.getLogger(__name__)


class RBACError(Exception):
    """RBAC related errors"""
    pass


class InsufficientPermissionError(RBACError):
    """User lacks required permission"""
    pass


class RoleNotFoundError(RBACError):
    """Role not found for user"""
    pass


async def get_user_permissions(
    user_id: UUID, 
    account_id: UUID, 
    session: AsyncSession
) -> Set[str]:
    """Get all permission codes for a user"""
    try:
        # Get user's roles
        user_roles_stmt = select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.account_id == account_id,
            UserRole.deleted_at.is_(None)
        )
        user_roles_result = await session.execute(user_roles_stmt)
        user_roles = user_roles_result.scalars().all()
        
        if not user_roles:
            logger.warning(f"No roles found for user {user_id} in account {account_id}")
            return set()
        
        # Get all permissions for these roles
        permissions = set()
        for user_role in user_roles:
            # Get role permissions
            role_perms_stmt = select(RolePermission).where(
                RolePermission.role_id == user_role.role_id
            ).join(Permission)
            
            role_perms_result = await session.execute(role_perms_stmt)
            role_permissions = role_perms_result.scalars().all()
            
            for role_perm in role_permissions:
                permission = await session.get(Permission, role_perm.permission_id)
                if permission:
                    permissions.add(permission.code)
        
        return permissions
        
    except Exception as e:
        logger.error(f"Error getting user permissions for {user_id}: {e}")
        return set()


async def get_user_roles(
    user_id: UUID,
    account_id: UUID, 
    session: AsyncSession
) -> List[str]:
    """Get all role codes for a user"""
    try:
        user_roles_stmt = select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.account_id == account_id,
            UserRole.deleted_at.is_(None)
        ).join(Role)
        
        result = await session.execute(user_roles_stmt)
        user_roles = result.scalars().all()
        
        role_codes = []
        for user_role in user_roles:
            role = await session.get(Role, user_role.role_id)
            if role:
                role_codes.append(role.code)
        
        return role_codes
        
    except Exception as e:
        logger.error(f"Error getting user roles for {user_id}: {e}")
        return []


async def check_permission(
    user_id: UUID,
    account_id: UUID,
    required_permission: str,
    session: AsyncSession
) -> bool:
    """Check if user has specific permission"""
    user_permissions = await get_user_permissions(user_id, account_id, session)
    return required_permission in user_permissions


async def check_role(
    user_id: UUID,
    account_id: UUID, 
    required_role: str,
    session: AsyncSession
) -> bool:
    """Check if user has specific role"""
    user_roles = await get_user_roles(user_id, account_id, session)
    return required_role in user_roles


async def check_any_role(
    user_id: UUID,
    account_id: UUID,
    required_roles: List[str],
    session: AsyncSession
) -> bool:
    """Check if user has any of the required roles"""
    user_roles = await get_user_roles(user_id, account_id, session)
    return any(role in user_roles for role in required_roles)


# Dependency functions for FastAPI
async def require_permission(
    required_permission: str
):
    """FastAPI dependency to require specific permission"""
    async def permission_checker(
        user_id: UUID = Depends(get_user_id),
        account_id: UUID = Depends(get_account_id),
        session: AsyncSession = Depends(get_async_session)
    ):
        has_permission = await check_permission(user_id, account_id, required_permission, session)
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": f"Access denied. Required permission: {required_permission}",
                    "code": "INSUFFICIENT_PERMISSION",
                    "required_permission": required_permission
                }
            )
        return True
    
    return permission_checker


async def require_role(required_role: str):
    """FastAPI dependency to require specific role"""
    async def role_checker(
        user_id: UUID = Depends(get_user_id),
        account_id: UUID = Depends(get_account_id),
        session: AsyncSession = Depends(get_async_session)
    ):
        has_role = await check_role(user_id, account_id, required_role, session)
        if not has_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": f"Access denied. Required role: {required_role}",
                    "code": "INSUFFICIENT_ROLE",
                    "required_role": required_role
                }
            )
        return True
    
    return role_checker


async def require_any_role(required_roles: List[str]):
    """FastAPI dependency to require any of the specified roles"""
    async def role_checker(
        user_id: UUID = Depends(get_user_id),
        account_id: UUID = Depends(get_account_id),
        session: AsyncSession = Depends(get_async_session)
    ):
        has_any_role = await check_any_role(user_id, account_id, required_roles, session)
        if not has_any_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": f"Access denied. Required one of: {', '.join(required_roles)}",
                    "code": "INSUFFICIENT_ROLE",
                    "required_roles": required_roles
                }
            )
        return True
    
    return role_checker


# Common role groups based on RBAC matrix
class RoleGroups:
    """Common role groupings for easy reference"""
    
    # Full system access
    ADMIN_ROLES = ["spg_admin", "it_admin", "system_admin"]
    
    # Can approve proposals
    APPROVER_ROLES = ["gm", "vp", "evp", "deputy_ceo", "ceo"]
    
    # Can create proposals
    PROPOSAL_CREATORS = ["initiator", "spg_admin"]
    
    # Can manage AOP
    AOP_MANAGERS = ["spg_admin"]
    
    # Can view all proposals
    ALL_PROPOSAL_VIEWERS = ["deputy_ceo", "ceo", "spg_admin", "it_admin"]
    
    # Can manage users
    USER_MANAGERS = ["spg_admin", "it_admin"]
    
    # Can view audit logs
    AUDIT_VIEWERS = ["spg_admin", "it_admin", "deputy_ceo", "ceo"]


# Common permission groups
class PermissionGroups:
    """Common permission groupings"""
    
    AOP_PERMISSIONS = ["aop_full_access", "aop_view_dept", "aop_view"]
    PROPOSAL_PERMISSIONS = ["proposal_full_access", "proposal_view_dept", "proposal_view_all"]
    APPROVAL_PERMISSIONS = ["approval_limited", "approval_authority", "approval_final"]
    ADMIN_PERMISSIONS = ["user_management", "system_admin", "audit_view"]


# Convenience dependency factories
def RequireAdmin():
    """Require admin role (SPG Admin or IT Admin)"""
    return require_any_role(RoleGroups.ADMIN_ROLES)


def RequireApprover():
    """Require approval authority"""
    return require_any_role(RoleGroups.APPROVER_ROLES)


def RequireProposalCreator():
    """Require ability to create proposals"""
    return require_any_role(RoleGroups.PROPOSAL_CREATORS)


def RequireAOPManager():
    """Require AOP management access"""
    return require_any_role(RoleGroups.AOP_MANAGERS)


def RequireUserManager():
    """Require user management access"""
    return require_any_role(RoleGroups.USER_MANAGERS)


def RequireAuditViewer():
    """Require audit log access"""  
    return require_any_role(RoleGroups.AUDIT_VIEWERS)


# Enhanced permission checker with context
async def check_proposal_access(
    user_id: UUID,
    account_id: UUID,
    proposal_id: UUID,
    action: str,  # "view", "edit", "approve", "delete"
    session: AsyncSession
) -> bool:
    """Check if user can perform action on specific proposal"""
    try:
        user_roles = await get_user_roles(user_id, account_id, session)
        user_permissions = await get_user_permissions(user_id, account_id, session)
        
        # Admin can do everything
        if any(role in RoleGroups.ADMIN_ROLES for role in user_roles):
            return True
        
        # Get proposal details for context-based checks
        from core_platform.entities.finance.capex import CapExProposal
        proposal = await session.get(CapExProposal, proposal_id)
        if not proposal:
            return False
        
        # Check based on action
        if action == "view":
            # Initiators can view their own proposals
            if "initiator" in user_roles and proposal.created_by == user_id:
                return True
            # Department viewers can see department proposals
            if "proposal_view_dept" in user_permissions:
                # TODO: Check if user's department matches proposal department
                return True
            # All viewers can see any proposal
            if "proposal_view_all" in user_permissions:
                return True
        
        elif action == "edit":
            # Only creator can edit (if not locked) or admin
            if proposal.created_by == user_id and not proposal.is_locked:
                return "proposal_full_access" in user_permissions
        
        elif action == "approve":
            # Only approvers can approve
            return "approval_authority" in user_permissions or "approval_final" in user_permissions
        
        elif action == "delete":
            # Only admin or creator (if not submitted) can delete
            if proposal.created_by == user_id and proposal.status == "draft":
                return "proposal_full_access" in user_permissions
        
        return False
        
    except Exception as e:
        logger.error(f"Error checking proposal access: {e}")
        return False


# Decorator for endpoint-level RBAC
def rbac_required(required_roles: List[str] = None, required_permissions: List[str] = None):
    """Decorator to enforce RBAC on endpoint functions"""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract session, user_id, account_id from kwargs
            session = kwargs.get('session')
            user_id = kwargs.get('user_id') 
            account_id = kwargs.get('account_id')
            
            if not all([session, user_id, account_id]):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required"
                )
            
            # Check roles if specified
            if required_roles:
                user_roles = await get_user_roles(user_id, account_id, session)
                if not any(role in user_roles for role in required_roles):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail={
                            "message": f"Access denied. Required one of: {', '.join(required_roles)}",
                            "code": "INSUFFICIENT_ROLE"
                        }
                    )
            
            # Check permissions if specified
            if required_permissions:
                user_permissions = await get_user_permissions(user_id, account_id, session)
                if not any(perm in user_permissions for perm in required_permissions):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail={
                            "message": f"Access denied. Required one of: {', '.join(required_permissions)}",
                            "code": "INSUFFICIENT_PERMISSION"
                        }
                    )
            
            return await func(*args, **kwargs)
        
        return wrapper
    return decorator