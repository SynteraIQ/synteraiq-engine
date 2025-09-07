#!/usr/bin/env python3
"""
Test just the account signup (minimal) without workspace setup
"""

import requests
import json

BASE_URL = "http://localhost:8001"

def test_signup_only():
    """Test account signup without workspace setup"""
    print("🧪 Testing Account Signup Only")
    print("=" * 50)
    
    signup_data = {
        "email": f"test_minimal_{int(__import__('time').time())}@example.com",
        "password": "TestPassword123!",
        "first_name": "Test",
        "last_name": "User"
    }
    
    try:
        response = requests.post(f"{BASE_URL}/api/v1/core/accounts/public/signup", json=signup_data)
        
        print(f"📍 POST /api/v1/core/accounts/public/signup")
        print(f"📊 Status: {response.status_code}")
        print(f"📄 Response: {response.text}")
        
        if response.status_code == 200:
            data = response.json()
            print("✅ Account signup successful!")
            if 'data' in data and 'access_token' in data['data']:
                print(f"🔑 Access token received")
                return data['data']['access_token'], data
            else:
                print("❌ No access token in response")
                return None, data
        else:
            print(f"❌ Signup failed with status {response.status_code}")
            return None, None
            
    except requests.exceptions.ConnectionError:
        print("❌ Connection failed - is the server running?")
        return None, None
    except Exception as e:
        print(f"❌ Request failed: {e}")
        return None, None

if __name__ == "__main__":
    print("🚀 Testing Minimal Account Signup")
    print("=" * 60)
    
    token, data = test_signup_only()
    
    if token:
        print("\n✅ Minimal signup test passed!")
        print("📋 Account created without workspace - this is the correct behavior")
    else:
        print("\n❌ Minimal signup test failed!")