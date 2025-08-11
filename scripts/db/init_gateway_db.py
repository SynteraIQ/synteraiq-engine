#!/usr/bin/env python3
"""
Initialize database for API Gateway with demo data

This script creates all tables and populates them with demo data
using the core_platform entities.
"""

import asyncio
import os
import sys
from datetime import datetime, timezone
from uuid import uuid4

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

# Import all entities to register them with SQLAlchemy
from core_platform.entities.core import (
    Base,
    Account, AccountType, AccountStatus,
    User, UserStatus,
    Role,
    Permission,
    UserRole, RoleScope,
    Workspace, WorkspaceType
)
# Import finance entities to create their tables
from core_platform.entities.finance import (
    AOPProject, AOPProjectYear,
    ProjectType, ProjectNature, ProjectPriority, ProjectStatus
)
from passlib.context import CryptContext

# Create password context for hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return pwd_context.hash(password)

# Database URL
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_engine"
)


async def init_database():
    """Initialize database with tables and demo data."""
    
    # First run Alembic migrations to create/update schema
    print("Running Alembic migrations...")
    import subprocess
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    alembic_cmd = os.path.join(project_root, "venv", "bin", "alembic")
    if not os.path.exists(alembic_cmd):
        # Fallback to system alembic
        alembic_cmd = "alembic"
    
    result = subprocess.run(
        [alembic_cmd, "upgrade", "head"],
        capture_output=True,
        text=True,
        cwd=project_root
    )
    if result.returncode != 0:
        print(f"Error running migrations: {result.stderr}")
        # Continue anyway as tables might already exist
    else:
        print("Migrations completed successfully")
    
    # Create async engine
    engine = create_async_engine(DATABASE_URL, echo=True)
    
    # Note: Tables are created by Alembic migrations above
    # No need to create tables with metadata.create_all since migrations handle it
    
    # Create async session
    async_session = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        try:
            # Check if demo data already exists
            from sqlalchemy import select
            result = await session.execute(
                select(Account).where(Account.slug == "demo-account")
            )
            if result.scalar_one_or_none():
                print("Demo data already exists. Skipping...")
                return
            
            print("\nCreating demo data...")
            
            # 1. Create accounts - Demo Company and Example Corp for test@example.com
            demo_account = Account(
                id=uuid4(),
                name="Demo Company",
                slug="demo-account",
                display_name="Demo Company Inc.",
                type=AccountType.BUSINESS,
                status=AccountStatus.ACTIVE,
                settings={
                    "features": {
                        "ai_enabled": True,
                        "multi_workspace": True
                    }
                }
            )
            session.add(demo_account)
            print(f"✓ Created account: {demo_account.name}")
            
            # Create Example Corp for test@example.com
            example_account = Account(
                id=uuid4(),
                name="Example Corporation",
                slug="example-corp",
                display_name="Example Corp",
                type=AccountType.ENTERPRISE,
                status=AccountStatus.ACTIVE,
                settings={
                    "features": {
                        "ai_enabled": True,
                        "multi_workspace": True,
                        "aop_projects": True
                    }
                }
            )
            session.add(example_account)
            print(f"✓ Created account: {example_account.name}")
            
            # 2. Create roles (system roles with null account_id)
            account_owner_role = Role(
                id=uuid4(),
                name="Account Owner",
                description="Full control over an account",
                account_id=None  # System role
            )
            
            admin_role = Role(
                id=uuid4(),
                name="Admin",
                description="Administrator with full access",
                account_id=None  # System role
            )
            
            manager_role = Role(
                id=uuid4(),
                name="Manager",
                description="Manager with limited admin access",
                account_id=None  # System role
            )
            
            user_role = Role(
                id=uuid4(),
                name="User",
                description="Regular user with basic access",
                account_id=None  # System role
            )
            
            session.add_all([account_owner_role, admin_role, manager_role, user_role])
            print("✓ Created system roles")
            
            # 3. Create demo users
            # Test user for Example Corp - main testing account
            test_user = User(
                id=uuid4(),
                email="test@example.com",
                username="testuser",
                first_name="Test",
                last_name="User",
                display_name="Test User",
                password_hash=hash_password("Test@123"),
                status=UserStatus.ACTIVE,
                email_verified=True
            )
            
            admin_user = User(
                id=uuid4(),
                email="admin@demo.com",
                username="admin",
                first_name="Admin",
                last_name="User",
                password_hash=hash_password("Admin@123"),
                status=UserStatus.ACTIVE,
                email_verified=True
            )
            
            manager_user = User(
                id=uuid4(),
                email="manager@demo.com",
                username="manager",
                first_name="Manager",
                last_name="User",
                password_hash=hash_password("Manager@123"),
                status=UserStatus.ACTIVE,
                email_verified=True
            )
            
            regular_user = User(
                id=uuid4(),
                email="user@demo.com",
                username="regularuser",
                first_name="Regular",
                last_name="User",
                password_hash=hash_password("User@123"),
                status=UserStatus.ACTIVE,
                email_verified=True
            )
            
            session.add_all([test_user, admin_user, manager_user, regular_user])
            print("✓ Created demo users including test@example.com")
            
            # 4. Create workspaces
            # Workspaces for Demo Company
            hq_workspace = Workspace(
                id=uuid4(),
                account_id=demo_account.id,
                name="Headquarters",
                slug="hq",
                type=WorkspaceType.ORGANIZATION,
                description="Main headquarters workspace"
            )
            
            engineering_workspace = Workspace(
                id=uuid4(),
                account_id=demo_account.id,
                name="Engineering",
                slug="engineering",
                type=WorkspaceType.DEPARTMENT,
                description="Engineering department",
                parent_id=hq_workspace.id
            )
            
            sales_workspace = Workspace(
                id=uuid4(),
                account_id=demo_account.id,
                name="Sales",
                slug="sales",
                type=WorkspaceType.DEPARTMENT,
                description="Sales department",
                parent_id=hq_workspace.id
            )
            
            # Workspaces for Example Corp
            example_hq = Workspace(
                id=uuid4(),
                account_id=example_account.id,
                name="Corporate HQ",
                slug="corporate-hq",
                type=WorkspaceType.ORGANIZATION,
                description="Example Corp headquarters"
            )
            
            example_finance = Workspace(
                id=uuid4(),
                account_id=example_account.id,
                name="Finance",
                slug="finance",
                type=WorkspaceType.DEPARTMENT,
                description="Finance department for AOP projects",
                parent_id=example_hq.id
            )
            
            example_it = Workspace(
                id=uuid4(),
                account_id=example_account.id,
                name="IT Department",
                slug="it-dept",
                type=WorkspaceType.DEPARTMENT,
                description="Information Technology department",
                parent_id=example_hq.id
            )
            
            session.add_all([
                hq_workspace, engineering_workspace, sales_workspace,
                example_hq, example_finance, example_it
            ])
            print("✓ Created workspaces for both accounts")
            
            # 5. Assign roles to users
            # Test user as Account Owner for Example Corp
            test_user_assignment = UserRole(
                id=uuid4(),
                user_id=test_user.id,
                role_id=account_owner_role.id,
                scope=RoleScope.ACCOUNT,
                account_id=example_account.id
            )
            
            admin_assignment = UserRole(
                id=uuid4(),
                user_id=admin_user.id,
                role_id=admin_role.id,
                scope=RoleScope.ACCOUNT,
                account_id=demo_account.id
            )
            
            manager_assignment = UserRole(
                id=uuid4(),
                user_id=manager_user.id,
                role_id=manager_role.id,
                scope=RoleScope.WORKSPACE,
                account_id=demo_account.id,
                workspace_id=engineering_workspace.id
            )
            
            user_assignment = UserRole(
                id=uuid4(),
                user_id=regular_user.id,
                role_id=user_role.id,
                scope=RoleScope.WORKSPACE,
                account_id=demo_account.id,
                workspace_id=sales_workspace.id
            )
            
            session.add_all([test_user_assignment, admin_assignment, manager_assignment, user_assignment])
            print("✓ Assigned roles to users")
            
            # Commit all changes
            await session.commit()
            
            print("\n" + "=" * 60)
            print("Database initialized successfully!")
            print("=" * 60)
            print("\nDemo Users Created:")
            print("-" * 40)
            print("1. Test User (Primary Testing Account):")
            print(f"   Email: test@example.com")
            print(f"   Password: Test@123")
            print(f"   Role: Account Owner (Example Corp)")
            print(f"   Account: Example Corporation")
            print()
            print("2. Admin User:")
            print(f"   Email: admin@demo.com")
            print(f"   Password: Admin@123")
            print(f"   Role: Admin (Demo Company)")
            print()
            print("3. Manager User:")
            print(f"   Email: manager@demo.com")
            print(f"   Password: Manager@123")
            print(f"   Role: Manager (Engineering workspace)")
            print()
            print("4. Regular User:")
            print(f"   Email: user@demo.com")
            print(f"   Password: User@123")
            print(f"   Role: User (Sales workspace)")
            print()
            print("Accounts:")
            print("  - Example Corporation (example-corp) - For test@example.com")
            print("  - Demo Company (demo-account) - For other demo users")
            print()
            print("Workspaces:")
            print("  Example Corp: Corporate HQ, Finance, IT Department")
            print("  Demo Company: Headquarters, Engineering, Sales")
            print("=" * 60)
            
        except Exception as e:
            print(f"Error creating demo data: {e}")
            await session.rollback()
            raise
        finally:
            await session.close()
    
    await engine.dispose()


async def main():
    """Main entry point."""
    try:
        await init_database()
    except Exception as e:
        print(f"Failed to initialize database: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())