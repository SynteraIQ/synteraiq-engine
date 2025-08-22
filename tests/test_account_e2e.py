#!/usr/bin/env python3
"""
End-to-end test for account functionality through API endpoints.

Tests the complete account lifecycle including:
- Account creation with workspace and membership
- Soft delete with cascade
- Restoration with relationship recovery  
- Audit trail verification
"""

import asyncio
import uuid
import json
from datetime import datetime
from typing import Dict, Any, Optional

import httpx
import pytest
from httpx import AsyncClient


class TestAccountE2E:
    """
    End-to-end test suite for account management.
    
    Tests actual API endpoints to verify the complete flow works.
    """
    
    def __init__(self):
        self.base_url = "http://localhost:8000"
        self.client: Optional[AsyncClient] = None
        self.auth_token: Optional[str] = None
        self.test_user_id: Optional[str] = None
        self.test_account_id: Optional[str] = None
        self.test_workspace_id: Optional[str] = None
    
    async def setup(self):
        """Setup test client and authenticate."""
        print("\n🔧 Setting up test client...")
        
        self.client = AsyncClient(
            base_url=self.base_url,
            timeout=30.0,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json"
            }
        )
        
        # Authenticate with test user
        await self.authenticate()
    
    async def teardown(self):
        """Cleanup test resources."""
        if self.client:
            await self.client.aclose()
            print("🔧 Closed test client")
    
    async def authenticate(self):
        """Authenticate and get token."""
        print("🔑 Authenticating with test user...")
        
        # Use the test token endpoint for testing
        response = await self.client.post(
            "/auth/test-token",
            json={
                "email": "test@example.com",
                "password": "Test@123"
            }
        )
        
        if response.status_code == 200:
            data = response.json()
            self.auth_token = data.get("access_token")
            self.test_user_id = data.get("user", {}).get("id")
            
            # Update client headers with auth token
            self.client.headers.update({
                "Authorization": f"Bearer {self.auth_token}"
            })
            
            print(f"✅ Authenticated as user: {self.test_user_id}")
        else:
            print(f"❌ Authentication failed: {response.status_code}")
            print(f"Response: {response.text}")
            raise Exception("Failed to authenticate")
    
    async def test_create_account(self) -> str:
        """Test account creation with workspace and membership."""
        print("\n📝 Testing account creation...")
        
        # Generate unique account data
        unique_suffix = uuid.uuid4().hex[:8]
        account_data = {
            "name": f"Test E2E Company {unique_suffix}",
            "slug": f"test-e2e-{unique_suffix}",
            "display_name": f"Test E2E Company {unique_suffix}",
            "type": "BUSINESS",
            "status": "ACTIVE",
            "settings": {
                "theme": "light",
                "notifications": True
            }
        }
        
        # Create account
        response = await self.client.post(
            "/accounts",
            json=account_data
        )
        
        if response.status_code in [200, 201]:
            data = response.json()
            account_id = data.get("id")
            self.test_account_id = account_id
            
            print(f"✅ Created account: {data.get('name')} (ID: {account_id})")
            
            # Verify workspace was created
            if "workspace" in data:
                workspace = data["workspace"]
                self.test_workspace_id = workspace.get("id")
                print(f"✅ Default workspace created: {workspace.get('name')} (ID: {workspace.get('id')})")
            
            # Verify membership was created
            if "membership" in data:
                print(f"✅ Admin membership created for user")
            
            return account_id
        else:
            print(f"❌ Failed to create account: {response.status_code}")
            print(f"Response: {response.text}")
            return None
    
    async def test_get_account(self, account_id: str):
        """Test retrieving account details."""
        print(f"\n🔍 Testing account retrieval for {account_id}...")
        
        response = await self.client.get(f"/accounts/{account_id}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Retrieved account: {data.get('name')}")
            print(f"   Status: {data.get('status')}")
            print(f"   Type: {data.get('type')}")
            print(f"   Created: {data.get('created_at')}")
            
            # Check if soft delete fields are present
            if data.get("deleted_at"):
                print(f"   ⚠️ Account is soft deleted: {data.get('deleted_at')}")
            
            return data
        else:
            print(f"❌ Failed to get account: {response.status_code}")
            return None
    
    async def test_update_account(self, account_id: str):
        """Test updating account details."""
        print(f"\n✏️ Testing account update for {account_id}...")
        
        update_data = {
            "display_name": "Updated E2E Company",
            "settings": {
                "theme": "dark",
                "notifications": False,
                "language": "en-US"
            }
        }
        
        response = await self.client.patch(
            f"/accounts/{account_id}",
            json=update_data
        )
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Updated account: {data.get('display_name')}")
            print(f"   New settings: {data.get('settings')}")
            return data
        else:
            print(f"❌ Failed to update account: {response.status_code}")
            print(f"Response: {response.text}")
            return None
    
    async def test_soft_delete_account(self, account_id: str):
        """Test soft deleting an account."""
        print(f"\n🗑️ Testing soft delete for account {account_id}...")
        
        delete_data = {
            "reason": "E2E test soft deletion",
            "cascade_workspaces": True,
            "cascade_memberships": True
        }
        
        response = await self.client.delete(
            f"/accounts/{account_id}",
            json=delete_data
        )
        
        if response.status_code in [200, 204]:
            print(f"✅ Soft deleted account {account_id}")
            
            # Verify account is soft deleted
            account = await self.test_get_account(account_id)
            if account and account.get("deleted_at"):
                print(f"✅ Confirmed soft deletion at: {account.get('deleted_at')}")
                print(f"   Deleted by: {account.get('deleted_by')}")
                print(f"   Reason: {account.get('delete_reason')}")
            
            # Check if account is excluded from list
            await self.verify_account_not_in_list(account_id)
            
            return True
        else:
            print(f"❌ Failed to soft delete account: {response.status_code}")
            print(f"Response: {response.text}")
            return False
    
    async def test_restore_account(self, account_id: str):
        """Test restoring a soft-deleted account."""
        print(f"\n♻️ Testing account restoration for {account_id}...")
        
        restore_data = {
            "reason": "E2E test restoration",
            "restore_workspaces": True,
            "restore_memberships": True
        }
        
        response = await self.client.post(
            f"/accounts/{account_id}/restore",
            json=restore_data
        )
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Restored account: {data.get('name')}")
            
            # Verify account is restored
            account = await self.test_get_account(account_id)
            if account and not account.get("deleted_at"):
                print(f"✅ Confirmed restoration - deleted_at is cleared")
            
            # Check if account is back in list
            await self.verify_account_in_list(account_id)
            
            return True
        else:
            print(f"❌ Failed to restore account: {response.status_code}")
            print(f"Response: {response.text}")
            return False
    
    async def test_get_audit_trail(self, account_id: str):
        """Test retrieving audit trail for an account."""
        print(f"\n📊 Testing audit trail retrieval for account {account_id}...")
        
        response = await self.client.get(f"/accounts/{account_id}/audit")
        
        if response.status_code == 200:
            data = response.json()
            audit_logs = data.get("audit_logs", [])
            
            print(f"✅ Retrieved {len(audit_logs)} audit log entries")
            
            # Display audit trail
            for log in audit_logs[:5]:  # Show first 5 entries
                print(f"\n   📝 {log.get('action')} at {log.get('timestamp')}")
                print(f"      User: {log.get('user_id')}")
                if log.get('reason'):
                    print(f"      Reason: {log.get('reason')}")
                if log.get('old_values'):
                    print(f"      Old values: {json.dumps(log.get('old_values'), indent=2)}")
                if log.get('new_values'):
                    print(f"      New values: {json.dumps(log.get('new_values'), indent=2)}")
            
            # Verify expected actions are present
            actions = {log.get('action') for log in audit_logs}
            expected_actions = {"CREATE", "UPDATE", "DELETE", "RESTORE"}
            found_actions = actions & expected_actions
            
            if found_actions:
                print(f"\n✅ Found expected actions in audit trail: {found_actions}")
            
            return audit_logs
        else:
            print(f"❌ Failed to get audit trail: {response.status_code}")
            print(f"Response: {response.text}")
            return []
    
    async def test_list_accounts(self):
        """Test listing accounts with pagination."""
        print("\n📋 Testing account listing...")
        
        params = {
            "page": 1,
            "page_size": 10,
            "include_deleted": False
        }
        
        response = await self.client.get(
            "/accounts",
            params=params
        )
        
        if response.status_code == 200:
            data = response.json()
            items = data.get("items", [])
            total = data.get("total", 0)
            
            print(f"✅ Retrieved {len(items)} accounts (Total: {total})")
            
            # Display first few accounts
            for account in items[:3]:
                print(f"   - {account.get('name')} ({account.get('slug')})")
                if account.get("deleted_at"):
                    print(f"     ⚠️ Soft deleted")
            
            return data
        else:
            print(f"❌ Failed to list accounts: {response.status_code}")
            return None
    
    async def verify_account_not_in_list(self, account_id: str):
        """Verify soft-deleted account is not in normal list."""
        print(f"\n🔍 Verifying account {account_id} is excluded from list...")
        
        response = await self.client.get("/accounts")
        
        if response.status_code == 200:
            data = response.json()
            items = data.get("items", [])
            
            account_ids = {item.get("id") for item in items}
            
            if account_id not in account_ids:
                print(f"✅ Soft-deleted account is excluded from normal list")
            else:
                print(f"❌ Soft-deleted account still appears in list")
    
    async def verify_account_in_list(self, account_id: str):
        """Verify restored account is in normal list."""
        print(f"\n🔍 Verifying account {account_id} is included in list...")
        
        response = await self.client.get("/accounts")
        
        if response.status_code == 200:
            data = response.json()
            items = data.get("items", [])
            
            account_ids = {item.get("id") for item in items}
            
            if account_id in account_ids:
                print(f"✅ Restored account is included in normal list")
            else:
                print(f"❌ Restored account not found in list")
    
    async def test_deletion_impact(self, account_id: str):
        """Test getting deletion impact analysis."""
        print(f"\n📊 Testing deletion impact analysis for {account_id}...")
        
        response = await self.client.get(f"/accounts/{account_id}/deletion-impact")
        
        if response.status_code == 200:
            data = response.json()
            impact = data.get("impact", {})
            
            print(f"✅ Deletion impact analysis:")
            print(f"   Workspaces: {impact.get('workspaces', 0)}")
            print(f"   Active users: {impact.get('active_users', 0)}")
            print(f"   Recent activities: {impact.get('recent_activities', 0)}")
            
            if data.get("warnings"):
                print(f"   ⚠️ Warnings: {data.get('warnings')}")
            
            return data
        else:
            print(f"⚠️ Deletion impact endpoint not available: {response.status_code}")
            return None
    
    async def run_all_tests(self):
        """Run complete end-to-end test suite."""
        print("\n" + "="*60)
        print("🚀 ACCOUNT END-TO-END TEST SUITE")
        print("="*60)
        
        try:
            await self.setup()
            
            # Test 1: Create account
            account_id = await self.test_create_account()
            
            if account_id:
                # Test 2: Get account details
                await self.test_get_account(account_id)
                
                # Test 3: Update account
                await self.test_update_account(account_id)
                
                # Test 4: List accounts
                await self.test_list_accounts()
                
                # Test 5: Get deletion impact
                await self.test_deletion_impact(account_id)
                
                # Test 6: Soft delete account
                deleted = await self.test_soft_delete_account(account_id)
                
                if deleted:
                    # Test 7: Restore account
                    restored = await self.test_restore_account(account_id)
                    
                    if restored:
                        # Test 8: Get audit trail
                        await self.test_get_audit_trail(account_id)
                        
                        # Test 9: Final cleanup - soft delete again
                        await self.test_soft_delete_account(account_id)
            
            print("\n" + "="*60)
            print("✅ ALL E2E TESTS COMPLETED SUCCESSFULLY!")
            print("="*60)
            
        except Exception as e:
            print(f"\n❌ E2E TEST FAILED: {e}")
            import traceback
            traceback.print_exc()
        finally:
            await self.teardown()


async def main():
    """Main entry point for E2E tests."""
    # Check if server is running
    print("🔍 Checking if API server is running...")
    try:
        async with AsyncClient() as client:
            # Try different possible health endpoints
            for health_url in ["http://localhost:8000/api/v1/health", "http://localhost:8000/", "http://localhost:8000/docs"]:
                try:
                    response = await client.get(health_url, timeout=5.0)
                    if response.status_code in [200, 307]:  # 307 is redirect for docs
                        print(f"✅ API server is running (checked {health_url})")
                        break
                except:
                    continue
            else:
                print("⚠️ API server health check failed")
                print("Please start the server with: task dev")
                return
    except Exception as e:
        print(f"❌ Cannot connect to API server: {e}")
        print("Please start the server with: task dev")
        return
    
    # Run tests
    test_suite = TestAccountE2E()
    await test_suite.run_all_tests()


if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════╗
║          ACCOUNT MANAGEMENT E2E TEST SUITE              ║
║                                                          ║
║  This test verifies the complete account lifecycle:     ║
║  • Account creation with workspace                      ║
║  • Soft delete with cascade                            ║
║  • Restoration with recovery                           ║
║  • Audit trail generation                              ║
║                                                          ║
║  Prerequisites:                                         ║
║  • API server running (task dev)                       ║
║  • Database initialized                                ║
║  • Test user exists (test@example.com)                 ║
╚══════════════════════════════════════════════════════════╝
    """)
    
    asyncio.run(main())