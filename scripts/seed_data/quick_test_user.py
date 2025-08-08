#!/usr/bin/env python3
"""
Quick test user creation script.

Creates a minimal test user for rapid testing without full seed data.

Usage:
    python scripts/seed_data/quick_test_user.py
"""

import asyncio
import logging
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy import select
from core_platform.db.async_session import AsyncSessionLocal
from core_platform.entities.core import (
    Account, AccountType, AccountStatus,
    User, UserStatus,
    Role, UserRole, RoleScope
)
from core_platform.auth.password import hash_password

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def create_quick_test_user():
    """Create a quick test user with basic account access."""
    
    async with AsyncSessionLocal() as session:
        try:
            # Check if test user already exists
            stmt = select(User).where(User.email == "test@example.com")
            result = await session.execute(stmt)
            existing_user = result.scalar_one_or_none()
            
            if existing_user:
                logger.info("Test user already exists: test@example.com")
                return existing_user
            
            # Create test user
            logger.info("Creating test user...")
            test_user = User(
                email="test@example.com",
                username="testuser",
                first_name="Test",
                last_name="User",
                display_name="Test User",
                password_hash=hash_password("Test@123"),
                status=UserStatus.ACTIVE,
                email_verified=True,
                metadata={"purpose": "quick_testing"}
            )
            session.add(test_user)
            await session.flush()
            
            # Check if a test account exists or create one
            stmt = select(Account).where(Account.slug == "test-account")
            result = await session.execute(stmt)
            test_account = result.scalar_one_or_none()
            
            if not test_account:
                logger.info("Creating test account...")
                test_account = Account(
                    name="Test Account",
                    slug="test-account",
                    display_name="Test Account",
                    type=AccountType.BUSINESS,
                    status=AccountStatus.ACTIVE,
                    country="USA",
                    currency="USD",
                    timezone="America/New_York",
                    subscription_tier="professional",
                    primary_email="test@example.com",
                    settings={"features": {"ai_enabled": True}}
                )
                session.add(test_account)
                await session.flush()
            
            # Find or create account owner role
            stmt = select(Role).where(Role.name == "Account Owner")
            result = await session.execute(stmt)
            owner_role = result.scalar_one_or_none()
            
            if not owner_role:
                logger.info("Creating account owner role...")
                owner_role = Role(
                    name="Account Owner",
                    description="Full control over an account",
                    account_id=None  # System role
                )
                session.add(owner_role)
                await session.flush()
            
            # Assign role to user
            stmt = select(UserRole).where(
                UserRole.user_id == test_user.id,
                UserRole.role_id == owner_role.id,
                UserRole.account_id == test_account.id
            )
            result = await session.execute(stmt)
            existing_assignment = result.scalar_one_or_none()
            
            if not existing_assignment:
                logger.info("Assigning account owner role to test user...")
                user_role = UserRole(
                    user_id=test_user.id,
                    role_id=owner_role.id,
                    scope=RoleScope.ACCOUNT,
                    account_id=test_account.id,
                    assigned_by=test_user.id
                )
                session.add(user_role)
            
            await session.commit()
            
            logger.info("✅ Quick test user created successfully!")
            logger.info("📧 Email: test@example.com")
            logger.info("🔑 Password: Test@123")
            logger.info("🏢 Account: Test Account (test-account)")
            logger.info("👤 Role: Account Owner")
            
            return test_user
            
        except Exception as e:
            logger.error(f"Error creating test user: {e}")
            await session.rollback()
            raise


async def main():
    """Main entry point."""
    try:
        await create_quick_test_user()
    except Exception as e:
        logger.error(f"Failed to create test user: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())