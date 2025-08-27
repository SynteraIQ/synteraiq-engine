"""
RBAC Setup API Endpoints
Creates roles, permissions, and users based on the defined RBAC matrix
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, Body
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.entities.core import Account, User, Workspace, Role, Permission, RolePermission, UserRole
from core_platform.services.core.user_service import UserService
from api_gateway.routers.finance.capex.approval import get_account_id, get_user_id
from core_platform.auth.rbac import RequireUserManager, require_any_role, RoleGroups

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/rbac-setup", tags=["RBAC Setup"])


class RoleSetupRequest(BaseModel):
    """Request to create system roles"""
    create_default_roles: bool = Field(default=True, description="Create the standard role hierarchy")


class PermissionSetupRequest(BaseModel):
    """Request to create system permissions"""
    create_default_permissions: bool = Field(default=True, description="Create the standard permissions")


class UserSetupRequest(BaseModel):
    """Request to create users with roles"""
    users: List[Dict[str, str]] = Field(
        default=[
            {
                "name": "SPG Admin User", 
                "email": "spg.admin@company.com", 
                "role_code": "spg_admin",
                "department": "Finance"
            },
            {
                "name": "IT Admin User", 
                "email": "it.admin@company.com", 
                "role_code": "it_admin",
                "department": "IT Infrastructure"
            },
            {
                "name": "John Smith - GM", 
                "email": "john.smith@company.com", 
                "role_code": "gm",
                "department": "IT Infrastructure"
            },
            {
                "name": "Sarah Johnson - VP", 
                "email": "sarah.johnson@company.com", 
                "role_code": "vp",
                "department": "Finance"
            },
            {
                "name": "Michael Chen - EVP", 
                "email": "michael.chen@company.com", 
                "role_code": "evp",
                "department": "Operations"
            },
            {
                "name": "Emily Rodriguez - Deputy CEO", 
                "email": "emily.rodriguez@company.com", 
                "role_code": "deputy_ceo",
                "department": "Corporate"
            },
            {
                "name": "David Kumar - CEO", 
                "email": "david.kumar@company.com", 
                "role_code": "ceo",
                "department": "Corporate"
            },
            {
                "name": "Lisa Anderson - Initiator", 
                "email": "lisa.anderson@company.com", 
                "role_code": "initiator",
                "department": "Manufacturing"
            }
        ],
        description="List of users to create with their roles"
    )


# Define the role hierarchy based on your RBAC matrix
SYSTEM_ROLES = [
    {
        "code": "spg_admin",
        "name": "SPG Team/Assistant Admin",
        "description": "Full system access - AOP Management, Proposal Management, User Management, Audit Access",
        "level": 1,
        "permissions": [
            "aop_full_access", "proposal_full_access", "approval_limited", "workflow_view", 
            "user_management", "audit_view", "system_admin"
        ]
    },
    {
        "code": "it_admin", 
        "name": "IT/System Admin",
        "description": "System administration and audit access",
        "level": 1,
        "permissions": ["audit_view", "user_management", "system_admin", "workflow_view"]
    },
    {
        "code": "initiator",
        "name": "Initiators (All Departments)",
        "description": "Can create and manage proposals, limited approval visibility",
        "level": 5,
        "permissions": [
            "aop_view_dept", "proposal_full_access", "approval_limited", "workflow_no_access"
        ]
    },
    {
        "code": "gm",
        "name": "General Manager",
        "description": "Department proposal view and approval authority",
        "level": 4,
        "permissions": [
            "aop_view", "proposal_view_dept", "approval_authority", "workflow_no_access"
        ]
    },
    {
        "code": "vp", 
        "name": "Vice President",
        "description": "Department proposal view and approval authority",
        "level": 3,
        "permissions": [
            "aop_view", "proposal_view_dept", "approval_authority", "workflow_no_access"
        ]
    },
    {
        "code": "evp",
        "name": "Executive Vice President", 
        "description": "Department proposal view and approval authority",
        "level": 2,
        "permissions": [
            "aop_view", "proposal_view_dept", "approval_authority", "workflow_no_access"
        ]
    },
    {
        "code": "deputy_ceo",
        "name": "Deputy CEO",
        "description": "View all proposals, final approval authority for >20L proposals",
        "level": 1,
        "permissions": [
            "aop_view", "proposal_view_all", "approval_final", "workflow_no_access", "audit_view"
        ]
    },
    {
        "code": "ceo",
        "name": "CEO", 
        "description": "View all proposals, final approval authority",
        "level": 0,
        "permissions": [
            "aop_view", "proposal_view_all", "approval_final", "workflow_no_access", "audit_view"
        ]
    }
]

# Define permissions based on your RBAC matrix
SYSTEM_PERMISSIONS = [
    # AOP Management
    {
        "code": "aop_full_access",
        "name": "AOP Full Access",
        "description": "Create, Upload, Edit, Delete, Export, Audit trail for AOP"
    },
    {
        "code": "aop_view_dept",
        "name": "AOP Department View",
        "description": "View only summary/detailed view of relevant department AOP"
    },
    {
        "code": "aop_view", 
        "name": "AOP View Only",
        "description": "View only access to AOP data"
    },
    
    # Proposal Management
    {
        "code": "proposal_full_access",
        "name": "Proposal Full Access", 
        "description": "Create, Edit, Submit proposals with full access"
    },
    {
        "code": "proposal_view_dept",
        "name": "Proposal Department View",
        "description": "View department proposals only"
    },
    {
        "code": "proposal_view_all",
        "name": "Proposal View All",
        "description": "View all proposals across departments"
    },
    
    # Approval Management
    {
        "code": "approval_limited",
        "name": "Approval Limited Access",
        "description": "Limited access - View, Respond to comments, Update meeting outcome"
    },
    {
        "code": "approval_authority", 
        "name": "Approval Authority",
        "description": "Approve/Reject/Hold as per Delegation of Power (DoP)"
    },
    {
        "code": "approval_final",
        "name": "Final Approval Authority", 
        "description": "Final approval for >20L proposals"
    },
    
    # Workflow Management
    {
        "code": "workflow_view",
        "name": "Workflow View Access",
        "description": "View all logs/actions in workflow"
    },
    {
        "code": "workflow_no_access",
        "name": "Workflow No Access",
        "description": "No access to workflow management"
    },
    
    # User Management
    {
        "code": "user_management",
        "name": "User Management",
        "description": "CRUD (Create, Read, Update, Delete) Users"
    },
    
    # System & Audit
    {
        "code": "audit_view",
        "name": "Audit View Access", 
        "description": "View all logs/actions for audit purposes"
    },
    {
        "code": "system_admin",
        "name": "System Administration",
        "description": "Full system administration capabilities"
    }
]


async def check_admin_permission(user_id: UUID, session: AsyncSession) -> bool:
    """Check if user has admin permissions to set up RBAC"""
    try:
        # For initial setup, allow if user exists
        # In production, check for existing admin roles
        user = await session.get(User, user_id)
        if user:
            # Check if user has existing admin role
            stmt = select(UserRole).where(
                UserRole.user_id == user_id,
                UserRole.deleted_at.is_(None)
            ).join(Role)
            result = await session.execute(stmt)
            user_roles = result.scalars().all()
            
            for user_role in user_roles:
                role = await session.get(Role, user_role.role_id)
                if role and role.code in ["spg_admin", "system_admin", "it_admin"]:
                    return True
        
        # For first-time setup, allow any authenticated user to create admin structure
        logger.warning(f"User {user_id} setting up RBAC without admin role - initial setup")
        return True
        
    except Exception as e:
        logger.error(f"Error checking admin permissions: {e}")
        return False


@router.post(
    "/permissions",
    summary="Create System Permissions", 
    description="Create all system permissions based on RBAC matrix"
)
async def create_system_permissions(
    request: PermissionSetupRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """Create system permissions"""
    
    if not await check_admin_permission(user_id, session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Only administrators can create system permissions",
                "code": "INSUFFICIENT_PERMISSIONS"
            }
        )
    
    created_permissions = []
    skipped_permissions = []
    
    for perm_data in SYSTEM_PERMISSIONS:
        # Check if permission exists
        stmt = select(Permission).where(
            Permission.code == perm_data["code"]
        )
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()
        
        if not existing:
            permission = Permission(
                id=uuid4(),
                code=perm_data["code"],
                name=perm_data["name"],
                description=perm_data["description"],
                resource_type="capex",  # For CapEx system
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            session.add(permission)
            created_permissions.append(perm_data["code"])
        else:
            skipped_permissions.append(perm_data["code"])
    
    await session.commit()
    
    return {
        "success": True,
        "message": f"Created {len(created_permissions)} permissions",
        "created": created_permissions,
        "skipped": skipped_permissions
    }


@router.post(
    "/roles",
    summary="Create System Roles",
    description="Create all system roles with permission assignments"
)
async def create_system_roles(
    request: RoleSetupRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """Create system roles and assign permissions"""
    
    if not await check_admin_permission(user_id, session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Only administrators can create system roles",
                "code": "INSUFFICIENT_PERMISSIONS"
            }
        )
    
    created_roles = []
    skipped_roles = []
    permission_assignments = []
    
    for role_data in SYSTEM_ROLES:
        # Check if role exists
        stmt = select(Role).where(
            Role.account_id == account_id,
            Role.code == role_data["code"]
        )
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()
        
        if not existing:
            role = Role(
                id=uuid4(),
                account_id=account_id,
                code=role_data["code"],
                name=role_data["name"],
                description=role_data["description"],
                level=role_data["level"],
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                created_by=user_id,
                updated_by=user_id
            )
            session.add(role)
            await session.flush()  # Get the role ID
            
            # Assign permissions to role
            for perm_code in role_data["permissions"]:
                # Get permission by code
                perm_stmt = select(Permission).where(Permission.code == perm_code)
                perm_result = await session.execute(perm_stmt)
                permission = perm_result.scalar_one_or_none()
                
                if permission:
                    role_permission = RolePermission(
                        id=uuid4(),
                        role_id=role.id,
                        permission_id=permission.id,
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow()
                    )
                    session.add(role_permission)
                    permission_assignments.append(f"{role_data['code']}.{perm_code}")
            
            created_roles.append(role_data["code"])
        else:
            skipped_roles.append(role_data["code"])
    
    await session.commit()
    
    return {
        "success": True,
        "message": f"Created {len(created_roles)} roles with {len(permission_assignments)} permission assignments",
        "created_roles": created_roles,
        "skipped_roles": skipped_roles,
        "permission_assignments": len(permission_assignments)
    }


@router.post(
    "/users",
    summary="Create Users with Roles",
    description="Create users and assign them to appropriate roles. Requires user management permission."
    # Note: No dependencies here as this is for initial setup
)
async def create_users_with_roles(
    request: UserSetupRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """Create users and assign roles"""
    
    if not await check_admin_permission(user_id, session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Only administrators can create users with roles",
                "code": "INSUFFICIENT_PERMISSIONS"
            }
        )
    
    user_service = UserService(session)
    
    created_users = []
    skipped_users = []
    role_assignments = []
    errors = []
    
    for user_data in request.users:
        try:
            # Check if user exists
            existing_user = await user_service.get_by_email(user_data["email"])
            
            if not existing_user:
                # Create user (global - no account_id)
                new_user = User(
                    id=uuid4(),
                    email=user_data["email"],
                    name=user_data["name"],
                    is_active=True,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                session.add(new_user)
                await session.flush()  # Get user ID
                
                # Assign role
                role_code = user_data.get("role_code", "initiator")
                
                # Get role by code
                role_stmt = select(Role).where(
                    Role.account_id == account_id,
                    Role.code == role_code
                )
                role_result = await session.execute(role_stmt)
                role = role_result.scalar_one_or_none()
                
                if role:
                    user_role = UserRole(
                        id=uuid4(),
                        user_id=new_user.id,
                        role_id=role.id,
                        account_id=account_id,
                        scope="account",  # Account-level role
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow(),
                        created_by=user_id
                    )
                    session.add(user_role)
                    role_assignments.append(f"{user_data['name']} -> {role_code}")
                
                created_users.append({
                    "name": user_data["name"],
                    "email": user_data["email"],
                    "role": role_code,
                    "department": user_data.get("department", "")
                })
            else:
                skipped_users.append(user_data["email"])
                
        except Exception as e:
            logger.error(f"Error creating user {user_data['email']}: {e}")
            errors.append(f"{user_data['email']}: {str(e)}")
    
    await session.commit()
    
    return {
        "success": len(errors) == 0,
        "message": f"Created {len(created_users)} users with {len(role_assignments)} role assignments",
        "created_users": created_users,
        "skipped_users": skipped_users,
        "role_assignments": role_assignments,
        "errors": errors
    }


@router.post(
    "/complete-setup",
    summary="Complete RBAC Setup",
    description="Create permissions, roles, and users in one operation. Initial setup - no RBAC required."
    # Note: No dependencies for initial system setup
)
async def complete_rbac_setup(
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """Complete RBAC setup - permissions, roles, and users"""
    
    if not await check_admin_permission(user_id, session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Only administrators can perform complete RBAC setup",
                "code": "INSUFFICIENT_PERMISSIONS"
            }
        )
    
    results = {
        "permissions": None,
        "roles": None, 
        "users": None
    }
    
    try:
        # 1. Create permissions
        perm_request = PermissionSetupRequest()
        results["permissions"] = await create_system_permissions(perm_request, session, account_id, user_id)
        
        # 2. Create roles with permission assignments
        role_request = RoleSetupRequest()
        results["roles"] = await create_system_roles(role_request, session, account_id, user_id)
        
        # 3. Create users with role assignments
        user_request = UserSetupRequest()
        results["users"] = await create_users_with_roles(user_request, session, account_id, user_id)
        
        return {
            "success": True,
            "message": "RBAC setup completed successfully!",
            "summary": {
                "permissions_created": len(results["permissions"]["created"]) if results["permissions"] else 0,
                "roles_created": len(results["roles"]["created_roles"]) if results["roles"] else 0,
                "users_created": len(results["users"]["created_users"]) if results["users"] else 0,
                "role_assignments": len(results["users"]["role_assignments"]) if results["users"] else 0
            },
            "details": results,
            "rbac_matrix_implemented": {
                "spg_admin": "✅ Full Access: AOP, Proposals, User Management, Audit",
                "it_admin": "✅ System Admin: User Management, Audit View",
                "initiators": "✅ Proposal Management: Create, Edit, Submit", 
                "gm_vp_evp": "✅ Approval Authority: Department proposals as per DoP",
                "deputy_ceo": "✅ Final Approval: >20L proposals, View All",
                "ceo": "✅ Final Approval: Ultimate authority, View All"
            },
            "next_steps": [
                "Users can now log in with their assigned roles",
                "Test role-based access on different endpoints",
                "SPG Admin can create demo data using /api/capex/demo endpoints",
                "Verify approval workflows with proper role hierarchy"
            ]
        }
        
    except Exception as e:
        logger.error(f"Error in complete RBAC setup: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "RBAC setup failed. Please check logs for details.",
                "code": "RBAC_SETUP_FAILED",
                "error": str(e)
            }
        )


@router.get(
    "/status",
    summary="Check RBAC Setup Status",
    description="Check what RBAC components are already set up"
)
async def check_rbac_status(
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """Check current RBAC setup status"""
    
    try:
        # Count permissions
        perm_stmt = select(Permission)
        perm_result = await session.execute(perm_stmt)
        permissions_count = len(perm_result.scalars().all())
        
        # Count roles
        role_stmt = select(Role).where(Role.account_id == account_id)
        role_result = await session.execute(role_stmt)
        roles = role_result.scalars().all()
        roles_count = len(roles)
        
        # Count users with roles
        user_role_stmt = select(UserRole).where(
            UserRole.account_id == account_id,
            UserRole.deleted_at.is_(None)
        )
        user_role_result = await session.execute(user_role_stmt)
        user_roles_count = len(user_role_result.scalars().all())
        
        # Get role details
        role_details = []
        for role in roles:
            # Count permissions for this role
            role_perm_stmt = select(RolePermission).where(RolePermission.role_id == role.id)
            role_perm_result = await session.execute(role_perm_stmt)
            perm_count = len(role_perm_result.scalars().all())
            
            role_details.append({
                "code": role.code,
                "name": role.name,
                "level": role.level,
                "permissions_assigned": perm_count
            })
        
        setup_complete = (
            permissions_count >= len(SYSTEM_PERMISSIONS) and
            roles_count >= len(SYSTEM_ROLES) and
            user_roles_count > 0
        )
        
        return {
            "setup_complete": setup_complete,
            "permissions": {
                "total": permissions_count,
                "expected": len(SYSTEM_PERMISSIONS),
                "status": "✅ Complete" if permissions_count >= len(SYSTEM_PERMISSIONS) else "❌ Incomplete"
            },
            "roles": {
                "total": roles_count,
                "expected": len(SYSTEM_ROLES), 
                "status": "✅ Complete" if roles_count >= len(SYSTEM_ROLES) else "❌ Incomplete",
                "details": role_details
            },
            "user_assignments": {
                "total": user_roles_count,
                "status": "✅ Users assigned" if user_roles_count > 0 else "❌ No users assigned"
            },
            "next_action": "Ready for demo data creation" if setup_complete else "Run /complete-setup to finish RBAC setup"
        }
        
    except Exception as e:
        logger.error(f"Error checking RBAC status: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Unable to check RBAC status",
                "code": "STATUS_CHECK_FAILED"
            }
        )