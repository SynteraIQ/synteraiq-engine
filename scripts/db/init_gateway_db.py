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
from core_platform.auth import hash_password

# Database URL
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_engine"
)


async def init_database():
    """Initialize database with tables and demo data."""
    
    # Create async engine
    engine = create_async_engine(DATABASE_URL, echo=True)
    
    # Create all tables
    async with engine.begin() as conn:
        print("Creating database tables...")
        await conn.run_sync(Base.metadata.create_all)
    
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
            
            # 1. Create demo account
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
            
            # 2. Create roles (system roles with null account_id)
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
            
            session.add_all([admin_role, manager_role, user_role])
            print("✓ Created system roles")
            
            # 3. Create demo users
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
            
            session.add_all([admin_user, manager_user, regular_user])
            print("✓ Created demo users")
            
            # 4. Create workspaces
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
            
            session.add_all([hq_workspace, engineering_workspace, sales_workspace])
            print("✓ Created workspaces")
            
            # 5. Assign roles to users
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
            
            session.add_all([admin_assignment, manager_assignment, user_assignment])
            print("✓ Assigned roles to users")
            
            # Commit all changes
            await session.commit()
            
            print("\n" + "=" * 60)
            print("Database initialized successfully!")
            print("=" * 60)
            print("\nDemo Users Created:")
            print("-" * 40)
            print("1. Admin User:")
            print(f"   Email: admin@demo.com")
            print(f"   Password: Admin@123")
            print(f"   Role: Admin (Account-wide)")
            print()
            print("2. Manager User:")
            print(f"   Email: manager@demo.com")
            print(f"   Password: Manager@123")
            print(f"   Role: Manager (Engineering workspace)")
            print()
            print("3. Regular User:")
            print(f"   Email: user@demo.com")
            print(f"   Password: User@123")
            print(f"   Role: User (Sales workspace)")
            print()
            print("Account: Demo Company (demo-account)")
            print("Workspaces: Headquarters, Engineering, Sales")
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