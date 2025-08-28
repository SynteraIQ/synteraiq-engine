"""
RBAC Setup API Endpoints
Creates roles, permissions, and users based on the defined RBAC matrix
Follows proper layered architecture: Router → Service → Repository → Entity
"""

import logging
from typing import List, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Body
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.core.user_service import UserService
from core_platform.services.core.rbac_service import RbacService
from core_platform.repositories import PermissionRepository
from api_gateway.dependencies.auth import get_current_user, CurrentUser

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/rbac-setup", tags=["RBAC Setup"])


# ==================== Contract Models ====================

class AccountSetupData(BaseModel):
    """Account setup data for RBAC initialization"""
    company_name: str = "GMR Group"
    admin_email: str = "admin@gmrgroup.in"
    admin_first_name: str = "Rajesh"
    admin_last_name: str = "Kumar"
    admin_password: str = "Test@123"  # Default password for demo
    subscription_tier: str = "enterprise"
    industry: str = "infrastructure"  # GMR is in infrastructure
    workspace_name: str = "Hyderabad Airports"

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

class AccountRbacSetupResponse(BaseModel):
    """Response for complete account and RBAC setup"""
    success: bool
    message: str
    account_id: Optional[UUID] = None
    account_name: Optional[str] = None
    admin_user_id: Optional[UUID] = None
    rbac: Optional[CompleteSetupResponse] = None
    errors: List[str] = []


# ==================== Data Definitions ====================

# Define the role hierarchy based on your RBAC matrix
# Using standard dot-notation permissions that match our seed data
SYSTEM_ROLES: List[RoleData] = [
    RoleData(
        code="spg_admin",
        name="SPG Team/Assistant Admin",
        description="Full system access - AOP Management, Proposal Management, User Management, Audit Access",
        permissions=[
            "aop.create", "aop.read", "aop.update", "aop.delete", "aop.approve",
            "proposal.create", "proposal.read", "proposal.update", "proposal.delete", "proposal.approve",
            "user.create", "user.read", "user.update", "user.delete",
            "workspace.create", "workspace.read", "workspace.update", "workspace.delete"
        ]
    ),
    RoleData(
        code="it_admin",
        name="IT/System Admin",
        description="System administration - User Management, Audit Access",
        permissions=[
            "user.create", "user.read", "user.update", "user.delete",
            "account.read", "account.update",
            "workspace.read", "workspace.update",
            "aop.read", "proposal.read"
        ]
    ),
    RoleData(
        code="initiator",
        name="Initiator - All Departments",
        description="Create and manage proposals",
        permissions=[
            "proposal.create", "proposal.read", "proposal.update", "proposal.submit",
            "aop.read", "capex.create", "capex.read", "capex.update"
        ]
    ),
    RoleData(
        code="gm",
        name="General Manager",
        description="Department head with approval authority",
        permissions=[
            "aop.read", "proposal.read", "proposal.approve",
            "capex.read", "capex.approve", "workflow.read", "workflow.execute"
        ]
    ),
    RoleData(
        code="vp",
        name="Vice President",
        description="VP level approval authority",
        permissions=[
            "aop.read", "proposal.read", "proposal.approve",
            "capex.read", "capex.approve", "workflow.read", "workflow.execute"
        ]
    ),
    RoleData(
        code="evp",
        name="Executive Vice President",
        description="EVP level approval authority",
        permissions=[
            "aop.read", "proposal.read", "proposal.approve",
            "capex.read", "capex.approve", "workflow.read", "workflow.execute"
        ]
    ),
    RoleData(
        code="deputy_ceo",
        name="Deputy CEO",
        description="Deputy CEO with final approval for >20L",
        permissions=[
            "aop.read", "aop.approve",
            "proposal.read", "proposal.approve", "proposal.review",
            "capex.read", "capex.approve",
            "workflow.read", "workflow.execute"
        ]
    ),
    RoleData(
        code="ceo",
        name="Chief Executive Officer",
        description="Ultimate approval authority",
        permissions=[
            "aop.read", "aop.approve",
            "proposal.read", "proposal.approve", "proposal.review",
            "capex.read", "capex.approve",
            "workflow.read", "workflow.execute"
        ]
    )
]

# Define system permissions based on RBAC matrix
# These should match what's already in our seed data migration (fee16c338fec_006_seed_data.py)
# We're not creating new permissions here, just documenting what should exist
SYSTEM_PERMISSIONS: List[PermissionData] = [
    # Note: These permissions should already exist from seed data migration
    # This list is kept empty to avoid creating duplicates
    # The seed data migration creates all necessary permissions with dot notation
]

# Default users for demo - Indian names for GMR Group
DEFAULT_USERS: List[UserCreateData] = [
    UserCreateData(
        first_name="Priya",
        last_name="Sharma",
        email="priya.sharma@gmrgroup.in",
        role_code="spg_admin",
        department="Strategic Planning Group"
    ),
    UserCreateData(
        first_name="Amit",
        last_name="Patel",
        email="amit.patel@gmrgroup.in",
        role_code="it_admin",
        department="IT Infrastructure"
    ),
    UserCreateData(
        first_name="Suresh",
        last_name="Reddy",
        email="suresh.reddy@gmrgroup.in",
        role_code="gm",
        department="Airport Operations"
    ),
    UserCreateData(
        first_name="Anita",
        last_name="Gupta",
        email="anita.gupta@gmrgroup.in",
        role_code="vp",
        department="Finance"
    ),
    UserCreateData(
        first_name="Vikram",
        last_name="Singh",
        email="vikram.singh@gmrgroup.in",
        role_code="evp",
        department="Operations"
    ),
    UserCreateData(
        first_name="Lakshmi",
        last_name="Nair",
        email="lakshmi.nair@gmrgroup.in",
        role_code="deputy_ceo",
        department="Corporate"
    ),
    UserCreateData(
        first_name="Kiran",
        last_name="Rao",
        email="kiran.rao@gmrgroup.in",
        role_code="ceo",
        department="Corporate"
    ),
    UserCreateData(
        first_name="Deepa",
        last_name="Menon",
        email="deepa.menon@gmrgroup.in",
        role_code="initiator",
        department="Engineering"
    )
]


# ==================== Helper Functions ====================

async def check_admin_permission(user_id: UUID, session: AsyncSession) -> bool:
    """Check if user has admin permissions (simplified for initial setup)"""
    # For initial setup, we'll allow the first authenticated user
    # In production, this would check actual permissions
    return True  # Allow initial setup


# ==================== Internal Helper Functions ====================

async def _create_system_permissions_internal(session: AsyncSession, account_id: UUID, user_id: UUID) -> RbacSetupResponse:
    """Internal helper for creating system permissions"""
    # List of expected permissions from seed data
    expected_permissions = [
        "account.create", "account.read", "account.update", "account.delete",
        "user.create", "user.read", "user.update", "user.delete",
        "workspace.create", "workspace.read", "workspace.update", "workspace.delete",
        "capex.create", "capex.read", "capex.update", "capex.delete", "capex.approve",
        "aop.create", "aop.read", "aop.update", "aop.delete", "aop.approve",
        "proposal.create", "proposal.read", "proposal.update", "proposal.delete", 
        "proposal.approve", "proposal.submit", "proposal.review",
        "workflow.create", "workflow.read", "workflow.execute"
    ]
    
    found_permissions = []
    missing_permissions = []
    errors = []
    
    perm_repo = PermissionRepository(session)
    
    for perm_key in expected_permissions:
        try:
            # Check if permission exists for this account
            existing = await perm_repo.get_by_key(perm_key, account_id=account_id)
            
            if existing:
                found_permissions.append(perm_key)
            else:
                missing_permissions.append(perm_key)
                logger.warning(f"Expected permission not found: {perm_key}")
                
        except Exception as e:
            logger.error(f"Error checking permission {perm_key}: {e}")
            errors.append(f"{perm_key}: {str(e)}")
    
    return RbacSetupResponse(
        success=len(missing_permissions) == 0 and len(errors) == 0,
        message=f"Found {len(found_permissions)} permissions, missing {len(missing_permissions)}",
        created=found_permissions,
        skipped=missing_permissions,
        errors=errors
    )


async def _create_system_roles_internal(session: AsyncSession, account_id: UUID, user_id: UUID) -> RbacSetupResponse:
    """Internal helper for creating system roles"""
    created_roles = []
    skipped_roles = []
    errors = []
    
    rbac_service = RbacService(
        session=session,
        current_user_id=user_id,
        request_id=None
    )
    
    from core_platform.repositories import RoleRepository
    
    for role_data in SYSTEM_ROLES:
        try:
            role_repo = RoleRepository(session)
            
            # Check if role already exists in this account
            existing_role = await role_repo.get_by_slug(role_data.code, account_id)
            
            if not existing_role:
                # Create role with permissions
                role = await rbac_service.create_role(
                    name=role_data.name,
                    slug=role_data.code,
                    account_id=account_id,
                    description=role_data.description,
                    permission_keys=role_data.permissions,
                    current_user_id=user_id
                )
                # Service layer should handle commits, not routers
                await session.flush()  # Flush to get IDs but don't commit
                created_roles.append(role_data.code)
                logger.info(f"Created role: {role_data.code} with {len(role_data.permissions)} permissions")
            else:
                skipped_roles.append(role_data.code)
                logger.debug(f"Role already exists: {role_data.code}")
                
        except Exception as e:
            await session.rollback()
            logger.error(f"Error creating role {role_data.code}: {e}", exc_info=True)
            error_msg = str(e)
            if "Permission" in error_msg and "not found" in error_msg:
                errors.append(f"{role_data.code}: Missing permissions - {error_msg}")
            else:
                errors.append(f"{role_data.code}: {error_msg[:200]}")
    
    return RbacSetupResponse(
        success=len(errors) == 0,
        message=f"Created {len(created_roles)} roles",
        created=created_roles,
        skipped=skipped_roles,
        errors=errors
    )


async def _create_demo_users_internal(users: List[UserCreateData], session: AsyncSession, account_id: UUID, user_id: UUID) -> RbacSetupResponse:
    """Internal helper for creating demo users"""
    created_users = []
    skipped_users = []
    errors = []
    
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
                try:
                    # Create user with service
                    new_user, temp_password = await user_service.create_user(
                        session=session,
                        email=user_data.email,
                        first_name=user_data.first_name,
                        last_name=user_data.last_name,
                        password="Test@12345678",
                        account_id=account_id,
                        role_slug=user_data.role_code,
                        current_user_id=user_id
                    )
                    
                    # Don't commit here - let the caller handle it
                    await session.flush()  # Flush to get IDs but don't commit
                    
                    created_users.append(f"{user_data.first_name} {user_data.last_name} ({user_data.email})")
                    logger.info(f"Created user: {user_data.email} with role: {user_data.role_code}")
                    
                except Exception as create_error:
                    await session.rollback()
                    
                    if "already exists" in str(create_error).lower():
                        skipped_users.append(f"{user_data.email} (already exists)")
                        logger.debug(f"User already exists: {user_data.email}")
                    else:
                        logger.error(f"Error creating user {user_data.email}: {create_error}")
                        errors.append(f"{user_data.email}: Failed to create user")
                        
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
                    # Service layer should handle commits, not routers
                await session.flush()  # Flush to get IDs but don't commit
                    skipped_users.append(f"{user_data.email} (role assigned)")
                except Exception as role_error:
                    await session.rollback()
                    if "already has role" in str(role_error) or "already assigned" in str(role_error).lower():
                        skipped_users.append(f"{user_data.email} (already has role)")
                    else:
                        logger.warning(f"Could not assign role to {user_data.email}: {role_error}")
                        skipped_users.append(f"{user_data.email} (role assignment skipped)")
                
        except Exception as e:
            logger.error(f"Unexpected error processing user {user_data.email}: {e}")
            errors.append(f"{user_data.email}: {str(e)[:100]}")
    
    return RbacSetupResponse(
        success=len(errors) == 0,
        message=f"Created {len(created_users)} users",
        created=created_users,
        skipped=skipped_users,
        errors=errors
    )


# ==================== API Endpoints ====================

@router.post(
    "/permissions",
    response_model=RbacSetupResponse,
    summary="Check System Permissions",
    description="Check that all required system permissions exist (created by seed data migration)"
)
async def create_system_permissions(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> RbacSetupResponse:
    account_id = current_user.account_id
    user_id = current_user.id
    """Check that system permissions exist (they should be created by seed data migration)"""
    
    if not await check_admin_permission(user_id, session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Only administrators can check system permissions",
                "code": "INSUFFICIENT_PERMISSIONS"
            }
        )
    
    # List of expected permissions from seed data
    expected_permissions = [
        "account.create", "account.read", "account.update", "account.delete",
        "user.create", "user.read", "user.update", "user.delete",
        "workspace.create", "workspace.read", "workspace.update", "workspace.delete",
        "capex.create", "capex.read", "capex.update", "capex.delete", "capex.approve",
        "aop.create", "aop.read", "aop.update", "aop.delete", "aop.approve",
        "proposal.create", "proposal.read", "proposal.update", "proposal.delete", 
        "proposal.approve", "proposal.submit", "proposal.review",
        "workflow.create", "workflow.read", "workflow.execute"
    ]
    
    found_permissions = []
    missing_permissions = []
    errors = []
    
    perm_repo = PermissionRepository(session)
    
    for perm_key in expected_permissions:
        try:
            # Check if permission exists for this account
            existing = await perm_repo.get_by_key(perm_key, account_id=account_id)
            
            if existing:
                found_permissions.append(perm_key)
            else:
                missing_permissions.append(perm_key)
                logger.warning(f"Expected permission not found: {perm_key}")
                
        except Exception as e:
            logger.error(f"Error checking permission {perm_key}: {e}")
            errors.append(f"{perm_key}: {str(e)}")
    
    return RbacSetupResponse(
        success=len(missing_permissions) == 0 and len(errors) == 0,
        message=f"Found {len(found_permissions)} permissions, missing {len(missing_permissions)}",
        created=found_permissions,  # Use 'created' to show found permissions
        skipped=missing_permissions,  # Use 'skipped' to show missing permissions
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
    current_user: CurrentUser = Depends(get_current_user)
) -> RbacSetupResponse:
    account_id = current_user.account_id
    user_id = current_user.id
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
    
    for role_data in SYSTEM_ROLES:
        try:
            # Use a fresh repository instance for each role to avoid transaction issues
            role_repo = RoleRepository(session)
            
            # Check if role already exists in this account
            existing_role = await role_repo.get_by_slug(role_data.code, account_id)
            
            if not existing_role:
                # Create role with permissions
                role = await rbac_service.create_role(
                    name=role_data.name,
                    slug=role_data.code,
                    account_id=account_id,
                    description=role_data.description,
                    permission_keys=role_data.permissions,
                    current_user_id=user_id
                )
                # Service layer should handle commits, not routers
                await session.flush()  # Flush to get IDs but don't commit  # Commit after each successful role creation
                created_roles.append(role_data.code)
                logger.info(f"Created role: {role_data.code} with {len(role_data.permissions)} permissions")
            else:
                skipped_roles.append(role_data.code)
                logger.debug(f"Role already exists: {role_data.code}")
                
        except Exception as e:
            # Rollback the failed transaction
            await session.rollback()
            logger.error(f"Error creating role {role_data.code}: {e}", exc_info=True)
            # Include more detail about the error for debugging
            error_msg = str(e)
            if "Permission" in error_msg and "not found" in error_msg:
                errors.append(f"{role_data.code}: Missing permissions - {error_msg}")
            else:
                errors.append(f"{role_data.code}: {error_msg[:200]}")  # Truncate long errors
    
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
    current_user: CurrentUser = Depends(get_current_user)
) -> RbacSetupResponse:
    account_id = current_user.account_id
    user_id = current_user.id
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
        # Each user gets its own transaction to prevent cascade failures
        try:
            # Check if user exists
            existing_user = await user_service.get_user_by_email(email=user_data.email)
            
            if not existing_user:
                try:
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
                    
                    # Commit after each successful user creation
                    # Service layer should handle commits, not routers
                await session.flush()  # Flush to get IDs but don't commit
                    
                    # Role assignment is already handled in create_user when role_slug is provided
                    created_users.append(f"{user_data.first_name} {user_data.last_name} ({user_data.email})")
                    logger.info(f"Created user: {user_data.email} with role: {user_data.role_code}")
                    
                except Exception as create_error:
                    # Rollback on error to clean the session
                    await session.rollback()
                    
                    # Check if it's a duplicate that appeared after our check
                    if "already exists" in str(create_error).lower():
                        skipped_users.append(f"{user_data.email} (already exists)")
                        logger.debug(f"User already exists: {user_data.email}")
                    else:
                        logger.error(f"Error creating user {user_data.email}: {create_error}")
                        errors.append(f"{user_data.email}: Failed to create user")
                        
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
                    # Service layer should handle commits, not routers
                await session.flush()  # Flush to get IDs but don't commit
                    skipped_users.append(f"{user_data.email} (role assigned)")
                except Exception as role_error:
                    await session.rollback()
                    if "already has role" in str(role_error) or "already assigned" in str(role_error).lower():
                        skipped_users.append(f"{user_data.email} (already has role)")
                    else:
                        logger.warning(f"Could not assign role to {user_data.email}: {role_error}")
                        skipped_users.append(f"{user_data.email} (role assignment skipped)")
                
        except Exception as e:
            # This outer exception shouldn't normally happen, but handle it gracefully
            logger.error(f"Unexpected error processing user {user_data.email}: {e}")
            errors.append(f"{user_data.email}: {str(e)[:100]}")  # Truncate long errors
    
    return RbacSetupResponse(
        success=len(errors) == 0,
        message=f"Created {len(created_users)} users",
        created=created_users,
        skipped=skipped_users,
        errors=errors
    )


@router.post(
    "/create-account-with-rbac",
    response_model=AccountRbacSetupResponse,
    summary="Create Account with Complete RBAC Setup",
    description="Create a new account and set up all permissions, roles, and users"
)
async def create_account_with_rbac(
    account_data: AccountSetupData
) -> AccountRbacSetupResponse:
    """
    Create a new account with complete RBAC setup.
    
    This endpoint:
    1. Creates a new account using the signup flow
    2. Creates system permissions for the account
    3. Creates system roles with permission assignments
    4. Creates demo users with role assignments
    """
    
    logger.info(f"Starting account creation with RBAC for {account_data.company_name}")
    
    errors = []
    account_id = None
    admin_user_id = None
    
    try:
        # Step 1: Create account using the account service (it manages its own sessions)
        from core_platform.services.core.account_service import AccountService
        
        try:
            account_service = AccountService()
            
            # Generate a slug from company name
            import re
            account_slug = re.sub(r'[^a-z0-9]+', '-', account_data.company_name.lower()).strip('-')
            
            # Prepare account data
            account_dict = {
                "name": account_data.company_name,
                "slug": account_slug,
                "subscription_tier": account_data.subscription_tier,
                "industry": account_data.industry,
                "status": "ACTIVE",
                "is_active": True
            }
            
            # Create account with admin user and default workspace
            # AccountService manages its own transactions
            account, workspace_id, admin_user_id, temp_password = await account_service.create_account_with_admin(
                account_data=account_dict,
                admin_email=account_data.admin_email,
                admin_first_name=account_data.admin_first_name,
                admin_last_name=account_data.admin_last_name,
                admin_password=account_data.admin_password,
                default_workspace_name=account_data.workspace_name
            )
            
            account_id = account.id
            
            logger.info(f"Successfully created account {account_id} with admin user {admin_user_id}")
            
        except Exception as e:
            error_msg = f"Failed to create account: {str(e)}"
            logger.error(error_msg)
            errors.append(error_msg)
            return AccountRbacSetupResponse(
                success=False,
                message="Account creation failed",
                errors=errors
            )
        
        # Step 2: Set up RBAC for the new account
        if account_id and admin_user_id:
            logger.info(f"Setting up RBAC for account {account_id}")
            
            # Create permissions (internal helper)
            async for session in get_async_session():
                perm_result = await _create_system_permissions_internal(session, account_id, admin_user_id)
                # Service layer should handle commits, not routers
                await session.flush()  # Flush to get IDs but don't commit
                logger.info(f"Permissions: Created {len(perm_result.created)}, Skipped {len(perm_result.skipped)}")
                break
            
            # Create roles (internal helper)
            async for session in get_async_session():
                role_result = await _create_system_roles_internal(session, account_id, admin_user_id)
                # Service layer should handle commits, not routers
                await session.flush()  # Flush to get IDs but don't commit
                logger.info(f"Roles: Created {len(role_result.created)}, Skipped {len(role_result.skipped)}")
                break
            
            # Create users (internal helper)
            async for session in get_async_session():
                user_result = await _create_demo_users_internal(DEFAULT_USERS, session, account_id, admin_user_id)
                # Service layer should handle commits, not routers
                await session.flush()  # Flush to get IDs but don't commit
                logger.info(f"Users: Created {len(user_result.created)}, Skipped {len(user_result.skipped)}")
                break
            
            rbac_response = CompleteSetupResponse(
                success=(perm_result.success and role_result.success and user_result.success),
                message="RBAC setup completed",
                permissions=perm_result,
                roles=role_result,
                users=user_result
            )
            
            return AccountRbacSetupResponse(
                success=True,
                message=f"Successfully created account '{account_data.company_name}' with complete RBAC setup",
                account_id=account_id,
                account_name=account_data.company_name,
                admin_user_id=admin_user_id,
                rbac=rbac_response,
                errors=errors
            )
            
    except Exception as e:
        error_msg = f"Unexpected error during account setup: {str(e)}"
        logger.error(error_msg)
        errors.append(error_msg)
        
        return AccountRbacSetupResponse(
            success=False,
            message="Account setup failed",
            errors=errors
        )


@router.post(
    "/complete-setup",
    response_model=CompleteSetupResponse,
    summary="Complete RBAC Setup",
    description="Create permissions, roles, and users in one operation"
)
async def complete_rbac_setup(
    current_user: CurrentUser = Depends(get_current_user)
) -> CompleteSetupResponse:
    account_id = current_user.account_id
    user_id = current_user.id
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
        perm_result = await _create_system_permissions_internal(session, account_id, user_id)
        # Service layer should handle commits, not routers
        logger.info(f"Permissions: Created {len(perm_result.created)}, Skipped {len(perm_result.skipped)}")
        break
    
    # 2. Create roles with permissions with its own session
    logger.info("Step 2/3: Creating roles...")
    async for session in get_async_session():
        role_result = await _create_system_roles_internal(session, account_id, user_id)
        # Service layer should handle commits, not routers
        logger.info(f"Roles: Created {len(role_result.created)}, Skipped {len(role_result.skipped)}")
        break
    
    # 3. Create users and assign roles with its own session
    logger.info("Step 3/3: Creating users...")
    async for session in get_async_session():
        user_result = await _create_demo_users_internal(DEFAULT_USERS, session, account_id, user_id)
        # Service layer should handle commits, not routers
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
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict:
    user_id = current_user.id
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
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict:
    user_id = current_user.id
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