#!/usr/bin/env python3
"""
Test cleanup service functionality.

Verifies that retention policies and cleanup work correctly.
"""

import asyncio
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.services.cleanup_service import CleanupService
from core_platform.retention_policies import RetentionPolicies
from core_platform.entities import Account, User, Workspace
from core_platform.entities.audit_log import AuditLog


async def create_test_data():
    """Create test data with various ages for cleanup testing."""
    
    print("\n📝 Creating test data...")
    
    async with AsyncSessionLocal() as session:
        # Clean up any existing test data first
        from sqlalchemy import delete
        await session.execute(delete(Account).where(Account.slug.in_(['old-deleted-account', 'recent-deleted-account'])))
        await session.commit()
        # Create old soft-deleted account (should be cleaned up)
        old_account = Account(
            id=uuid4(),
            name="Old Deleted Account",
            slug="old-deleted-account",
            display_name="Old Deleted Account",
            type="BUSINESS",
            status="ACTIVE",
            created_by=uuid4(),
            updated_by=uuid4()
        )
        # Manually set deleted_at to old date
        old_account.deleted_at = datetime.now(timezone.utc) - timedelta(days=400)
        old_account.deleted_by = None  # System deletion
        old_account.delete_reason = "Test deletion"
        session.add(old_account)
        
        # Create recent soft-deleted account (should NOT be cleaned up)
        recent_account = Account(
            id=uuid4(),
            name="Recent Deleted Account",
            slug="recent-deleted-account",
            display_name="Recent Deleted Account",
            type="BUSINESS",
            status="ACTIVE",
            created_by=uuid4(),
            updated_by=uuid4()
        )
        recent_account.deleted_at = datetime.now(timezone.utc) - timedelta(days=30)
        recent_account.deleted_by = None  # System deletion
        recent_account.delete_reason = "Recent test deletion"
        session.add(recent_account)
        
        # Create old audit logs (should be cleaned up based on action)
        old_update_log = AuditLog(
            entity_type="Account",
            entity_id=uuid4(),
            action="UPDATE",
            user_id=None,  # System action
            timestamp=datetime.now(timezone.utc) - timedelta(days=365 * 4),  # 4 years old
            old_values={"status": "ACTIVE"},
            new_values={"status": "INACTIVE"},
            reason="Test update"
        )
        session.add(old_update_log)
        
        # Create recent audit log (should NOT be cleaned up)
        recent_log = AuditLog(
            entity_type="Account",
            entity_id=uuid4(),
            action="CREATE",
            user_id=None,  # System action
            timestamp=datetime.now(timezone.utc) - timedelta(days=30),
            new_values={"name": "Test Account"},
            reason="Test creation"
        )
        session.add(recent_log)
        
        await session.commit()
        
        print("✅ Test data created")
        return {
            "old_account_id": old_account.id,
            "recent_account_id": recent_account.id,
            "old_audit_id": old_update_log.id,
            "recent_audit_id": recent_log.id
        }


async def test_cleanup_summary():
    """Test getting cleanup summary without deleting."""
    
    print("\n📊 Testing cleanup summary...")
    
    service = CleanupService(dry_run=True)
    summary = await service.get_cleanup_summary()
    
    print("\nCleanup Summary:")
    print(f"  Soft-deleted records: {summary['soft_deleted']}")
    print(f"  Audit logs: {summary['audit_logs']}")
    print(f"  Total records to clean: {summary['total_records']}")
    
    return summary


async def test_dry_run_cleanup():
    """Test cleanup in dry-run mode."""
    
    print("\n🧪 Testing dry-run cleanup...")
    
    service = CleanupService(dry_run=True)
    
    # Test soft delete cleanup
    soft_delete_stats = await service.cleanup_soft_deleted_records()
    print(f"\nDry-run soft delete cleanup:")
    print(f"  Would delete: {soft_delete_stats['records_deleted']} records")
    print(f"  Details: {soft_delete_stats['details']}")
    
    # Test audit log cleanup
    audit_stats = await service.cleanup_audit_logs()
    print(f"\nDry-run audit log cleanup:")
    print(f"  Would delete: {audit_stats['total_deleted']} logs")
    print(f"  By action: {audit_stats['by_action']}")
    
    return soft_delete_stats, audit_stats


async def test_actual_cleanup(test_data):
    """Test actual cleanup (deletes data)."""
    
    print("\n🗑️ Testing actual cleanup...")
    
    service = CleanupService(dry_run=False, batch_size=10)
    
    # Run cleanup
    soft_delete_stats = await service.cleanup_soft_deleted_records()
    audit_stats = await service.cleanup_audit_logs()
    
    print(f"\nActual cleanup results:")
    print(f"  Soft-deleted records cleaned: {soft_delete_stats['records_deleted']}")
    print(f"  Audit logs cleaned: {audit_stats['total_deleted']}")
    
    # Verify old records were deleted
    async with AsyncSessionLocal() as session:
        from sqlalchemy import select
        
        # Check old account was deleted
        stmt = select(Account).where(Account.id == test_data["old_account_id"])
        result = await session.execute(stmt)
        old_account = result.scalar_one_or_none()
        
        if old_account is None:
            print("✅ Old soft-deleted account was permanently deleted")
        else:
            print("❌ Old account still exists")
        
        # Check recent account still exists
        stmt = select(Account).where(Account.id == test_data["recent_account_id"])
        result = await session.execute(stmt)
        recent_account = result.scalar_one_or_none()
        
        if recent_account is not None:
            print("✅ Recent soft-deleted account was preserved")
        else:
            print("❌ Recent account was incorrectly deleted")
        
        # Check audit logs
        stmt = select(AuditLog).where(AuditLog.id == test_data["old_audit_id"])
        result = await session.execute(stmt)
        old_audit = result.scalar_one_or_none()
        
        if old_audit is None:
            print("✅ Old audit log was deleted per retention policy")
        else:
            print("❌ Old audit log still exists")
        
        stmt = select(AuditLog).where(AuditLog.id == test_data["recent_audit_id"])
        result = await session.execute(stmt)
        recent_audit = result.scalar_one_or_none()
        
        if recent_audit is not None:
            print("✅ Recent audit log was preserved")
        else:
            print("❌ Recent audit log was incorrectly deleted")


async def test_retention_policies():
    """Test retention policy configuration."""
    
    print("\n📋 Testing retention policies...")
    
    # Test audit retention
    create_policy = RetentionPolicies.get_audit_retention("CREATE")
    print(f"\nCREATE action retention: {create_policy.duration.days} days")
    print(f"  Priority: {create_policy.priority.value}")
    print(f"  Description: {create_policy.description}")
    
    # Test entity-specific retention
    account_policy = RetentionPolicies.get_audit_retention("UPDATE", "Account")
    print(f"\nAccount audit retention: {account_policy.duration.days} days")
    
    # Test soft delete retention
    account_delete_policy = RetentionPolicies.get_soft_delete_retention("Account")
    print(f"\nAccount soft delete retention: {account_delete_policy.duration.days} days")
    
    # Get compliance summary
    summary = RetentionPolicies.get_compliance_summary()
    print(f"\nTotal policies configured: {len(summary['audit_logs']) + len(summary['soft_delete'])}")


async def main():
    """Run all cleanup tests."""
    
    print("\n" + "="*60)
    print("🧹 CLEANUP SERVICE TEST SUITE")
    print("="*60)
    
    try:
        # Test retention policies
        await test_retention_policies()
        
        # Create test data
        test_data = await create_test_data()
        
        # Get summary before cleanup
        await test_cleanup_summary()
        
        # Test dry-run
        await test_dry_run_cleanup()
        
        # Test actual cleanup
        await test_actual_cleanup(test_data)
        
        # Get summary after cleanup
        print("\n📊 Final summary after cleanup:")
        await test_cleanup_summary()
        
        print("\n" + "="*60)
        print("✅ ALL CLEANUP TESTS COMPLETED!")
        print("="*60)
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════╗
║           CLEANUP SERVICE TEST SUITE                    ║
║                                                          ║
║  This test verifies:                                    ║
║  • Retention policy configuration                       ║
║  • Cleanup summary generation                           ║
║  • Dry-run mode                                        ║
║  • Actual cleanup of old records                       ║
║  • Preservation of recent records                      ║
║                                                          ║
║  ⚠️  WARNING: This test creates and deletes data!      ║
╚══════════════════════════════════════════════════════════╝
    """)
    
    asyncio.run(main())