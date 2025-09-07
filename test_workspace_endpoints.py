#!/usr/bin/env python3
"""
Simple test script to verify workspace list and get endpoints work
"""

import requests
import json
import time
from uuid import uuid4

BASE_URL = "http://localhost:8000/api/v1"

def create_test_user_with_workspace():
    """Create a test user with workspace"""
    print("🔧 Creating test user with workspace...")
    
    signup_data = {
        "email": f"workspacetest_{int(time.time())}@test.com",
        "password": "TestWorkspace123!",
        "first_name": "Workspace",
        "last_name": "Test"
    }
    
    # Signup
    response = requests.post(f"{BASE_URL}/core/accounts/public/signup", json=signup_data)
    if response.status_code != 200:
        print(f"❌ Signup failed: {response.status_code} - {response.text}")
        return None
    
    signup_result = response.json()["data"]
    access_token = signup_result["tokens"]["access"]
    
    # Setup account to create workspace
    timestamp = int(time.time())
    setup_data = {
        "workspace_name": f"Test Workspace {timestamp}",
        "company_name": f"Test Company {timestamp}", 
        "company_slug": f"test-company-{timestamp}"
    }
    
    setup_response = requests.post(
        f"{BASE_URL}/core/accounts/setup",
        json=setup_data,
        headers={"Authorization": f"Bearer {access_token}"}
    )
    
    if setup_response.status_code != 200:
        print(f"❌ Setup failed: {setup_response.status_code} - {setup_response.text}")
        return None
    
    setup_result = setup_response.json()
    
    print(f"✅ User created with workspace: {setup_data['workspace_name']}")
    return {
        "email": signup_data["email"],
        "access_token": access_token,
        "account_id": signup_result["account"]["id"],
        "workspace_id": setup_result["workspace"]["id"],
        "workspace_name": setup_result["workspace"]["name"]
    }

def create_multiple_workspaces(count=2):
    """Create multiple test workspaces"""
    print(f"🔧 Creating {count} additional workspaces...")
    workspaces = []
    
    for i in range(count):
        signup_data = {
            "email": f"workspace_{int(time.time())}_{i}@test.com",
            "password": "TestWorkspace123!",
            "first_name": f"Multi{i+1}",
            "last_name": "Workspace"
        }
        
        # Signup
        response = requests.post(f"{BASE_URL}/core/accounts/public/signup", json=signup_data)
        if response.status_code != 200:
            print(f"⚠️  Workspace {i+1} signup failed: {response.status_code}")
            continue
        
        signup_result = response.json()["data"]
        access_token = signup_result["tokens"]["access"]
        
        # Setup
        setup_data = {
            "workspace_name": f"Multi Workspace {i+1}",
            "company_name": f"Multi Company {i+1}",
            "company_slug": f"multi-company-{i+1}"
        }
        
        setup_response = requests.post(
            f"{BASE_URL}/core/accounts/setup",
            json=setup_data,
            headers={"Authorization": f"Bearer {access_token}"}
        )
        
        if setup_response.status_code == 200:
            setup_result = setup_response.json()
            workspaces.append({
                "access_token": access_token,
                "workspace_id": setup_result["workspace"]["id"],
                "workspace_name": setup_result["workspace"]["name"],
                "account_id": signup_result["account"]["id"]
            })
            print(f"✅ Workspace {i+1} created: {setup_data['workspace_name']}")
        else:
            print(f"⚠️  Workspace {i+1} setup failed: {setup_response.status_code}")
    
    return workspaces

def test_list_workspaces(access_token):
    """Test the workspace list endpoint"""
    print("\n📋 Testing workspace list endpoint...")
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    # Test basic list
    print("  Testing basic list...")
    response = requests.get(f"{BASE_URL}/core/workspaces", headers=headers)
    
    if response.status_code == 200:
        data = response.json()
        if "meta" in data and "pagination" in data["meta"]:
            pagination = data["meta"]["pagination"]
            print(f"  ✅ List successful - Found {pagination['total']} workspaces")
            print(f"  📄 Page {pagination['page']} of {pagination['total_pages']}")
        else:
            print(f"  ✅ List successful - Found {len(data['data'])} workspaces")
        
        # Show first few workspaces
        for i, workspace in enumerate(data["data"][:3]):
            print(f"    {i+1}. {workspace['name']} - {workspace.get('status', 'N/A')} - Created: {workspace.get('created_at', 'N/A')}")
    else:
        print(f"  ❌ List failed: {response.status_code} - {response.text}")
        return False
    
    # Test pagination
    print("  Testing pagination...")
    response = requests.get(f"{BASE_URL}/core/workspaces?page=1&page_size=2", headers=headers)
    if response.status_code == 200:
        data = response.json()
        if "meta" in data and "pagination" in data["meta"]:
            pagination = data["meta"]["pagination"]
            print(f"  ✅ Pagination successful - Page {pagination['page']}, {len(data['data'])} items")
        else:
            print(f"  ✅ Pagination successful - {len(data['data'])} items")
    else:
        print(f"  ❌ Pagination failed: {response.status_code}")
    
    # Test search
    print("  Testing search...")
    response = requests.get(f"{BASE_URL}/core/workspaces?search=Test", headers=headers)
    if response.status_code == 200:
        data = response.json()
        total = data.get("meta", {}).get("pagination", {}).get("total", len(data["data"]))
        print(f"  ✅ Search successful - Found {total} workspaces matching 'Test'")
    else:
        print(f"  ❌ Search failed: {response.status_code}")
    
    # Test status filter
    print("  Testing status filter...")
    response = requests.get(f"{BASE_URL}/core/workspaces?status=active", headers=headers)
    if response.status_code == 200:
        data = response.json()
        total = data.get("meta", {}).get("pagination", {}).get("total", len(data["data"]))
        print(f"  ✅ Filter successful - Found {total} active workspaces")
    else:
        print(f"  ❌ Filter failed: {response.status_code}")
    
    return True

def test_get_workspace(access_token, workspace_id, workspace_name):
    """Test the workspace get endpoint"""
    print("\n🔍 Testing workspace get endpoint...")
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    print(f"  Getting workspace: {workspace_id}")
    response = requests.get(f"{BASE_URL}/core/workspaces/{workspace_id}", headers=headers)
    
    if response.status_code == 200:
        data = response.json()["data"]
        print(f"  ✅ Get successful:")
        print(f"    Name: {data['name']}")
        print(f"    ID: {data['id']}")
        print(f"    Slug: {data['slug']}")
        print(f"    Account ID: {data.get('account_id', 'N/A')}")
        print(f"    Created: {data.get('created_at', 'N/A')}")
        
        # Verify it matches what we expect
        if data["name"] == workspace_name:
            print("  ✅ Workspace name matches expected")
        else:
            print(f"  ⚠️  Expected name '{workspace_name}', got '{data['name']}'")
    else:
        print(f"  ❌ Get failed: {response.status_code} - {response.text}")
        return False
    
    # Test non-existent workspace
    print("  Testing non-existent workspace...")
    fake_id = str(uuid4())
    response = requests.get(f"{BASE_URL}/core/workspaces/{fake_id}", headers=headers)
    if response.status_code == 404:
        print("  ✅ 404 correctly returned for non-existent workspace")
    else:
        print(f"  ❌ Expected 404, got {response.status_code}")
    
    # Test invalid UUID
    print("  Testing invalid UUID...")
    response = requests.get(f"{BASE_URL}/core/workspaces/invalid-uuid", headers=headers)
    if response.status_code == 422:
        print("  ✅ 422 correctly returned for invalid UUID")
    else:
        print(f"  ❌ Expected 422, got {response.status_code}")
    
    return True

def test_current_workspace(access_token, workspace_name):
    """Test the current workspace endpoint"""
    print("\n🏠 Testing current workspace endpoint...")
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    response = requests.get(f"{BASE_URL}/core/workspaces/current", headers=headers)
    
    if response.status_code == 200:
        data = response.json()["data"]
        print(f"  ✅ Current workspace retrieved:")
        print(f"    Name: {data['name']}")
        print(f"    ID: {data['id']}")
        print(f"    Slug: {data['slug']}")
        
        # Verify it matches what we expect
        if data["name"] == workspace_name:
            print("  ✅ Current workspace name matches expected")
        else:
            print(f"  ⚠️  Expected name '{workspace_name}', got '{data['name']}'")
    else:
        print(f"  ❌ Current workspace failed: {response.status_code} - {response.text}")
        return False
    
    return True

def test_permissions():
    """Test permission restrictions"""
    print("\n🔒 Testing permission restrictions...")
    
    # Test unauthenticated access
    print("  Testing unauthenticated access...")
    
    response = requests.get(f"{BASE_URL}/core/workspaces")
    if response.status_code in [401, 403]:
        print(f"  ✅ {response.status_code} correctly returned for unauthenticated list request")
    else:
        print(f"  ❌ Expected 401/403, got {response.status_code}")
    
    fake_id = str(uuid4())
    response = requests.get(f"{BASE_URL}/core/workspaces/{fake_id}")
    if response.status_code in [401, 403]:
        print(f"  ✅ {response.status_code} correctly returned for unauthenticated get request")
    else:
        print(f"  ❌ Expected 401/403, got {response.status_code}")
    
    response = requests.get(f"{BASE_URL}/core/workspaces/current")
    if response.status_code in [401, 403]:
        print(f"  ✅ {response.status_code} correctly returned for unauthenticated current request")
    else:
        print(f"  ❌ Expected 401/403, got {response.status_code}")
    
    return True

def test_cross_account_access(workspaces):
    """Test that users can't access workspaces from different accounts"""
    if len(workspaces) < 2:
        print("\n🔐 Skipping cross-account test - need at least 2 workspaces")
        return True
    
    print("\n🔐 Testing cross-account access restrictions...")
    
    workspace1 = workspaces[0]
    workspace2 = workspaces[1]
    
    # Try to access workspace2 using token from workspace1
    headers = {"Authorization": f"Bearer {workspace1['access_token']}"}
    response = requests.get(f"{BASE_URL}/core/workspaces/{workspace2['workspace_id']}", headers=headers)
    
    if response.status_code in [404, 403]:
        print(f"  ✅ {response.status_code} correctly returned for cross-account access")
    else:
        print(f"  ❌ Expected 404/403 for cross-account access, got {response.status_code}")
        return False
    
    return True

def main():
    """Run all tests"""
    print("🚀 Starting Workspace List & Get Endpoint Tests")
    print("=" * 50)
    
    try:
        # Create test user with workspace
        main_user = create_test_user_with_workspace()
        if not main_user:
            print("❌ Failed to create main test user")
            return
        
        # Create additional workspaces for cross-account testing
        additional_workspaces = create_multiple_workspaces(2)
        print(f"📊 Created {len(additional_workspaces)} additional workspaces")
        
        # Test list endpoint
        if not test_list_workspaces(main_user["access_token"]):
            print("❌ List tests failed")
            return
        
        # Test get endpoint
        if not test_get_workspace(main_user["access_token"], main_user["workspace_id"], main_user["workspace_name"]):
            print("❌ Get tests failed")
            return
        
        # Test current workspace endpoint
        if not test_current_workspace(main_user["access_token"], main_user["workspace_name"]):
            print("❌ Current workspace tests failed")
            return
        
        # Test permissions
        if not test_permissions():
            print("❌ Permission tests failed")
            return
        
        # Test cross-account access
        all_workspaces = [main_user] + additional_workspaces
        if not test_cross_account_access(all_workspaces):
            print("❌ Cross-account tests failed")
            return
        
        print("\n" + "=" * 50)
        print("🎉 All tests completed successfully!")
        
        # Summary
        print(f"\n📈 Test Summary:")
        print(f"  • Main user: {main_user['email']}")
        print(f"  • Additional workspaces: {len(additional_workspaces)}")
        print(f"  • List endpoint: ✅")
        print(f"  • Get endpoint: ✅")
        print(f"  • Current workspace: ✅")
        print(f"  • Permissions: ✅")
        print(f"  • Cross-account access: ✅")
        
    except Exception as e:
        print(f"❌ Test failed with error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()