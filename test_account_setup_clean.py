#!/usr/bin/env python3
"""
Test cleaned up account setup - no workspace creation
"""

import requests
import json
import time

BASE_URL = "http://localhost:8001"

def test_account_setup_clean():
    """Test account signup and setup without workspace creation"""
    print("🧪 Testing Clean Account Setup (No Workspace)")
    print("=" * 60)
    
    # Step 1: Signup (minimal)
    email = f"test_clean_{int(time.time())}@example.com"
    signup_data = {
        "email": email,
        "password": "TestPassword123!",
        "first_name": "Test",
        "last_name": "User"
    }
    
    print("\n📋 Step 1: Account Signup (Minimal)")
    print("-" * 40)
    
    try:
        response = requests.post(f"{BASE_URL}/api/v1/core/accounts/public/signup", json=signup_data)
        
        print(f"📍 POST /api/v1/core/accounts/public/signup")
        print(f"📊 Status: {response.status_code}")
        
        if response.status_code != 200:
            print(f"❌ Signup failed: {response.text}")
            return False
            
        data = response.json()
        if 'data' not in data or 'tokens' not in data['data']:
            print("❌ No access token in response")
            return False
            
        access_token = data['data']['tokens']['access']
        account_id = data['data']['account']['id']
        print(f"✅ Account created: {account_id}")
        print(f"✅ Access token received")
        print(f"📊 Account status: {data['data']['account']['status']}")
        
        # Step 2: Complete setup (without workspace)
        print("\n📋 Step 2: Complete Account Setup (No Workspace)")
        print("-" * 40)
        
        setup_data = {
            "company_name": "Test Company Clean",
            "company_slug": f"test-company-{int(time.time())}"
        }
        
        headers = {"Authorization": f"Bearer {access_token}"}
        response = requests.post(
            f"{BASE_URL}/api/v1/core/accounts/setup", 
            json=setup_data,
            headers=headers
        )
        
        print(f"📍 POST /api/v1/core/accounts/setup")
        print(f"📊 Status: {response.status_code}")
        
        if response.status_code != 200:
            print(f"❌ Setup failed: {response.text}")
            return False
            
        setup_result = response.json()
        print(f"✅ Account setup completed")
        print(f"📊 Account status: {setup_result.get('account', {}).get('status', 'unknown')}")
        
        # Verify no workspace was created
        if 'workspace' in setup_result:
            print("❌ Unexpected: Workspace was created during setup!")
            return False
        else:
            print("✅ Correct: No workspace created during setup")
            
        return True
        
    except requests.exceptions.ConnectionError:
        print("❌ Connection failed - is the server running?")
        return False
    except Exception as e:
        print(f"❌ Request failed: {e}")
        return False

if __name__ == "__main__":
    print("🚀 Testing Clean Account Setup (No Workspace Creation)")
    print("=" * 70)
    
    if test_account_setup_clean():
        print("\n✅ ✅ ✅ Success! Account setup working correctly without workspace creation")
    else:
        print("\n❌ Test failed")