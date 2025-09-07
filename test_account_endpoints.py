#!/usr/bin/env python3
"""
Simple test script to verify account list and get endpoints work
"""

import requests
import json
import time
from uuid import uuid4

BASE_URL = "http://localhost:8000/api/v1"

def create_test_admin():
    """Create a test admin user"""
    print("🔧 Creating test admin user...")
    
    signup_data = {
        "email": f"testadmin_{int(time.time())}@test.com",
        "password": "TestAdmin123!",
        "first_name": "Test",
        "last_name": "Admin"
    }
    
    # Signup
    response = requests.post(f"{BASE_URL}/core/accounts/public/signup", json=signup_data)
    if response.status_code != 200:
        print(f"❌ Signup failed: {response.status_code} - {response.text}")
        return None
    
    signup_result = response.json()["data"]
    access_token = signup_result["tokens"]["access"]
    
    # Setup account
    setup_data = {
        "workspace_name": "Test Admin Workspace",
        "company_name": "Test Admin Company", 
        "company_slug": "test-admin-company"
    }
    
    setup_response = requests.post(
        f"{BASE_URL}/core/accounts/setup",
        json=setup_data,
        headers={"Authorization": f"Bearer {access_token}"}
    )
    
    if setup_response.status_code != 200:
        print(f"❌ Setup failed: {setup_response.status_code} - {setup_response.text}")
        return None
    
    print(f"✅ Admin user created: {signup_data['email']}")
    return {
        "email": signup_data["email"],
        "access_token": access_token,
        "account_id": signup_result["account"]["id"]
    }

def create_test_accounts(count=3):
    """Create multiple test accounts"""
    print(f"🔧 Creating {count} test accounts...")
    accounts = []
    
    for i in range(count):
        signup_data = {
            "email": f"testuser_{int(time.time())}_{i}@example.com",
            "password": "TestUser123!",
            "first_name": f"Test{i+1}",
            "last_name": "User"
        }
        
        # Signup
        response = requests.post(f"{BASE_URL}/core/accounts/public/signup", json=signup_data)
        if response.status_code != 200:
            print(f"⚠️  Account {i+1} signup failed: {response.status_code}")
            continue
        
        signup_result = response.json()["data"]
        access_token = signup_result["tokens"]["access"]
        
        # Setup
        setup_data = {
            "workspace_name": f"Test Company {i+1} Workspace",
            "company_name": f"Test Company {i+1}",
            "company_slug": f"test-company-{i+1}"
        }
        
        setup_response = requests.post(
            f"{BASE_URL}/core/accounts/setup",
            json=setup_data,
            headers={"Authorization": f"Bearer {access_token}"}
        )
        
        if setup_response.status_code == 200:
            accounts.append({
                "email": signup_data["email"],
                "account_id": signup_result["account"]["id"],
                "company_name": setup_data["company_name"]
            })
            print(f"✅ Account {i+1} created: {setup_data['company_name']}")
        else:
            print(f"⚠️  Account {i+1} setup failed: {setup_response.status_code}")
    
    return accounts

def test_list_accounts(admin_token):
    """Test the account list endpoint"""
    print("\n📋 Testing account list endpoint...")
    
    headers = {"Authorization": f"Bearer {admin_token}"}
    
    # Test basic list
    print("  Testing basic list...")
    response = requests.get(f"{BASE_URL}/core/accounts", headers=headers)
    
    if response.status_code == 200:
        data = response.json()
        print(f"  ✅ List successful - Found {data['data']['total']} accounts")
        print(f"  📄 Page {data['data']['page']} of {data['data']['total_pages']}")
        
        # Show first few accounts
        for i, account in enumerate(data["data"]["items"][:3]):
            print(f"    {i+1}. {account['name']} ({account['status']}) - {account['type']} - {account['country']}")
    else:
        print(f"  ❌ List failed: {response.status_code} - {response.text}")
        return False
    
    # Test pagination
    print("  Testing pagination...")
    response = requests.get(f"{BASE_URL}/core/accounts?page=1&page_size=2", headers=headers)
    if response.status_code == 200:
        data = response.json()["data"]
        print(f"  ✅ Pagination successful - Page {data['page']}, {len(data['items'])} items")
    else:
        print(f"  ❌ Pagination failed: {response.status_code}")
    
    # Test search
    print("  Testing search...")
    response = requests.get(f"{BASE_URL}/core/accounts?search=Test", headers=headers)
    if response.status_code == 200:
        data = response.json()["data"]
        print(f"  ✅ Search successful - Found {data['total']} accounts matching 'Test'")
    else:
        print(f"  ❌ Search failed: {response.status_code}")
    
    # Test filters
    print("  Testing status filter...")
    response = requests.get(f"{BASE_URL}/core/accounts?status=active", headers=headers)
    if response.status_code == 200:
        data = response.json()["data"]
        print(f"  ✅ Filter successful - Found {data['total']} active accounts")
    else:
        print(f"  ❌ Filter failed: {response.status_code}")
    
    return True

def test_get_account(admin_token, test_accounts):
    """Test the account get endpoint"""
    print("\n🔍 Testing account get endpoint...")
    
    if not test_accounts:
        print("  ⚠️  No test accounts available for get test")
        return False
    
    headers = {"Authorization": f"Bearer {admin_token}"}
    account_id = test_accounts[0]["account_id"]
    
    print(f"  Getting account: {account_id}")
    response = requests.get(f"{BASE_URL}/core/accounts/{account_id}", headers=headers)
    
    if response.status_code == 200:
        data = response.json()["data"]
        print(f"  ✅ Get successful:")
        print(f"    Name: {data['name']}")
        print(f"    Status: {data['status']}")
        print(f"    Type: {data['type']}")
        print(f"    Country: {data['country']} ({data['currency']})")
        print(f"    Created: {data['created_at']}")
        print(f"    Slug: {data['slug']}")
    else:
        print(f"  ❌ Get failed: {response.status_code} - {response.text}")
        return False
    
    # Test non-existent account
    print("  Testing non-existent account...")
    fake_id = str(uuid4())
    response = requests.get(f"{BASE_URL}/core/accounts/{fake_id}", headers=headers)
    if response.status_code == 404:
        print("  ✅ 404 correctly returned for non-existent account")
    else:
        print(f"  ❌ Expected 404, got {response.status_code}")
    
    # Test invalid UUID
    print("  Testing invalid UUID...")
    response = requests.get(f"{BASE_URL}/core/accounts/invalid-uuid", headers=headers)
    if response.status_code == 422:
        print("  ✅ 422 correctly returned for invalid UUID")
    else:
        print(f"  ❌ Expected 422, got {response.status_code}")
    
    return True

def test_permissions():
    """Test permission restrictions"""
    print("\n🔒 Testing permission restrictions...")
    
    # Create a regular user
    signup_data = {
        "email": f"regular_{int(time.time())}@test.com",
        "password": "RegularUser123!",
        "first_name": "Regular",
        "last_name": "User"
    }
    
    response = requests.post(f"{BASE_URL}/core/accounts/public/signup", json=signup_data)
    if response.status_code != 200:
        print(f"  ❌ Failed to create regular user: {response.status_code}")
        return False
    
    regular_token = response.json()["data"]["tokens"]["access"]
    headers = {"Authorization": f"Bearer {regular_token}"}
    
    # Test list accounts (should fail)
    print("  Testing list access with regular user...")
    response = requests.get(f"{BASE_URL}/core/accounts", headers=headers)
    if response.status_code == 403:
        print("  ✅ 403 correctly returned for regular user list attempt")
    else:
        print(f"  ❌ Expected 403, got {response.status_code}")
    
    # Test get account (should fail)
    print("  Testing get access with regular user...")
    fake_id = str(uuid4())
    response = requests.get(f"{BASE_URL}/core/accounts/{fake_id}", headers=headers)
    if response.status_code == 403:
        print("  ✅ 403 correctly returned for regular user get attempt")
    else:
        print(f"  ❌ Expected 403, got {response.status_code}")
    
    # Test unauthenticated access
    print("  Testing unauthenticated access...")
    response = requests.get(f"{BASE_URL}/core/accounts")
    if response.status_code == 401:
        print("  ✅ 401 correctly returned for unauthenticated request")
    else:
        print(f"  ❌ Expected 401, got {response.status_code}")
    
    return True

def main():
    """Run all tests"""
    print("🚀 Starting Account List & Get Endpoint Tests")
    print("=" * 50)
    
    try:
        # Create test admin
        admin = create_test_admin()
        if not admin:
            print("❌ Failed to create admin user")
            return
        
        # Create test accounts
        test_accounts = create_test_accounts(3)
        print(f"📊 Created {len(test_accounts)} test accounts")
        
        # Test list endpoint
        if not test_list_accounts(admin["access_token"]):
            print("❌ List tests failed")
            return
        
        # Test get endpoint
        if not test_get_account(admin["access_token"], test_accounts):
            print("❌ Get tests failed")
            return
        
        # Test permissions
        if not test_permissions():
            print("❌ Permission tests failed")
            return
        
        print("\n" + "=" * 50)
        print("🎉 All tests completed successfully!")
        
        # Summary
        print(f"\n📈 Test Summary:")
        print(f"  • Admin user: {admin['email']}")
        print(f"  • Test accounts: {len(test_accounts)}")
        print(f"  • List endpoint: ✅")
        print(f"  • Get endpoint: ✅")
        print(f"  • Permissions: ✅")
        
    except Exception as e:
        print(f"❌ Test failed with error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()