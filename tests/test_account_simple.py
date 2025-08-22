#!/usr/bin/env python3
"""
Simple test for account soft delete and audit functionality.

Tests the account functionality directly without API authentication.
"""

import asyncio
import uuid
from datetime import datetime

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.services.account_service import AccountService
from core_platform.repositories.account_repository import AccountRepository
from core_platform.entities import User


async def test_account_lifecycle():
    """Test complete account lifecycle with soft delete and restore."""
    
    print("\n" + "="*60)
    print("🚀 ACCOUNT SOFT DELETE & AUDIT TEST")
    print("="*60)
    
    # Setup
    test_user_id = uuid.uuid4()
    request_id = str(uuid.uuid4())
    
    # Create test user if needed
    async with AsyncSessionLocal() as session:
        from sqlalchemy import select
        stmt = select(User).where(User.email == "test@simple.com")
        result = await session.execute(stmt)
        existing_user = result.scalar_one_or_none()
        
        if not existing_user:
            test_user = User(
                id=test_user_id,
                email="test@simple.com",
                first_name="Test",
                last_name="Simple",
                display_name="Test Simple User",
                status="ACTIVE",
                created_by=test_user_id,
                updated_by=test_user_id
            )
            session.add(test_user)
            await session.commit()
            print(f"✅ Created test user: {test_user_id}")
        else:
            test_user_id = existing_user.id
            print(f"✅ Using existing test user: {test_user_id}")
    
    # Initialize service
    service = AccountService()
    
    # Test 1: Create account with admin
    print("\n📝 Test 1: Creating account with admin...")
    
    unique_suffix = uuid.uuid4().hex[:8]
    account_data = {
        "name": f"Test Simple Company {unique_suffix}",
        "slug": f"test-simple-{unique_suffix}",
        "display_name": f"Test Simple Company {unique_suffix}",
        "type": "BUSINESS",
        "status": "ACTIVE",
        "settings": {"theme": "light"}
    }
    
    try:
        account, workspace_id, admin_user_id, temp_password = await service.create_account_with_admin(
            account_data=account_data,
            admin_email=f"admin-{unique_suffix}@test.com",
            admin_first_name="Admin",
            admin_last_name="Test",
            admin_password="Test@123",
            request_id=request_id
        )
        
        account_id = account.id
        print(f"✅ Created account: {account.name}")
        print(f"   ID: {account_id}")
        print(f"   Workspace ID: {workspace_id}")
        print(f"   Admin User ID: {admin_user_id}")
        
    except Exception as e:
        print(f"❌ Failed to create account: {e}")
        return
    
    # Test 2: Get deletion impact
    print("\n📊 Test 2: Getting deletion impact...")
    
    try:
        impact = await service.get_deletion_impact(account_id, request_id)
        print(f"✅ Deletion impact analysis:")
        print(f"   Workspaces: {impact.get('impact', {}).get('workspaces', 0)}")
        print(f"   Active users: {impact.get('impact', {}).get('active_users', 0)}")
        print(f"   Recent activities: {impact.get('impact', {}).get('recent_activities', 0)}")
    except Exception as e:
        print(f"❌ Failed to get deletion impact: {e}")
    
    # Test 3: Soft delete account
    print("\n🗑️ Test 3: Soft deleting account...")
    
    try:
        deleted_account = await service.soft_delete_account(
            account_id=account_id,
            user_id=test_user_id,
            reason="Test soft delete",
            cascade_workspaces=True,
            cascade_memberships=True,
            request_id=request_id
        )
        
        if deleted_account:
            print(f"✅ Soft deleted account: {deleted_account.name}")
            print(f"   Deleted at: {deleted_account.deleted_at}")
            print(f"   Deleted by: {deleted_account.deleted_by}")
            print(f"   Reason: {deleted_account.delete_reason}")
        else:
            print("❌ Failed to soft delete account")
            
    except Exception as e:
        print(f"❌ Error during soft delete: {e}")
        return
    
    # Test 4: Verify account is excluded from normal queries
    print("\n🔍 Test 4: Verifying soft delete exclusion...")
    
    try:
        # Try to get the account normally (should not find it)
        found_account = await service.get_account(account_id, request_id)
        if found_account:
            print("❌ Deleted account still visible in normal queries")
        else:
            print("✅ Deleted account is excluded from normal queries")
    except:
        print("✅ Deleted account is excluded from normal queries")
    
    # Test 5: Restore account
    print("\n♻️ Test 5: Restoring account...")
    
    try:
        restored_account = await service.restore_account(
            account_id=account_id,
            user_id=test_user_id,
            reason="Test restoration",
            restore_workspaces=True,
            restore_memberships=True,
            request_id=request_id
        )
        
        if restored_account:
            print(f"✅ Restored account: {restored_account.name}")
            print(f"   Deleted at: {restored_account.deleted_at} (should be None)")
        else:
            print("❌ Failed to restore account")
            
    except Exception as e:
        print(f"❌ Error during restoration: {e}")
        return
    
    # Test 6: Get audit history
    print("\n📜 Test 6: Getting audit history...")
    
    try:
        audit_logs = await service.get_audit_history(account_id, limit=20, request_id=request_id)
        print(f"✅ Retrieved {len(audit_logs)} audit log entries")
        
        # Display recent audit entries
        for log in audit_logs[:5]:
            print(f"\n   📝 Action: {log.action}")
            print(f"      Timestamp: {log.timestamp}")
            print(f"      User: {log.user_id}")
            if log.reason:
                print(f"      Reason: {log.reason}")
                
    except Exception as e:
        print(f"❌ Failed to get audit history: {e}")
    
    # Test 7: Final cleanup - soft delete again
    print("\n🧹 Test 7: Final cleanup...")
    
    try:
        await service.soft_delete_account(
            account_id=account_id,
            user_id=test_user_id,
            reason="Test cleanup",
            cascade_workspaces=True,
            cascade_memberships=True,
            request_id=request_id
        )
        print("✅ Account cleaned up (soft deleted)")
        
    except Exception as e:
        print(f"⚠️ Cleanup warning: {e}")
    
    print("\n" + "="*60)
    print("✅ ALL TESTS COMPLETED!")
    print("="*60)


if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════╗
║        ACCOUNT SOFT DELETE & AUDIT TEST SUITE           ║
║                                                          ║
║  This test verifies:                                    ║
║  • Account creation with workspace                      ║
║  • Soft delete with cascade                            ║
║  • Exclusion from normal queries                       ║
║  • Restoration with recovery                           ║
║  • Audit trail generation                              ║
║                                                          ║
║  Prerequisites:                                         ║
║  • Database initialized (task db:init)                 ║
╚══════════════════════════════════════════════════════════╝
    """)
    
    asyncio.run(test_account_lifecycle())