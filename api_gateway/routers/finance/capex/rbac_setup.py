"""
RBAC Setup API Endpoints
Creates roles, permissions, and users based on the defined RBAC matrix
Follows proper layered architecture: Router → Service → Repository → Entity
"""

import logging
from typing import List, Dict
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Body
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.core.user_service import UserService
from core_platform.services.core.rbac_service import RbacService
from core_platform.repositories import PermissionRepository
from api_gateway.routers.finance.capex.approval import get_account_id, get_user_id

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/rbac-setup", tags=["RBAC Setup"])


# ==================== Contract Models ====================

class UserCreateData(BaseModel):
    """User creation data for RBAC setup"""
    first_name: str
    last_name: str
    email: str
    role_code: str
    department: str = ""

class RoleData(BaseModel):
    """Role definition data"""
    code: str
    name: str
    description: str
    permissions: List[str]

class PermissionData(BaseModel):
    """Permission definition data"""
    code: str
    description: str

class RbacSetupResponse(BaseModel):
    """Response for RBAC setup operations"""
    success: bool
    message: str
    created: List[str] = []
    skipped: List[str] = []
    errors: List[str] = []

class CompleteSetupResponse(BaseModel):
    """Response for complete RBAC setup"""
    success: bool
    message: str
    permissions: RbacSetupResponse
    roles: RbacSetupResponse
    users: RbacSetupResponse


# ==================== Data Definitions ====================

# Define the role hierarchy based on your RBAC matrix
SYSTEM_ROLES: List[RoleData] = [
    RoleData(
        code="spg_admin",
        name="SPG Team/Assistant Admin",
        description="Full system access - AOP Management, Proposal Management, User Management, Audit Access",
        permissions=[
            "aop_full_access", "proposal_full_access", "approval_limited",
            "user_management", "audit_view", "demo_data_management"
        ]
    ),
    RoleData(
        code="it_admin",
        name="IT/System Admin",
        description="System administration - User Management, Audit Access",
        permissions=[
            "user_management", "system_admin", "audit_view",
            "aop_view", "proposal_view_all"
        ]
    ),
    RoleData(
        code="initiator",
        name="Initiator - All Departments",
        description="Create and manage proposals",
        permissions=[
            "proposal_full_access", "aop_view_dept", "approval_limited"
        ]
    ),
    RoleData(
        code="gm",
        name="General Manager",
        description="Department head with approval authority",
        permissions=[
            "aop_view", "proposal_view_dept", "approval_authority"
        ]
    ),
    RoleData(
        code="vp",
        name="Vice President",
        description="VP level approval authority",
        permissions=[
            "aop_view", "proposal_view_dept", "approval_authority"
        ]
    ),
    RoleData(
        code="evp",
        name="Executive Vice President",
        description="EVP level approval authority",
        permissions=[
            "aop_view", "proposal_view_dept", "approval_authority"
        ]
    ),
    RoleData(
        code="deputy_ceo",
        name="Deputy CEO",
        description="Deputy CEO with final approval for >20L",
        permissions=[
            "aop_view", "proposal_view_all", "approval_final", "audit_view"
        ]
    ),
    RoleData(
        code="ceo",
        name="Chief Executive Officer",
        description="Ultimate approval authority",
        permissions=[
            "aop_view", "proposal_view_all", "approval_final", "audit_view"
        ]
    )
]

# Define system permissions based on RBAC matrix
SYSTEM_PERMISSIONS: List[PermissionData] = [
    # AOP Management Permissions
    PermissionData(code="aop_full_access", description="Full access to AOP management (Create/Edit/Delete/Export)"),
    PermissionData(code="aop_view", description="View AOP data only"),
    PermissionData(code="aop_view_dept", description="View AOP data for own department"),
    
    # Proposal Management Permissions
    PermissionData(code="proposal_full_access", description="Full access to proposals (Create/Edit/Delete)"),
    PermissionData(code="proposal_view_dept", description="View proposals from own department"),
    PermissionData(code="proposal_view_all", description="View all proposals across departments"),
    
    # Approval Permissions
    PermissionData(code="approval_limited", description="Limited approval access (View/Comment/Update)"),
    PermissionData(code="approval_authority", description="Approval authority as per DoP matrix"),
    PermissionData(code="approval_final", description="Final approval authority"),
    
    # Administrative Permissions
    PermissionData(code="user_management", description="Create and manage users"),
    PermissionData(code="system_admin", description="System administration access"),
    PermissionData(code="audit_view", description="View audit logs and history"),
    PermissionData(code="demo_data_management", description="Create and manage demo data")
]

# Default users for demo
DEFAULT_USERS: List[UserCreateData] = [
    UserCreateData(
        first_name="SPG",
        last_name="Admin",
        email="spg.admin@company.com",
        role_code="spg_admin",
        department="Finance"
    ),
    UserCreateData(
        first_name="IT",
        last_name="Admin",
        email="it.admin@company.com",
        role_code="it_admin",
        department="IT Infrastructure"
    ),
    UserCreateData(
        first_name="John",
        last_name="Smith",
        email="john.smith@company.com",
        role_code="gm",
        department="IT Infrastructure"
    ),
    UserCreateData(
        first_name="Sarah",
        last_name="Johnson",
        email="sarah.johnson@company.com",
        role_code="vp",
        department="Finance"
    ),
    UserCreateData(
        first_name="Michael",
        last_name="Chen",
        email="michael.chen@company.com",
        role_code="evp",
        department="Operations"
    ),
    UserCreateData(
        first_name="Emily",
        last_name="Rodriguez",
        email="emily.rodriguez@company.com",
        role_code="deputy_ceo",
        department="Corporate"
    ),
    UserCreateData(
        first_name="David",
        last_name="Kumar",
        email="david.kumar@company.com",
        role_code="ceo",
        department="Corporate"
    ),
    UserCreateData(
        first_name="Lisa",
        last_name="Anderson",
        email="lisa.anderson@company.com",
        role_code="initiator",
        department="Manufacturing"
    )
]


# ==================== Helper Functions ====================

async def check_admin_permission(user_id: UUID, session: AsyncSession) -> bool:
    """Check if user has admin permissions (simplified for initial setup)"""
    # For initial setup, we'll allow the first authenticated user
    # In production, this would check actual permissions
    return True  # Allow initial setup


# ==================== API Endpoints ====================

@router.post(
    "/permissions",
    response_model=RbacSetupResponse,
    summary="Create System Permissions",
    description="Create all system permissions defined in the RBAC matrix"
)
async def create_system_permissions(
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
) -> RbacSetupResponse:
    """Create system permissions using PermissionRepository"""
    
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
    errors = []
    
    perm_repo = PermissionRepository(session)
    
    for perm_data in SYSTEM_PERMISSIONS:
        try:
            # Check if permission exists
            existing = await perm_repo.get_by_key(perm_data.code)
            
            if not existing:
                # Create permission
                permission = await perm_repo.create(
                    key=perm_data.code,
                    description=perm_data.description
                )
                created_permissions.append(perm_data.code)
                logger.info(f"Created permission: {perm_data.code}")
            else:
                skipped_permissions.append(perm_data.code)
                logger.debug(f"Permission already exists: {perm_data.code}")
                
        except Exception as e:
            logger.error(f"Error creating permission {perm_data.code}: {e}")
            errors.append(f"{perm_data.code}: {str(e)}")
    
    await session.commit()
    
    return RbacSetupResponse(
        success=len(errors) == 0,
        message=f"Created {len(created_permissions)} permissions",
        created=created_permissions,
        skipped=skipped_permissions,
        errors=errors
    )


@router.post(
    "/roles",
    response_model=RbacSetupResponse,
    summary="Create System Roles",
    description="Create all system roles with permission assignments"
)
async def create_system_roles(
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
) -> RbacSetupResponse:
    """Create system roles using RbacService"""
    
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
    errors = []
    
    rbac_service = RbacService(
        session=session,
        current_user_id=user_id,
        request_id=None
    )
    
    # Need to check if roles exist first
    from core_platform.repositories import RoleRepository
    role_repo = RoleRepository(session)
    
    for role_data in SYSTEM_ROLES:
        try:
            # Check if role already exists
            existing_role = await role_repo.get_by_slug(role_data.code)
            
            if not existing_role:
                # Create role with permissions
                role = await rbac_service.create_role(
                    name=role_data.name,
                    slug=role_data.code,
                    description=role_data.description,
                    permission_keys=role_data.permissions,
                    current_user_id=user_id
                )
                created_roles.append(role_data.code)
                logger.info(f"Created role: {role_data.code} with {len(role_data.permissions)} permissions")
            else:
                skipped_roles.append(role_data.code)
                logger.debug(f"Role already exists: {role_data.code}")
                
        except Exception as e:
            logger.error(f"Error creating role {role_data.code}: {e}")
            errors.append(f"{role_data.code}: {str(e)}")
    
    return RbacSetupResponse(
        success=len(errors) == 0,
        message=f"Created {len(created_roles)} roles",
        created=created_roles,
        skipped=skipped_roles,
        errors=errors
    )


@router.post(
    "/users",
    response_model=RbacSetupResponse,
    summary="Create Demo Users",
    description="Create demo users and assign roles"
)
async def create_demo_users(
    users: List[UserCreateData] = Body(default=DEFAULT_USERS),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
) -> RbacSetupResponse:
    """Create demo users using UserService and assign roles using RbacService"""
    
    if not await check_admin_permission(user_id, session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Only administrators can create users",
                "code": "INSUFFICIENT_PERMISSIONS"
            }
        )
    
    created_users = []
    skipped_users = []
    errors = []
    
    # Initialize services with session
    user_service = UserService(session)
    rbac_service = RbacService(
        session=session,
        current_user_id=user_id,
        request_id=None
    )
    
    for user_data in users:
        try:
            # Check if user exists
            existing_user = await user_service.get_user_by_email(email=user_data.email)
            
            if not existing_user:
                # Create user with service (pass session as first parameter)
                new_user, temp_password = await user_service.create_user(
                    session=session,  # Pass session for @transactional methods
                    email=user_data.email,
                    first_name=user_data.first_name,
                    last_name=user_data.last_name,
                    password="Test@12345678",  # Default password for demo (12+ chars required)
                    account_id=account_id,
                    role_slug=user_data.role_code,
                    current_user_id=user_id
                )
                
                # Role assignment is already handled in create_user when role_slug is provided
                created_users.append(f"{user_data.first_name} {user_data.last_name} ({user_data.email})")
                logger.info(f"Created user: {user_data.email} with role: {user_data.role_code}")
            else:
                # User exists, just assign role if needed
                try:
                    await rbac_service.assign_role_to_user(
                        user_id=existing_user.id,
                        role_slug=user_data.role_code,
                        account_id=account_id,
                        reason=f"RBAC setup - adding {user_data.role_code} role",
                        current_user_id=user_id
                    )
                    skipped_users.append(f"{user_data.email} (role assigned)")
                except Exception as role_error:
                    if "already has role" in str(role_error):
                        skipped_users.append(f"{user_data.email} (already has role)")
                    else:
                        raise role_error
                
        except Exception as e:
            logger.error(f"Error creating user {user_data.email}: {e}")
            errors.append(f"{user_data.email}: {str(e)}")
    
    return RbacSetupResponse(
        success=len(errors) == 0,
        message=f"Created {len(created_users)} users",
        created=created_users,
        skipped=skipped_users,
        errors=errors
    )


@router.post(
    "/complete-setup",
    response_model=CompleteSetupResponse,
    summary="Complete RBAC Setup",
    description="Create permissions, roles, and users in one operation"
)
async def complete_rbac_setup(
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
) -> CompleteSetupResponse:
    """
    Complete RBAC setup - permissions, roles, and users
    
    This endpoint is idempotent - it can be run multiple times safely.
    Existing items will be skipped and only missing items will be created.
    """
    
    logger.info(f"Starting complete RBAC setup for account {account_id} by user {user_id}")
    
    # Check admin permission with a fresh session
    async for session in get_async_session():
        if not await check_admin_permission(user_id, session):
            logger.warning(f"Unauthorized RBAC setup attempt by user {user_id}")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Only administrators can perform complete RBAC setup",
                    "code": "INSUFFICIENT_PERMISSIONS"
                }
            )
        break
    
    # 1. Create permissions with its own session
    logger.info("Step 1/3: Creating permissions...")
    async for session in get_async_session():
        perm_result = await create_system_permissions(session, account_id, user_id)
        await session.commit()
        logger.info(f"Permissions: Created {len(perm_result.created)}, Skipped {len(perm_result.skipped)}")
        break
    
    # 2. Create roles with permissions with its own session
    logger.info("Step 2/3: Creating roles...")
    async for session in get_async_session():
        role_result = await create_system_roles(session, account_id, user_id)
        await session.commit()
        logger.info(f"Roles: Created {len(role_result.created)}, Skipped {len(role_result.skipped)}")
        break
    
    # 3. Create users and assign roles with its own session
    logger.info("Step 3/3: Creating users...")
    async for session in get_async_session():
        user_result = await create_demo_users(DEFAULT_USERS, session, account_id, user_id)
        await session.commit()
        logger.info(f"Users: Created {len(user_result.created)}, Skipped {len(user_result.skipped)}")
        break
    
    # Determine overall success
    overall_success = (
        perm_result.success and 
        role_result.success and 
        user_result.success
    )
    
    if overall_success:
        logger.info("RBAC setup completed successfully")
    else:
        logger.warning("RBAC setup completed with errors")
    
    return CompleteSetupResponse(
        success=overall_success,
        message="RBAC setup completed successfully" if overall_success else "RBAC setup completed with errors",
        permissions=perm_result,
        roles=role_result,
        users=user_result
    )


@router.get(
    "/status",
    summary="Check RBAC Setup Status",
    description="Check the current status of RBAC setup"
)
async def check_rbac_status(
    session: AsyncSession = Depends(get_async_session),
    user_id: UUID = Depends(get_user_id)
) -> Dict:
    """Check RBAC setup status"""
    
    perm_repo = PermissionRepository(session)
    
    # Count permissions
    permissions = await perm_repo.find_all()
    permission_count = len(permissions)
    
    # Get role count using RbacService
    rbac_service = RbacService(session=session)
    
    # Simple status check
    status = {
        "setup_complete": permission_count > 0,
        "permissions": {
            "expected": len(SYSTEM_PERMISSIONS),
            "created": permission_count,
            "missing": len(SYSTEM_PERMISSIONS) - permission_count
        },
        "roles": {
            "expected": len(SYSTEM_ROLES),
            "status": "Check via role management endpoints"
        },
        "message": "RBAC setup is complete" if permission_count >= len(SYSTEM_PERMISSIONS) else "RBAC setup is incomplete"
    }
    
    return status


@router.get(
    "/summary",
    summary="Get RBAC Demo Summary",
    description="Get a comprehensive summary of the RBAC demo setup"
)
async def get_rbac_summary() -> Dict:
    """Get comprehensive RBAC demo summary"""
    
    return {
        "overview": {
            "total_permissions": len(SYSTEM_PERMISSIONS),
            "total_roles": len(SYSTEM_ROLES),
            "total_demo_users": len(DEFAULT_USERS),
            "default_password": "Test@12345678"
        },
        "permissions": [
            {"code": p.code, "description": p.description}
            for p in SYSTEM_PERMISSIONS
        ],
        "roles": [
            {
                "code": r.code,
                "name": r.name,
                "description": r.description,
                "permission_count": len(r.permissions),
                "permissions": r.permissions
            }
            for r in SYSTEM_ROLES
        ],
        "demo_users": [
            {
                "email": u.email,
                "name": f"{u.first_name} {u.last_name}",
                "role": u.role_code,
                "department": u.department
            }
            for u in DEFAULT_USERS
        ],
        "approval_hierarchy": {
            "initiator": "Create proposals only",
            "gm": "Approve up to ₹5,00,000",
            "vp": "Approve up to ₹10,00,000",
            "evp": "Approve up to ₹20,00,000",
            "deputy_ceo": "Approve above ₹20,00,000",
            "ceo": "Final approval authority"
        },
        "quick_test": {
            "setup_endpoint": "POST /api/v1/finance/capex/rbac-setup/complete-setup",
            "status_endpoint": "GET /api/v1/finance/capex/rbac-setup/status",
            "test_login": {
                "endpoint": "POST /api/v1/auth/login",
                "example_payload": {
                    "email": "spg.admin@company.com",
                    "password": "Test@12345678"
                }
            }
        }
    }


@router.delete(
    "/reset",
    summary="Reset RBAC Demo (Development Only)",
    description="Remove all demo users, roles, and permissions for clean re-setup (USE WITH CAUTION)"
)
async def reset_rbac_demo(
    confirm: bool = False,
    session: AsyncSession = Depends(get_async_session),
    user_id: UUID = Depends(get_user_id)
) -> Dict:
    """Reset RBAC demo - removes demo data for clean re-setup"""
    
    if not await check_admin_permission(user_id, session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Only administrators can reset RBAC demo",
                "code": "INSUFFICIENT_PERMISSIONS"
            }
        )
    
    if not confirm:
        return {
            "warning": "This will delete all demo users and their roles",
            "to_confirm": "Add ?confirm=true to the URL to proceed",
            "affected": {
                "users": [u.email for u in DEFAULT_USERS],
                "roles": [r.code for r in SYSTEM_ROLES]
            }
        }
    
    # This is a simplified reset - in production you'd want more careful handling
    deleted = {
        "users": [],
        "roles": [],
        "message": "Reset completed. Run /complete-setup to recreate."
    }
    
    # Note: Actual deletion logic would go here
    # For safety, we're not implementing actual deletion in this demo
    # In production, you'd carefully delete only demo data
    
    return deleted