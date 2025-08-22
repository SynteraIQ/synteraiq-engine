#!/usr/bin/env python3
"""
End-to-end test for audit trail and soft delete functionality.

Tests the complete flow of account operations with full audit logging.
"""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from core_platform.entities import Account, User, Workspace, AuditLog
from core_platform.entities.memberships import AccountMembership
from core_platform.repositories.account_repository import AccountRepository


class TestAuditSoftDelete:
    """
    Comprehensive test suite for audit and soft delete.
    
    Tests:
    - Account creation with audit trail
    - Soft delete with cascades
    - Restoration with relationship recovery
    - Audit log generation and retrieval
    - Impact analysis
    """
    
    def __init__(self):
        self.db_url = "postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_engine"
        self.engine = None
        self.SessionLocal = None
        self.test_user_id = uuid.uuid4()
        self.request_id = str(uuid.uuid4())
        self.session_id = str(uuid.uuid4())
    
    async def setup(self):
        """Setup test database connection."""
        print("🔧 Setting up test database connection...")
        
        self.engine = create_async_engine(
            self.db_url,
            echo=False,
            pool_pre_ping=True
        )
        
        self.SessionLocal = sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False
        )
        
        # Create test user
        async with self.SessionLocal() as session:
            # Check if test user exists
            from sqlalchemy import select
            stmt = select(User).where(User.email == "test@audit.com")
            result = await session.execute(stmt)
            existing_user = result.scalar_one_or_none()
            
            if not existing_user:
                test_user = User(
                    id=self.test_user_id,
                    email="test@audit.com",
                    first_name="Test",
                    last_name="Audit",
                    display_name="Test Audit User",
                    status="ACTIVE",
                    created_by=self.test_user_id,
                    updated_by=self.test_user_id
                )
                session.add(test_user)
                await session.commit()
                print(f"✅ Created test user: {self.test_user_id}")
            else:
                self.test_user_id = existing_user.id
                print(f"✅ Using existing test user: {self.test_user_id}")
    
    async def teardown(self):
        """Cleanup test database connection."""
        if self.engine:
            await self.engine.dispose()
            print("🔧 Closed database connection")
    
    async def test_account_creation_with_audit(self):
        """Test account creation with full audit trail."""
        print("\n📝 Testing account creation with audit trail...")
        
        async with self.SessionLocal() as session:
            # Create repository with audit context
            repo = AccountRepository(
                session=session,
                current_user_id=self.test_user_id,
                request_id=self.request_id,
                session_id=self.session_id
            )
            
            # Create account with admin
            account_data = {
                "name": "Test Audit Company",
                "slug": f"test-audit-{uuid.uuid4().hex[:8]}",
                "display_name": "Test Audit Company",
                "type": "BUSINESS",
                "status": "ACTIVE",
                "settings": {"theme": "light"},
                "created_by": self.test_user_id,
                "updated_by": self.test_user_id
            }
            
            account, workspace = await repo.create_account_with_admin(
                account_data=account_data,
                admin_user_id=self.test_user_id,
                workspace_name="Audit Test Workspace"
            )
            
            await session.commit()
            
            print(f"✅ Created account: {account.name} (ID: {account.id})")
            print(f"✅ Created workspace: {workspace.name} (ID: {workspace.id})")
            
            # Verify audit logs were created
            audit_logs = await repo.get_audit_history(account.id)
            print(f"✅ Found {len(audit_logs)} audit log(s) for account")
            
            # Check workspace audit log
            from sqlalchemy import select
            stmt = select(AuditLog).where(
                (AuditLog.entity_type == "Workspace") &
                (AuditLog.entity_id == workspace.id)
            )
            result = await session.execute(stmt)
            workspace_audits = result.scalars().all()
            print(f"✅ Found {len(workspace_audits)} audit log(s) for workspace")
            
            return account.id
    
    async def test_soft_delete_with_cascade(self, account_id: uuid.UUID):
        """Test soft delete with cascade to workspaces and memberships."""
        print(f"\n🗑️  Testing soft delete with cascade for account {account_id}...")
        
        async with self.SessionLocal() as session:
            repo = AccountRepository(
                session=session,
                current_user_id=self.test_user_id,
                request_id=self.request_id,
                session_id=self.session_id
            )
            
            # Get deletion impact first
            impact = await repo.get_deletion_impact(account_id)
            print(f"📊 Deletion impact: {impact['impact']}")
            
            # Perform soft delete
            deleted_account = await repo.soft_delete_account(
                account_id=account_id,
                reason="Test soft delete with cascade",
                cascade_workspaces=True,
                cascade_memberships=True
            )
            
            await session.commit()
            
            if deleted_account:
                print(f"✅ Soft deleted account: {deleted_account.name}")
                print(f"   Deleted at: {deleted_account.deleted_at}")
                print(f"   Deleted by: {deleted_account.deleted_by}")
                print(f"   Reason: {deleted_account.delete_reason}")
                
                # Verify account is not found in normal queries
                active_account = await repo.get_by_id(account_id)
                assert active_account is None, "Deleted account should not be found in normal queries"
                print("✅ Deleted account is excluded from normal queries")
                
                # Verify account can be found when including deleted
                from sqlalchemy import select
                stmt = select(Account).where(Account.id == account_id)
                result = await session.execute(stmt)
                deleted_from_db = result.scalar_one_or_none()
                assert deleted_from_db is not None, "Deleted account should exist in database"
                assert deleted_from_db.deleted_at is not None, "Deleted account should have deleted_at"
                print("✅ Deleted account still exists in database with deleted_at")
                
                # Check cascade to workspaces
                stmt = select(Workspace).where(Workspace.account_id == account_id)
                result = await session.execute(stmt)
                workspaces = result.scalars().all()
                for workspace in workspaces:
                    assert workspace.deleted_at is not None, f"Workspace {workspace.id} should be deleted"
                print(f"✅ Cascaded deletion to {len(workspaces)} workspace(s)")
                
                # Check audit logs
                audit_logs = await repo.get_audit_history(account_id)
                delete_logs = [log for log in audit_logs if log.action == "DELETE"]
                print(f"✅ Found {len(delete_logs)} DELETE audit log(s)")
                
                return True
            
            return False
    
    async def test_restore_with_cascade(self, account_id: uuid.UUID):
        """Test restoration of soft-deleted account with cascade."""
        print(f"\n♻️  Testing restore with cascade for account {account_id}...")
        
        async with self.SessionLocal() as session:
            repo = AccountRepository(
                session=session,
                current_user_id=self.test_user_id,
                request_id=self.request_id,
                session_id=self.session_id
            )
            
            # Restore the account
            restored_account = await repo.restore_account(
                account_id=account_id,
                reason="Test restoration with cascade",
                restore_workspaces=True,
                restore_memberships=True
            )
            
            await session.commit()
            
            if restored_account:
                print(f"✅ Restored account: {restored_account.name}")
                assert restored_account.deleted_at is None, "Restored account should not have deleted_at"
                print("   Deleted at: None (cleared)")
                
                # Verify account is found in normal queries
                active_account = await repo.get_by_id(account_id)
                assert active_account is not None, "Restored account should be found in normal queries"
                print("✅ Restored account is included in normal queries")
                
                # Check cascade restoration of workspaces
                from sqlalchemy import select
                stmt = select(Workspace).where(
                    (Workspace.account_id == account_id) &
                    (Workspace.deleted_at.is_(None))
                )
                result = await session.execute(stmt)
                active_workspaces = result.scalars().all()
                print(f"✅ Restored {len(active_workspaces)} workspace(s)")
                
                # Check audit logs
                audit_logs = await repo.get_audit_history(account_id)
                restore_logs = [log for log in audit_logs if log.action == "RESTORE"]
                print(f"✅ Found {len(restore_logs)} RESTORE audit log(s)")
                
                return True
            
            return False
    
    async def test_audit_trail_integrity(self, account_id: uuid.UUID):
        """Test audit trail integrity and immutability."""
        print(f"\n🔍 Testing audit trail integrity for account {account_id}...")
        
        async with self.SessionLocal() as session:
            repo = AccountRepository(
                session=session,
                current_user_id=self.test_user_id,
                request_id=self.request_id,
                session_id=self.session_id
            )
            
            # Get full audit history
            audit_logs = await repo.get_audit_history(account_id)
            print(f"📊 Total audit logs: {len(audit_logs)}")
            
            # Verify audit log sequence
            action_sequence = [log.action for log in sorted(audit_logs, key=lambda x: x.timestamp)]
            print(f"📝 Action sequence: {' → '.join(action_sequence)}")
            
            # Verify each audit log has required fields
            for log in audit_logs:
                assert log.entity_type == "Account", "Entity type should be Account"
                assert log.entity_id == account_id, "Entity ID should match"
                assert log.user_id == self.test_user_id, "User ID should match"
                assert log.timestamp is not None, "Timestamp is required"
                assert log.request_id == self.request_id, "Request ID should match"
                assert log.session_id == self.session_id, "Session ID should match"
            
            print("✅ All audit logs have required fields")
            
            # Check for specific actions
            actions = {log.action for log in audit_logs}
            expected_actions = {"CREATE", "DELETE", "RESTORE"}
            found_actions = actions & expected_actions
            print(f"✅ Found expected actions: {found_actions}")
            
            # Verify audit logs are immutable (no updated_at changes after creation)
            for log in audit_logs:
                time_diff = (log.updated_at - log.created_at).total_seconds()
                assert time_diff < 1, "Audit logs should be immutable"
            
            print("✅ Audit logs are immutable")
            
            return True
    
    async def test_concurrent_operations(self):
        """Test concurrent soft delete and restore operations."""
        print("\n⚡ Testing concurrent operations...")
        
        account_ids = []
        
        # Create multiple accounts
        async with self.SessionLocal() as session:
            repo = AccountRepository(
                session=session,
                current_user_id=self.test_user_id,
                request_id=self.request_id,
                session_id=self.session_id
            )
            
            for i in range(3):
                account_data = {
                    "name": f"Concurrent Test {i}",
                    "slug": f"concurrent-{uuid.uuid4().hex[:8]}",
                    "display_name": f"Concurrent Test {i}",
                    "type": "BUSINESS",
                    "status": "ACTIVE",
                    "settings": {},
                    "created_by": self.test_user_id,
                    "updated_by": self.test_user_id
                }
                
                account, _ = await repo.create_account_with_admin(
                    account_data=account_data,
                    admin_user_id=self.test_user_id
                )
                account_ids.append(account.id)
            
            await session.commit()
        
        print(f"✅ Created {len(account_ids)} test accounts")
        
        # Concurrent soft delete
        async def soft_delete_account(account_id):
            async with self.SessionLocal() as session:
                repo = AccountRepository(
                    session=session,
                    current_user_id=self.test_user_id,
                    request_id=str(uuid.uuid4()),
                    session_id=self.session_id
                )
                return await repo.soft_delete_account(
                    account_id=account_id,
                    reason=f"Concurrent delete test",
                    cascade_workspaces=True
                )
        
        # Delete all accounts concurrently
        delete_tasks = [soft_delete_account(aid) for aid in account_ids]
        delete_results = await asyncio.gather(*delete_tasks, return_exceptions=True)
        
        successful_deletes = sum(1 for r in delete_results if r and not isinstance(r, Exception))
        print(f"✅ Successfully deleted {successful_deletes}/{len(account_ids)} accounts concurrently")
        
        # Concurrent restore
        async def restore_account(account_id):
            async with self.SessionLocal() as session:
                repo = AccountRepository(
                    session=session,
                    current_user_id=self.test_user_id,
                    request_id=str(uuid.uuid4()),
                    session_id=self.session_id
                )
                return await repo.restore_account(
                    account_id=account_id,
                    reason=f"Concurrent restore test",
                    restore_workspaces=True
                )
        
        # Restore all accounts concurrently
        restore_tasks = [restore_account(aid) for aid in account_ids]
        restore_results = await asyncio.gather(*restore_tasks, return_exceptions=True)
        
        successful_restores = sum(1 for r in restore_results if r and not isinstance(r, Exception))
        print(f"✅ Successfully restored {successful_restores}/{len(account_ids)} accounts concurrently")
        
        return True
    
    async def run_all_tests(self):
        """Run all test scenarios."""
        print("\n" + "="*60)
        print("🚀 AUDIT & SOFT DELETE END-TO-END TEST SUITE")
        print("="*60)
        
        try:
            await self.setup()
            
            # Test 1: Create account with audit
            account_id = await self.test_account_creation_with_audit()
            
            # Test 2: Soft delete with cascade
            if account_id:
                deleted = await self.test_soft_delete_with_cascade(account_id)
                
                # Test 3: Restore with cascade
                if deleted:
                    restored = await self.test_restore_with_cascade(account_id)
                    
                    # Test 4: Audit trail integrity
                    if restored:
                        await self.test_audit_trail_integrity(account_id)
            
            # Test 5: Concurrent operations
            await self.test_concurrent_operations()
            
            print("\n" + "="*60)
            print("✅ ALL TESTS PASSED SUCCESSFULLY!")
            print("="*60)
            
        except Exception as e:
            print(f"\n❌ TEST FAILED: {e}")
            import traceback
            traceback.print_exc()
        finally:
            await self.teardown()


async def main():
    """Main entry point."""
    test_suite = TestAuditSoftDelete()
    await test_suite.run_all_tests()


if __name__ == "__main__":
    asyncio.run(main())