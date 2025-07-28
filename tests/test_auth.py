#!/usr/bin/env python3
"""
Test script for authentication endpoint
"""

import requests
import json

# Configuration
BASE_URL = "http://localhost:5001"
LOGIN_ENDPOINT = f"{BASE_URL}/auth/login"

def test_login():
    """Test the login endpoint"""
    
    # Test data
    test_email = "admin@example.com"  # This should match a user in your database
    
    print(f"Testing login with email: {test_email}")
    print(f"Endpoint: {LOGIN_ENDPOINT}")
    print("-" * 50)
    
    try:
        # Make the request
        response = requests.post(
            LOGIN_ENDPOINT,
            headers={"Content-Type": "application/json"},
            json={"email": test_email}
        )
        
        print(f"Status Code: {response.status_code}")
        print(f"Response Headers: {dict(response.headers)}")
        
        if response.status_code == 200:
            data = response.json()
            print("✅ Login successful!")
            print(f"Response: {json.dumps(data, indent=2)}")
            
            # Extract key information
            if data.get("success"):
                print(f"\n📋 Summary:")
                print(f"  User: {data.get('user', {}).get('email', 'N/A')}")
                print(f"  Account: {data.get('account', {}).get('name', 'N/A')}")
                print(f"  Redirect URL: {data.get('redirect_url', 'N/A')}")
                print(f"  Token: {'✅ Present' if data.get('token') else '❌ Missing'}")
        else:
            print("❌ Login failed!")
            print(f"Error: {response.text}")
            
    except requests.exceptions.ConnectionError:
        print("❌ Connection failed! Make sure the backend server is running on port 5001")
    except Exception as e:
        print(f"❌ Unexpected error: {str(e)}")

def test_health():
    """Test if the server is running"""
    try:
        response = requests.get(f"{BASE_URL}/")
        if response.status_code == 200:
            print("✅ Server is running!")
            return True
        else:
            print("❌ Server responded with error")
            return False
    except requests.exceptions.ConnectionError:
        print("❌ Server is not running!")
        return False

if __name__ == "__main__":
    print("🧪 Testing Synteraiq Authentication System")
    print("=" * 50)
    
    # First check if server is running
    if test_health():
        print("\n" + "=" * 50)
        test_login()
    else:
        print("\nPlease start the backend server first:")
        print("cd synteraiq-engine/apps/api")
        print("python -m uvicorn main:app --reload --host 0.0.0.0 --port 5001") 