#!/usr/bin/env python3
"""
Test script for new authentication endpoints in api_gateway
"""

import json
import requests
import sys

# Configuration
BASE_URL = "http://localhost:8000"  # API Gateway runs on port 8000
API_V1 = "/api/v1"

def test_health():
    """Test if the server is running"""
    try:
        response = requests.get(f"{BASE_URL}/health")
        if response.status_code == 200:
            print("✅ API Gateway is running!")
            data = response.json()
            print(f"   Status: {data.get('status')}")
            print(f"   Service: {data.get('service')}")
            return True
        else:
            print("❌ API Gateway responded with error")
            return False
    except requests.exceptions.ConnectionError:
        print("❌ API Gateway is not running on port 8000!")
        print("   Start it with: python -m api_gateway.main")
        return False


def test_quick_login():
    """Test the quick login endpoint"""
    endpoint = f"{BASE_URL}{API_V1}/auth/quick-login"
    
    print(f"\n📋 Testing quick login")
    print(f"   Endpoint: {endpoint}")
    
    try:
        response = requests.post(
            endpoint,
            json={"email": "test@example.com"}
        )
        
        print(f"   Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print("   ✅ Quick login successful!")
            print(f"   Token: {data.get('access_token', 'N/A')[:50]}...")
            print(f"   User: {data.get('user', {}).get('email', 'N/A')}")
            print(f"   Account: {data.get('account', {}).get('name', 'N/A')}")
            return data.get('access_token')
        else:
            print(f"   ❌ Quick login failed: {response.text}")
            return None
            
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return None


def test_regular_login():
    """Test the regular login endpoint"""
    endpoint = f"{BASE_URL}{API_V1}/auth/login"
    
    print(f"\n📋 Testing regular login")
    print(f"   Endpoint: {endpoint}")
    print(f"   Email: test@example.com")
    print(f"   Password: Test@123")
    
    try:
        response = requests.post(
            endpoint,
            json={
                "email": "test@example.com",
                "password": "Test@123"
            }
        )
        
        print(f"   Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print("   ✅ Login successful!")
            print(f"   Token: {data.get('access_token', 'N/A')[:50]}...")
            print(f"   User: {data.get('user', {}).get('display_name', 'N/A')}")
            print(f"   Roles: {', '.join(data.get('roles', []))}")
            return data.get('access_token')
        else:
            print(f"   ❌ Login failed: {response.text}")
            return None
            
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return None


def test_test_token():
    """Test the test-token endpoint"""
    endpoint = f"{BASE_URL}{API_V1}/auth/test-token"
    
    print(f"\n📋 Testing test-token endpoint (GET)")
    print(f"   Endpoint: {endpoint}")
    
    try:
        response = requests.get(endpoint)
        
        print(f"   Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print("   ✅ Test token generated!")
            print(f"   Token: {data.get('access_token', 'N/A')[:50]}...")
            return data.get('access_token')
        else:
            print(f"   ❌ Test token failed: {response.text}")
            return None
            
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return None


def test_current_user(token):
    """Test the /me endpoint with a token"""
    endpoint = f"{BASE_URL}{API_V1}/auth/me"
    
    print(f"\n📋 Testing current user endpoint")
    print(f"   Endpoint: {endpoint}")
    
    if not token:
        print("   ⚠️  No token available, skipping test")
        return
    
    try:
        response = requests.get(
            endpoint,
            headers={"Authorization": f"Bearer {token}"}
        )
        
        print(f"   Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print("   ✅ Current user retrieved!")
            print(f"   ID: {data.get('id', 'N/A')}")
            print(f"   Email: {data.get('email', 'N/A')}")
            print(f"   Username: {data.get('username', 'N/A')}")
            print(f"   Display Name: {data.get('display_name', 'N/A')}")
        else:
            print(f"   ❌ Failed to get current user: {response.text}")
            
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")


def test_refresh_token(token):
    """Test token refresh"""
    endpoint = f"{BASE_URL}{API_V1}/auth/refresh"
    
    print(f"\n📋 Testing token refresh")
    print(f"   Endpoint: {endpoint}")
    
    if not token:
        print("   ⚠️  No token available, skipping test")
        return
    
    try:
        response = requests.post(
            endpoint,
            headers={"Authorization": f"Bearer {token}"}
        )
        
        print(f"   Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print("   ✅ Token refreshed!")
            print(f"   New Token: {data.get('access_token', 'N/A')[:50]}...")
        else:
            print(f"   ❌ Token refresh failed: {response.text}")
            
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")


def main():
    """Run all tests"""
    print("=" * 60)
    print("🧪 Testing New Authentication System in API Gateway")
    print("=" * 60)
    
    # Check if server is running
    if not test_health():
        print("\n⚠️  Please start the API Gateway first:")
        print("   python -m api_gateway.main")
        sys.exit(1)
    
    # Test different login methods
    token = None
    
    # Try quick login first
    token = test_quick_login()
    
    # If quick login fails, try regular login
    if not token:
        print("\n⚠️  Quick login failed, trying regular login...")
        token = test_regular_login()
    
    # If regular login fails, try test token
    if not token:
        print("\n⚠️  Regular login failed, trying test token...")
        token = test_test_token()
    
    # Test authenticated endpoints
    if token:
        test_current_user(token)
        test_refresh_token(token)
    else:
        print("\n❌ Could not obtain a valid token for testing authenticated endpoints")
        print("   Make sure the test user exists:")
        print("   Run: task db:test-user")
    
    print("\n" + "=" * 60)
    print("✅ Testing complete!")
    print("=" * 60)


if __name__ == "__main__":
    main()