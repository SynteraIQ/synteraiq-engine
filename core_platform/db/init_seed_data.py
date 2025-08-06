"""
Initialize seed data for development environment.

This script creates test accounts, users, roles, and permissions
for development and testing purposes.
"""

import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import async_engine, AsyncSessionLocal
from core_platform.entities.core import (
    Account, AccountStatus, AccountType,
    User, UserStatus,
    Role, Permission,
    UserRole, RoleScope,
    Workspace, WorkspaceType,
)

logger = logging.getLogger(__name__)

# System roles that should exist
SYSTEM_ROLES = {
    "super_admin": {
        "name": "Super Administrator",
        "description": "Platform-wide administrator with full access",
        "permissions": ["*"]
    },
    "account_owner": {
        "name": "Account Owner",
        "description": "Full control over an account",
        "permissions": ["account:*", "workspace:*", "user:*", "role:*"]
    },
    "account_admin": {
        "name": "Account Administrator", 
        "description": "Manage account settings and users",
        "permissions": ["account:read", "account:update", "user:*", "role:read"]
    },
    "workspace_admin": {
        "name": "Workspace Administrator",
        "description": "Manage workspace settings and projects",
        "permissions": ["workspace:*", "project:*"]
    },
    "user": {
        "name": "User",
        "description": "Basic user with limited permissions",
        "permissions": ["account:read", "workspace:read", "project:read"]
    }
}

# Test accounts to create
TEST_ACCOUNTS = [
    {
        "name": "Acme Corporation",
        "slug": "acme-corp",
        "display_name": "ACME Corp",
        "type": AccountType.ENTERPRISE,
        "country": "USA",
        "currency": "USD",
        "timezone": "America/New_York",
        "subscription_tier": "enterprise"
    },
    {
        "name": "Tech Startup Inc",
        "slug": "tech-startup",
        "display_name": "Tech Startup",
        "type": AccountType.BUSINESS,
        "country": "IND",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "subscription_tier": "professional"
    }
]

# Test users to create
TEST_USERS = [
    {
        "email": "admin@example.com",
        "username": "admin",
        "display_name": "System Admin",
        "password": "admin123",  # In production, use proper password hashing
        "is_superuser": True
    },
    {
        "email": "john@acme.com",
        "username": "john_doe",
        "display_name": "John Doe",
        "password": "password123",
        "is_superuser": False
    },
    {
        "email": "jane@techstartup.com",
        "username": "jane_smith",
        "display_name": "Jane Smith",
        "password": "password123",
        "is_superuser": False
    }
]


async def create_permissions(session: AsyncSession) -> dict[str, UUID]:
    """Create system permissions."""
    permissions = {}
    
    # Define permission patterns
    permission_patterns = [
        # Account permissions
        "account:create", "account:read", "account:update", "account:delete",
        # Workspace permissions
        "workspace:create", "workspace:read", "workspace:update", "workspace:delete",
        # User permissions
        "user:create", "user:read", "user:update", "user:delete",
        # Role permissions
        "role:create", "role:read", "role:update", "role:delete",
        # Project permissions
        "project:create", "project:read", "project:update", "project:delete",
        # Wildcard
        "*"
    ]
    
    for pattern in permission_patterns:
        # Check if permission exists
        stmt = select(Permission).where(Permission.name == pattern)
        result = await session.execute(stmt)
        permission = result.scalar_one_or_none()
        
        if not permission:
            permission = Permission(
                name=pattern,
                description=f"Permission for {pattern}"
            )
            session.add(permission)
            await session.flush()
        
        permissions[pattern] = permission.id
    
    return permissions


async def create_roles(session: AsyncSession, permissions: dict[str, UUID]) -> dict[str, UUID]:
    """Create system roles."""
    roles = {}
    
    for role_key, role_data in SYSTEM_ROLES.items():
        # Check if role exists
        stmt = select(Role).where(Role.name == role_data["name"])
        result = await session.execute(stmt)
        role = result.scalar_one_or_none()
        
        if not role:
            role = Role(
                name=role_data["name"],
                description=role_data["description"],
                account_id=None  # System roles don't belong to specific accounts
            )
            session.add(role)
            await session.flush()
            
            # TODO: Add role-permission mappings when that table is created
        
        roles[role_key] = role.id
    
    return roles


async def create_users(session: AsyncSession) -> dict[str, UUID]:
    """Create test users."""
    users = {}
    
    for user_data in TEST_USERS:
        # Check if user exists
        stmt = select(User).where(User.email == user_data["email"])
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            # TODO: Use proper password hashing
            from core_platform.auth.password import hash_password
            
            user = User(
                email=user_data["email"],
                username=user_data["username"],
                display_name=user_data["display_name"],
                password_hash=hash_password(user_data["password"]),
                status=UserStatus.ACTIVE,
                email_verified=True
            )
            session.add(user)
            await session.flush()
        
        users[user_data["username"]] = user.id
    
    return users


async def create_accounts(session: AsyncSession) -> dict[str, UUID]:
    """Create test accounts."""
    accounts = {}
    
    for account_data in TEST_ACCOUNTS:
        # Check if account exists
        stmt = select(Account).where(Account.slug == account_data["slug"])
        result = await session.execute(stmt)
        account = result.scalar_one_or_none()
        
        if not account:
            # Use repository to create account with all configurations
            from core_platform.data_layer import AccountRepository
            repo = AccountRepository(session)
            
            account = await repo.create(
                name=account_data["name"],
                slug=account_data["slug"],
                display_name=account_data["display_name"],
                account_type=account_data["type"],
                country=account_data["country"],
                currency=account_data["currency"],
                timezone=account_data["timezone"],
                subscription_tier=account_data["subscription_tier"]
            )
        
        accounts[account_data["slug"]] = account.id
    
    return accounts


async def assign_user_roles(
    session: AsyncSession,
    users: dict[str, UUID],
    accounts: dict[str, UUID],
    roles: dict[str, UUID]
):
    """Assign roles to users."""
    # Admin gets super admin role (global)
    admin_role = UserRole(
        user_id=users["admin"],
        role_id=roles["super_admin"],
        scope=RoleScope.GLOBAL,
        account_id=None,
        workspace_id=None
    )
    session.add(admin_role)
    
    # John gets account owner role for Acme
    john_role = UserRole(
        user_id=users["john_doe"],
        role_id=roles["account_owner"],
        scope=RoleScope.ACCOUNT,
        account_id=accounts["acme-corp"],
        workspace_id=None
    )
    session.add(john_role)
    
    # Jane gets account admin role for Tech Startup
    jane_role = UserRole(
        user_id=users["jane_smith"],
        role_id=roles["account_admin"],
        scope=RoleScope.ACCOUNT,
        account_id=accounts["tech-startup"],
        workspace_id=None
    )
    session.add(jane_role)


async def create_workspaces(session: AsyncSession, accounts: dict[str, UUID]):
    """Create test workspaces."""
    workspaces = [
        {
            "account_id": accounts["acme-corp"],
            "name": "Engineering",
            "slug": "engineering",
            "type": WorkspaceType.DEPARTMENT,
            "description": "Engineering department"
        },
        {
            "account_id": accounts["acme-corp"],
            "name": "Marketing",
            "slug": "marketing",
            "type": WorkspaceType.DEPARTMENT,
            "description": "Marketing department"
        },
        {
            "account_id": accounts["tech-startup"],
            "name": "Product Team",
            "slug": "product-team",
            "type": WorkspaceType.TEAM,
            "description": "Product development team"
        }
    ]
    
    for ws_data in workspaces:
        # Check if workspace exists
        stmt = select(Workspace).where(
            Workspace.account_id == ws_data["account_id"],
            Workspace.slug == ws_data["slug"]
        )
        result = await session.execute(stmt)
        workspace = result.scalar_one_or_none()
        
        if not workspace:
            workspace = Workspace(**ws_data)
            session.add(workspace)


async def init_seed_data():
    """Initialize seed data for development."""
    logger.info("Initializing seed data...")
    
    async with AsyncSessionLocal() as session:
        try:
            # Create in order
            logger.info("Creating permissions...")
            permissions = await create_permissions(session)
            
            logger.info("Creating roles...")
            roles = await create_roles(session, permissions)
            
            logger.info("Creating users...")
            users = await create_users(session)
            
            logger.info("Creating accounts...")
            accounts = await create_accounts(session)
            
            logger.info("Assigning user roles...")
            await assign_user_roles(session, users, accounts, roles)
            
            logger.info("Creating workspaces...")
            await create_workspaces(session, accounts)
            
            await session.commit()
            logger.info("Seed data initialized successfully!")
            
        except Exception as e:
            logger.error(f"Error initializing seed data: {e}")
            await session.rollback()
            raise


async def check_if_empty() -> bool:
    """Check if database is empty (needs seeding)."""
    async with AsyncSessionLocal() as session:
        # Check if any accounts exist
        stmt = select(Account).limit(1)
        result = await session.execute(stmt)
        return result.first() is None


async def init_db():
    """Initialize database with seed data if empty."""
    if await check_if_empty():
        await init_seed_data()
    else:
        logger.info("Database already has data, skipping seed initialization")


if __name__ == "__main__":
    asyncio.run(init_db())