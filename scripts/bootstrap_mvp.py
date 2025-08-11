#!/usr/bin/env python3
"""
Bootstrap script for MVP - Creates initial test data

This script creates:
1. Example Corporation account
2. Test user (test@example.com) 
3. Admin user (admin@example.com)
4. Necessary roles and permissions

Run this once after database setup to enable API testing.
"""

import asyncio
import sys
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

from core_platform.entities.core import (
    Account, AccountType, AccountStatus,
    User, UserStatus,
    Role, UserRole,
    Workspace, WorkspaceType
)
from passlib.context import CryptContext

# Create password context for hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return pwd_context.hash(password)


async def bootstrap_mvp():
    """Create initial MVP test data."""
    
    # Create async engine
    DATABASE_URL = "postgresql+asyncpg://postgres@localhost:5432/synteraiq_engine"
    engine = create_async_engine(DATABASE_URL, echo=True)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        print("\n" + "="*60)
        print("🚀 Starting MVP Bootstrap")
        print("="*60)
        
        # Check if already bootstrapped
        stmt = select(Account).where(Account.slug == "example-corp")
        result = await session.execute(stmt)
        existing_account = result.scalar_one_or_none()
        
        if existing_account:
            print("\n⚠️  Example Corporation already exists. Checking users...")
            account_id = existing_account.id
        else:
            # Create Example Corporation account
            print("\n📦 Creating Example Corporation account...")
            account = Account(
                id=uuid4(),
                name="Example Corporation",
                slug="example-corp",
                display_name="Example Corp",
                type=AccountType.BUSINESS,
                status=AccountStatus.ACTIVE,
                country="USA",  # Use 3-letter ISO code
                timezone="America/New_York",
                currency="USD",
                primary_email="contact@example.com",
                settings={
                    "timezone": "America/New_York",
                    "language": "en",
                    "currency": "USD",
                    "date_format": "MM/DD/YYYY"
                },
                metadata={
                    "description": "Test account for MVP development"
                },
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
            session.add(account)
            await session.flush()
            account_id = account.id
            print(f"✅ Created account: {account.name} (ID: {account_id})")
        
        # Check/Create test user
        stmt = select(User).where(User.email == "test@example.com")
        result = await session.execute(stmt)
        test_user = result.scalar_one_or_none()
        
        if test_user:
            print("✅ Test user already exists")
        else:
            print("\n👤 Creating test user...")
            test_user = User(
                id=uuid4(),
                email="test@example.com",
                username="testuser",
                first_name="Test",
                last_name="User",
                display_name="Test User",
                password_hash=hash_password("Test@123"),
                status=UserStatus.ACTIVE,
                email_verified=True,
                account_id=account_id,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
            session.add(test_user)
            await session.flush()
            print(f"✅ Created user: {test_user.email}")
            
            # Create or find Account Owner role
            stmt = select(Role).where(
                Role.name == "Account Owner",
                Role.account_id == account_id
            )
            result = await session.execute(stmt)
            owner_role = result.scalar_one_or_none()
            
            if not owner_role:
                owner_role = Role(
                    id=uuid4(),
                    name="Account Owner",
                    display_name="Account Owner",
                    description="Full access to all account resources",
                    account_id=account_id,
                    permissions=["*"],
                    is_system=False,
                    is_active=True,
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc)
                )
                session.add(owner_role)
                await session.flush()
                print("✅ Created Account Owner role")
            
            # Link test user to role via UserRole
            user_role = UserRole(
                id=uuid4(),
                user_id=test_user.id,
                role_id=owner_role.id,
                account_id=account_id,
                scope="account",
                is_active=True,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
            session.add(user_role)
            print("✅ Assigned Account Owner role to test user")
        
        # Check/Create admin user
        stmt = select(User).where(User.email == "admin@example.com")
        result = await session.execute(stmt)
        admin_user = result.scalar_one_or_none()
        
        if admin_user:
            print("✅ Admin user already exists")
        else:
            print("\n👤 Creating admin user...")
            admin_user = User(
                id=uuid4(),
                email="admin@example.com",
                username="admin",
                first_name="Admin",
                last_name="User",
                display_name="Administrator",
                password_hash=hash_password("Admin@123"),
                status=UserStatus.ACTIVE,
                email_verified=True,
                account_id=account_id,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
            session.add(admin_user)
            await session.flush()
            print(f"✅ Created user: {admin_user.email}")
            
            # Create or find System Admin role
            stmt = select(Role).where(
                Role.name == "System Admin",
                Role.account_id == account_id
            )
            result = await session.execute(stmt)
            admin_role = result.scalar_one_or_none()
            
            if not admin_role:
                admin_role = Role(
                    id=uuid4(),
                    name="System Admin",
                    display_name="System Administrator",
                    description="System-level administrative access",
                    account_id=account_id,
                    permissions=["*"],
                    is_system=True,
                    is_active=True,
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc)
                )
                session.add(admin_role)
                await session.flush()
                print("✅ Created System Admin role")
            
            # Link admin user to role via UserRole
            admin_user_role = UserRole(
                id=uuid4(),
                user_id=admin_user.id,
                role_id=admin_role.id,
                account_id=account_id,
                scope="account",
                is_active=True,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
            session.add(admin_user_role)
            print("✅ Assigned System Admin role to admin user")
        
        # Check/Create default workspace
        stmt = select(Workspace).where(
            Workspace.account_id == account_id,
            Workspace.slug == "default"
        )
        result = await session.execute(stmt)
        workspace = result.scalar_one_or_none()
        
        if workspace:
            print("✅ Default workspace already exists")
        else:
            print("\n🏢 Creating default workspace...")
            workspace = Workspace(
                id=uuid4(),
                account_id=account_id,
                name="Default Workspace",
                slug="default",
                type=WorkspaceType.DEPARTMENT,
                description="Default workspace for Example Corporation",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
            session.add(workspace)
            print(f"✅ Created workspace: {workspace.name}")
        
        # Commit all changes
        await session.commit()
        
        print("\n" + "="*60)
        print("✅ MVP Bootstrap Complete!")
        print("="*60)
        print("\n📝 Test Credentials:")
        print("  - Test User: test@example.com / Test@123")
        print("  - Admin User: admin@example.com / Admin@123")
        print("\n🔑 Next Steps:")
        print("  1. Start the server: task dev")
        print("  2. Get token: POST /api/v1/auth/test-token")
        print("  3. Use token for authenticated API calls")
        print("\n💡 Tip: Import the Postman collection for easy testing")
        print("  Location: postman_collections/SynteraIQ_MVP.postman_collection.json")
        print("="*60 + "\n")
    
    await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(bootstrap_mvp())
    except KeyboardInterrupt:
        print("\n\n⚠️  Bootstrap interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Bootstrap failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)