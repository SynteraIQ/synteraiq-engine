#!/usr/bin/env python3
"""
Reset database using Alembic with proper entity definitions.

This script:
1. Drops all existing tables
2. Clears alembic version history
3. Recreates all tables using entity definitions
4. Creates test user
"""

import asyncio
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy import text, create_engine
from sqlalchemy.ext.asyncio import create_async_engine
from alembic.config import Config
from alembic import command

# Import Base and all entities to register them
from core_platform.entities.core.base import Base
from core_platform.entities.core import (
    Account, User, Role, Permission, UserRole, Workspace
)
from core_platform.entities.core.account_ai_config import AccountAIConfig
from core_platform.entities.core.account_compliance_config import AccountComplianceConfig
from core_platform.entities.core.account_integration_config import AccountIntegrationConfig
from core_platform.entities.core.account_security_config import AccountSecurityConfig
from core_platform.entities.core.account_workflow_config import AccountWorkflowConfig
from core_platform.entities.core.workspace_config import WorkspaceConfig
from core_platform.entities.finance import (
    AOPProject, AOPProjectYear, 
    CapExProposal, CapExProposalAttachment
)
from flow.core.entities.approval import ApprovalRequest, WorkflowExecution

# Database URL
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/synteraiq_engine"
)

# Sync URL for Alembic
SYNC_DATABASE_URL = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


def drop_all_tables():
    """Drop all tables in the database."""
    print("🗑️  Dropping all existing tables...")
    
    engine = create_engine(SYNC_DATABASE_URL)
    
    with engine.connect() as conn:
        # Get all table names
        result = conn.execute(text("""
            SELECT tablename FROM pg_tables 
            WHERE schemaname = 'public'
        """))
        tables = [row[0] for row in result]
        
        if tables:
            # Drop all tables
            conn.execute(text("SET CONSTRAINTS ALL DEFERRED"))
            for table in tables:
                try:
                    conn.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))
                    print(f"   Dropped table: {table}")
                except Exception as e:
                    print(f"   Warning: Could not drop {table}: {e}")
            conn.commit()
        
        # Drop custom types
        custom_types = [
            'approvalstatus', 'proposalstatus', 'proposalpriority',
            'attachmenttype', 'accounttype', 'accountstatus',
            'userstatus', 'workspacetype', 'rolescope'
        ]
        for type_name in custom_types:
            try:
                conn.execute(text(f"DROP TYPE IF EXISTS {type_name} CASCADE"))
            except Exception:
                pass
        conn.commit()
    
    engine.dispose()
    print("✅ All tables dropped")


def create_tables_with_alembic():
    """Create all tables using SQLAlchemy metadata."""
    print("📦 Creating tables from entity definitions...")
    
    engine = create_engine(SYNC_DATABASE_URL)
    
    # Create all tables from metadata
    Base.metadata.create_all(bind=engine)
    
    # Create alembic version table and stamp it
    with engine.connect() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS alembic_version (
                version_num VARCHAR(32) NOT NULL,
                CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
            )
        """))
        conn.execute(text("""
            INSERT INTO alembic_version (version_num) 
            VALUES ('head')
            ON CONFLICT (version_num) DO UPDATE SET version_num = 'head'
        """))
        conn.commit()
    
    engine.dispose()
    print("✅ All tables created from entity definitions")


async def create_test_user():
    """Create test user with account."""
    print("👤 Creating test user...")
    
    from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy import select
    from core_platform.auth.password import hash_password
    
    engine = create_async_engine(
        DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://"),
        echo=False
    )
    
    async_session = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        try:
            # Check if test user exists
            stmt = select(User).where(User.email == "test@example.com")
            result = await session.execute(stmt)
            if result.scalar_one_or_none():
                print("   Test user already exists")
                return
            
            # Create test account
            test_account = Account(
                name="Example Corporation",
                slug="example-corp",
                display_name="Example Corp",
                type="business",
                status="active",
                country="USA",
                currency="USD",
                timezone="America/New_York",
                language="en-US",
                subscription_tier="professional",
                primary_email="test@example.com",
                settings={"features": {"ai_enabled": True}}
            )
            session.add(test_account)
            await session.flush()
            
            # Create test user
            test_user = User(
                email="test@example.com",
                username="testuser",
                first_name="Test",
                last_name="User",
                display_name="Test User",
                password_hash=hash_password("Test@123"),
                status="active",
                email_verified=True,
                preferences={},
                notification_settings={},
                metadata={"purpose": "testing"}
            )
            session.add(test_user)
            await session.flush()
            
            # Create system role
            owner_role = Role(
                name="Account Owner",
                description="Full control over an account",
                account_id=None  # System role
            )
            session.add(owner_role)
            await session.flush()
            
            # Assign role
            user_role = UserRole(
                user_id=test_user.id,
                role_id=owner_role.id,
                scope="account",
                account_id=test_account.id,
                assigned_by=test_user.id
            )
            session.add(user_role)
            
            await session.commit()
            print("✅ Test user created:")
            print("   📧 Email: test@example.com")
            print("   🔑 Password: Test@123")
            print("   🏢 Account: Example Corporation (example-corp)")
            
        except Exception as e:
            print(f"❌ Error creating test user: {e}")
            await session.rollback()
            raise
        finally:
            await engine.dispose()


def main():
    """Main execution."""
    print("\n" + "="*50)
    print("🔄 Database Reset with Alembic")
    print("="*50 + "\n")
    
    try:
        # Step 1: Drop all tables
        drop_all_tables()
        
        # Step 2: Create tables from entities
        create_tables_with_alembic()
        
        # Step 3: Create test user
        asyncio.run(create_test_user())
        
        print("\n" + "="*50)
        print("✅ Database reset complete!")
        print("="*50 + "\n")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()