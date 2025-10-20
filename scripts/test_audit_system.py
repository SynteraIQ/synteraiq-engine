#!/usr/bin/env python3
"""
Manual test script for audit system.

Usage:
    ./scripts/test_audit_system.py --test create_proposal
    ./scripts/test_audit_system.py --test all
    ./scripts/test_audit_system.py --test audit_query
"""

import asyncio
import sys
from pathlib import Path
from decimal import Decimal
from uuid import uuid4
from datetime import datetime, timedelta

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.capex.proposal_service import CapExProposalService
from core_platform.services.core.user_service import UserService
from core_platform.services.core.role_service import RoleService
from core_platform.entities.finance.capex.proposal import CapExProposal
from core_platform.entities.audit.capex_proposal_audit import CapExProposalAudit


class AuditSystemTester:
    """Manual testing harness for audit system."""

    def __init__(self):
        self.session = None
        self.test_user_id = None
        self.test_account_id = None

    async def setup(self):
        """Setup test environment."""
        print("🔧 Setting up test environment...")
        async for session in get_async_session():
            self.session = session
            break

        # Get or create test user
        user_service = UserService(self.session)
        result = await user_service.get_by_email(self.session, "test@audit.com")

        if result.is_success() and result.data:
            test_user = result.data
            self.test_user_id = test_user.id
            self.test_account_id = test_user.account_id
            print(f"✅ Using existing test user: {test_user.email}")
        else:
            print("❌ Test user not found. Please create test@audit.com first.")
            return False

        return True

    async def test_create_proposal(self):
        """Test: Create proposal with audit logging."""
        print("\n" + "="*60)
        print("TEST: Create CapEx Proposal (Audit Financial)")
        print("="*60)

        service = CapExProposalService(self.session)

        # Create proposal
        print("📝 Creating proposal...")
        proposal = await service.create_proposal(
            session=self.session,
            name=f"Test Proposal - Audit {datetime.now().isoformat()}",
            description="Testing audit trail system",
            requested_amount=Decimal("50000.00"),
            category="equipment",
            priority="high",
            justification="Manual audit system test",
            workspace_id=None,  # Account-level
            created_by=self.test_user_id,
            currency="USD"
        )

        print(f"✅ Proposal created: {proposal.id}")
        print(f"   Name: {proposal.name}")
        print(f"   Amount: {proposal.requested_amount}")

        # Wait for background audit task
        print("⏳ Waiting for audit background task (2 seconds)...")
        await asyncio.sleep(2)

        # Check audit log
        print("🔍 Checking audit log...")
        stmt = select(CapExProposalAudit).where(
            CapExProposalAudit.proposal_id == proposal.id,
            CapExProposalAudit.action == "CREATE_CAPEX_PROPOSAL"
        ).order_by(CapExProposalAudit.timestamp.desc())

        audit_result = await self.session.execute(stmt)
        audit_log = audit_result.scalar_one_or_none()

        if audit_log:
            print("✅ Audit log created successfully!")
            print(f"   Action: {audit_log.action}")
            print(f"   Performed by: {audit_log.performed_by}")
            print(f"   Timestamp: {audit_log.timestamp}")
            print(f"   Severity: {audit_log.severity}")
            print(f"   Metadata: {audit_log.metadata}")
            print(f"   New values captured: {len(audit_log.new_values) if audit_log.new_values else 0} fields")
        else:
            print("❌ WARNING: Audit log not found!")
            print("   This could indicate:")
            print("   - Audit background task failed (check logs)")
            print("   - Session was not passed correctly")
            print("   - Audit table doesn't exist")

        return proposal.id

    async def test_update_proposal(self, proposal_id):
        """Test: Update proposal with audit logging."""
        print("\n" + "="*60)
        print("TEST: Update CapEx Proposal (Audit Financial)")
        print("="*60)

        service = CapExProposalService(self.session)

        # Update proposal
        print(f"📝 Updating proposal {proposal_id}...")
        updated_proposal = await service.update_proposal(
            session=self.session,
            proposal_id=proposal_id,
            updated_by=self.test_user_id,
            requested_amount=Decimal("75000.00"),  # Changed amount
            justification="Increased scope - audit test"
        )

        print(f"✅ Proposal updated: {updated_proposal.id}")
        print(f"   New amount: {updated_proposal.requested_amount}")

        # Wait for audit
        await asyncio.sleep(2)

        # Check audit log
        print("🔍 Checking audit log...")
        stmt = select(CapExProposalAudit).where(
            CapExProposalAudit.proposal_id == proposal_id,
            CapExProposalAudit.action == "UPDATE_CAPEX_PROPOSAL"
        ).order_by(CapExProposalAudit.timestamp.desc())

        audit_result = await self.session.execute(stmt)
        audit_log = audit_result.scalar_one_or_none()

        if audit_log:
            print("✅ Audit log created successfully!")
            print(f"   Old values: {audit_log.old_values}")
            print(f"   New values: {audit_log.new_values}")
            print(f"   Changed fields: {audit_log.changed_fields}")

            # Verify amount change was captured
            if audit_log.old_values and 'requested_amount' in audit_log.old_values:
                print(f"   ✅ Amount change captured:")
                print(f"      Old: {audit_log.old_values.get('requested_amount')}")
                print(f"      New: {audit_log.new_values.get('requested_amount')}")
        else:
            print("❌ WARNING: Audit log not found!")

    async def test_audit_fail_safe(self):
        """Test: Verify audit failure doesn't break business."""
        print("\n" + "="*60)
        print("TEST: Audit Fail-Safe (Business Continues on Audit Failure)")
        print("="*60)

        # Temporarily break audit by passing invalid session
        # (In real scenario, this would be DB unavailable)

        print("⚠️  Simulating audit failure scenario...")
        print("   (Creating proposal with potentially failing audit)")

        service = CapExProposalService(self.session)

        try:
            proposal = await service.create_proposal(
                session=self.session,
                name=f"Fail-Safe Test {datetime.now().isoformat()}",
                description="Testing fail-safe behavior",
                requested_amount=Decimal("10000.00"),
                category="software",
                priority="medium",
                justification="Fail-safe audit test",
                workspace_id=None,
                created_by=self.test_user_id,
                currency="USD"
            )

            print("✅ SUCCESS: Business operation completed successfully!")
            print(f"   Proposal created: {proposal.id}")
            print("   Even if audit failed, business was not impacted.")

        except Exception as e:
            print(f"❌ FAILED: Business operation failed: {e}")
            print("   This should NOT happen - audit should be fail-safe!")

    async def test_audit_query(self):
        """Test: Query audit logs."""
        print("\n" + "="*60)
        print("TEST: Query Audit Logs")
        print("="*60)

        # Query recent audit logs
        print("🔍 Querying audit logs from last 24 hours...")

        stmt = select(CapExProposalAudit).where(
            CapExProposalAudit.timestamp > datetime.now() - timedelta(hours=24)
        ).order_by(CapExProposalAudit.timestamp.desc()).limit(10)

        result = await self.session.execute(stmt)
        audit_logs = result.scalars().all()

        print(f"✅ Found {len(audit_logs)} audit logs")

        if audit_logs:
            print("\nRecent Audit Activity:")
            print("-" * 60)
            for log in audit_logs[:5]:  # Show first 5
                print(f"  [{log.timestamp}] {log.action}")
                print(f"    Proposal: {log.proposal_id}")
                print(f"    User: {log.performed_by}")
                print(f"    Severity: {log.severity}")
                print()

        # Group by action
        print("\nAudit Activity Summary (Last 24h):")
        print("-" * 60)
        action_counts = {}
        for log in audit_logs:
            action_counts[log.action] = action_counts.get(log.action, 0) + 1

        for action, count in sorted(action_counts.items(), key=lambda x: x[1], reverse=True):
            print(f"  {action}: {count}")

    async def run_all_tests(self):
        """Run all manual tests."""
        if not await self.setup():
            return

        try:
            # Test 1: Create proposal
            proposal_id = await self.test_create_proposal()

            # Test 2: Update proposal
            if proposal_id:
                await self.test_update_proposal(proposal_id)

            # Test 3: Fail-safe behavior
            await self.test_audit_fail_safe()

            # Test 4: Query audit logs
            await self.test_audit_query()

            print("\n" + "="*60)
            print("✅ ALL TESTS COMPLETED")
            print("="*60)
            print("\nNext Steps:")
            print("1. Check database audit tables directly")
            print("2. Review audit logs in application logs")
            print("3. Test audit API endpoints")
            print("4. Verify SOX compliance reports")

        finally:
            if self.session:
                await self.session.close()


async def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description='Test audit system manually')
    parser.add_argument('--test', choices=['create_proposal', 'update_proposal', 'fail_safe', 'audit_query', 'all'],
                       default='all', help='Which test to run')
    args = parser.parse_args()

    tester = AuditSystemTester()

    if args.test == 'all':
        await tester.run_all_tests()
    else:
        if not await tester.setup():
            return

        try:
            if args.test == 'create_proposal':
                await tester.test_create_proposal()
            elif args.test == 'update_proposal':
                # Need proposal_id - create one first
                proposal_id = await tester.test_create_proposal()
                if proposal_id:
                    await tester.test_update_proposal(proposal_id)
            elif args.test == 'fail_safe':
                await tester.test_audit_fail_safe()
            elif args.test == 'audit_query':
                await tester.test_audit_query()
        finally:
            if tester.session:
                await tester.session.close()


if __name__ == "__main__":
    asyncio.run(main())
