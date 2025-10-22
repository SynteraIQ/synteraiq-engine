#!/usr/bin/env python3
"""
Setup Test Data for RBAC Manual Testing

This script creates test users, workspaces, and proposals for manual RBAC testing.
Run this before executing the manual test cases.
"""

import asyncio
import sys
import os
from uuid import uuid4
from decimal import Decimal
import bcrypt

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from core_platform.entities.core.account import Account
from core_platform.entities.core.user import User
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.rbac import Role, Permission, RolePermission, UserRole
from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.entities.finance.capex.proposal import CapExProposal


# Database URL - update as needed
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_test")


async def setup_test_data():
    """Create all test data for RBAC testing"""

    print("🚀 Setting up RBAC test data...")

    # Create engine and session
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session_factory() as session:
        async with session.begin():
            # Step 1: Create Test Account
            print("\n📦 Creating test account...")
            account = Account(
                id=uuid4(),
                name="RBAC Test Corp",
                slug="rbac-test",
                display_name="RBAC Test Corp",
                type="business",
                status="active",
                country="USA",
                currency="USD",
                timezone="America/New_York",
                language="en",
                primary_email="test@rbac-test.com"
            )
            session.add(account)
            await session.flush()
            print(f"✅ Account created: {account.id}")

            # Step 2: Create Permissions
            print("\n🔑 Creating permissions...")
            admin_permission = Permission(
                id=uuid4(),
                account_id=account.id,
                key="system.admin",
                description="System administrator - full access"
            )
            proposal_read_permission = Permission(
                id=uuid4(),
                account_id=account.id,
                key="capex.proposal.read",
                description="Read CapEx proposals"
            )
            session.add_all([admin_permission, proposal_read_permission])
            await session.flush()
            print("✅ Permissions created")

            # Step 3: Create Roles
            print("\n👥 Creating roles...")
            admin_role = Role(
                id=uuid4(),
                account_id=account.id,
                name="System Administrator",
                key="system.admin",
                description="Full system access"
            )
            user_role = Role(
                id=uuid4(),
                account_id=account.id,
                name="CapEx User",
                key="capex.user",
                description="Regular CapEx user"
            )
            session.add_all([admin_role, user_role])
            await session.flush()

            # Link permissions to roles
            admin_role_perm = RolePermission(
                id=uuid4(),
                account_id=account.id,
                role_id=admin_role.id,
                permission_id=admin_permission.id
            )
            user_role_perm = RolePermission(
                id=uuid4(),
                account_id=account.id,
                role_id=user_role.id,
                permission_id=proposal_read_permission.id
            )
            session.add_all([admin_role_perm, user_role_perm])
            await session.flush()
            print("✅ Roles created and linked to permissions")

            # Step 4: Create Workspaces
            print("\n🏢 Creating workspaces...")
            workspace_a = Workspace(
                id=uuid4(),
                account_id=account.id,
                name="Workspace A - Delhi Airport",
                slug="workspace-a",
                description="Delhi Airport workspace for testing",
                type="business_unit",
                is_active=True
            )
            workspace_b = Workspace(
                id=uuid4(),
                account_id=account.id,
                name="Workspace B - Mumbai Airport",
                slug="workspace-b",
                description="Mumbai Airport workspace for testing",
                type="business_unit",
                is_active=True
            )
            session.add_all([workspace_a, workspace_b])
            await session.flush()
            print(f"✅ Workspace A: {workspace_a.id}")
            print(f"✅ Workspace B: {workspace_b.id}")

            # Step 5: Create Test Users
            print("\n👤 Creating test users...")

            # Admin user
            admin_user = User(
                id=uuid4(),
                account_id=account.id,
                email="admin@rbac-test.com",
                username="admin",
                first_name="Admin",
                last_name="User",
                password_hash=bcrypt.hashpw("Admin@123".encode(), bcrypt.gensalt()).decode(),
                status="active",
                email_verified=True
            )

            # User with Workspace A only
            user_workspace1 = User(
                id=uuid4(),
                account_id=account.id,
                email="user.workspace1@rbac-test.com",
                username="user_workspace1",
                first_name="User",
                last_name="Workspace1",
                password_hash=bcrypt.hashpw("User@123".encode(), bcrypt.gensalt()).decode(),
                status="active",
                email_verified=True
            )

            # User with both workspaces
            user_multi = User(
                id=uuid4(),
                account_id=account.id,
                email="user.multi@rbac-test.com",
                username="user_multi",
                first_name="User",
                last_name="Multi",
                password_hash=bcrypt.hashpw("User@123".encode(), bcrypt.gensalt()).decode(),
                status="active",
                email_verified=True
            )

            # User with no workspaces
            user_none = User(
                id=uuid4(),
                account_id=account.id,
                email="user.none@rbac-test.com",
                username="user_none",
                first_name="User",
                last_name="None",
                password_hash=bcrypt.hashpw("User@123".encode(), bcrypt.gensalt()).decode(),
                status="active",
                email_verified=True
            )

            session.add_all([admin_user, user_workspace1, user_multi, user_none])
            await session.flush()
            print(f"✅ Admin user: {admin_user.email}")
            print(f"✅ Workspace1 user: {user_workspace1.email}")
            print(f"✅ Multi-workspace user: {user_multi.email}")
            print(f"✅ No-workspace user: {user_none.email}")

            # Step 6: Assign Roles to Users
            print("\n🎭 Assigning roles...")
            admin_user_role = UserRole(
                id=uuid4(),
                account_id=account.id,
                user_id=admin_user.id,
                role_id=admin_role.id
            )
            user1_role = UserRole(
                id=uuid4(),
                account_id=account.id,
                user_id=user_workspace1.id,
                role_id=user_role.id
            )
            user_multi_role = UserRole(
                id=uuid4(),
                account_id=account.id,
                user_id=user_multi.id,
                role_id=user_role.id
            )
            user_none_role = UserRole(
                id=uuid4(),
                account_id=account.id,
                user_id=user_none.id,
                role_id=user_role.id
            )
            session.add_all([admin_user_role, user1_role, user_multi_role, user_none_role])
            await session.flush()
            print("✅ Roles assigned to users")

            # Step 7: Create Workspace Memberships
            print("\n🔗 Creating workspace memberships...")

            # User1 → Workspace A only
            membership1 = WorkspaceMembership(
                workspace_id=workspace_a.id,
                user_id=user_workspace1.id,
                account_id=account.id,
                status="active",
                attributes={}
            )

            # User Multi → Workspace A and B
            membership2a = WorkspaceMembership(
                workspace_id=workspace_a.id,
                user_id=user_multi.id,
                account_id=account.id,
                status="active",
                attributes={}
            )
            membership2b = WorkspaceMembership(
                workspace_id=workspace_b.id,
                user_id=user_multi.id,
                account_id=account.id,
                status="active",
                attributes={}
            )

            # User None → No memberships

            session.add_all([membership1, membership2a, membership2b])
            await session.flush()
            print(f"✅ User1 → Workspace A")
            print(f"✅ User Multi → Workspace A, B")
            print(f"✅ User None → No workspaces")

            # Step 8: Create Test Proposals
            print("\n📝 Creating test proposals...")

            # Proposal 1 - Account level (no workspace)
            proposal1 = CapExProposal(
                id=uuid4(),
                account_id=account.id,
                workspace_id=None,  # Account-level
                proposal_no="ACCT-001",
                title="Account-Level Proposal",
                description="Test proposal at account level",
                category="strategic",
                amount=Decimal("100000.00"),
                status="draft",
                created_by=admin_user.id
            )

            # Proposal 2 - Workspace A
            proposal2 = CapExProposal(
                id=uuid4(),
                account_id=account.id,
                workspace_id=workspace_a.id,
                proposal_no="WS-A-001",
                title="Workspace A Proposal 1",
                description="Test proposal in Workspace A",
                category="operational",
                amount=Decimal("50000.00"),
                status="draft",
                created_by=user_workspace1.id
            )

            # Proposal 3 - Workspace A
            proposal3 = CapExProposal(
                id=uuid4(),
                account_id=account.id,
                workspace_id=workspace_a.id,
                proposal_no="WS-A-002",
                title="Workspace A Proposal 2",
                description="Another test proposal in Workspace A",
                category="operational",
                amount=Decimal("75000.00"),
                status="approved",
                created_by=user_multi.id
            )

            # Proposal 4 - Workspace B
            proposal4 = CapExProposal(
                id=uuid4(),
                account_id=account.id,
                workspace_id=workspace_b.id,
                proposal_no="WS-B-001",
                title="Workspace B Proposal 1",
                description="Test proposal in Workspace B",
                category="maintenance",
                amount=Decimal("25000.00"),
                status="pending_approval",
                created_by=user_multi.id
            )

            session.add_all([proposal1, proposal2, proposal3, proposal4])
            await session.flush()
            print(f"✅ Proposal 1 (Account): {proposal1.id}")
            print(f"✅ Proposal 2 (WS-A): {proposal2.id}")
            print(f"✅ Proposal 3 (WS-A): {proposal3.id}")
            print(f"✅ Proposal 4 (WS-B): {proposal4.id}")

        # Commit transaction
        await session.commit()

        print("\n" + "="*60)
        print("✅ Test data setup complete!")
        print("="*60)
        print("\n📋 Test Configuration:")
        print(f"Account ID: {account.id}")
        print(f"Workspace A ID: {workspace_a.id}")
        print(f"Workspace B ID: {workspace_b.id}")
        print(f"\nAdmin User: admin@rbac-test.com (Password: Admin@123)")
        print(f"User1: user.workspace1@rbac-test.com (Password: User@123)")
        print(f"User Multi: user.multi@rbac-test.com (Password: User@123)")
        print(f"User None: user.none@rbac-test.com (Password: User@123)")
        print("\n💡 Next Steps:")
        print("1. Login as each user to get JWT tokens")
        print("2. Update RBAC_MANUAL_TEST_CASES.md with UUIDs")
        print("3. Run manual tests")

    await engine.dispose()


if __name__ == "__main__":
    print("Setting up RBAC test data...")
    print(f"Database: {DATABASE_URL}")
    print()

    try:
        asyncio.run(setup_test_data())
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

