#!/usr/bin/env python3
"""
Test script for Frontend Authentication
"""

import json
import time

import requests

# Configuration
BACKEND_URL = "http://localhost:5001"
FRONTEND_URL = "http://localhost:3000"


def test_backend_auth_endpoints():
    """Test backend auth endpoints directly"""
    print("🔍 Testing Backend Auth Endpoints...")

    # Test token generation
    try:
        response = requests.post(
            f"{BACKEND_URL}/auth/test-token?email=test@example.com"
        )
        if response.status_code == 200:
            data = response.json()
            if data.get("success") and data.get("token"):
                print("✅ Backend token generation working")
                token = data["token"]

                # Test /auth/me endpoint
                headers = {"Authorization": f"Bearer {token}"}
                me_response = requests.get(f"{BACKEND_URL}/auth/me", headers=headers)
                if me_response.status_code == 200:
                    print("✅ Backend /auth/me endpoint working")
                else:
                    print(f"❌ Backend /auth/me failed: {me_response.status_code}")

                # Test smart upload with token
                upload_response = requests.get(
                    f"{BACKEND_URL}/smart-upload/history?limit=5", headers=headers
                )
                if upload_response.status_code == 200:
                    print("✅ Backend smart upload with auth working")
                else:
                    print(
                        f"❌ Backend smart upload failed: {upload_response.status_code}"
                    )

                return token
            else:
                print("❌ Backend token generation failed - invalid response")
                return None
        else:
            print(f"❌ Backend token generation failed: {response.status_code}")
            return None
    except Exception as e:
        print(f"❌ Backend auth test error: {str(e)}")
        return None


def test_frontend_connection():
    """Test frontend is accessible"""
    print("\n🔍 Testing Frontend Connection...")
    try:
        response = requests.get(FRONTEND_URL, timeout=5)
        if response.status_code == 200:
            print("✅ Frontend is accessible")
            return True
        else:
            print(f"❌ Frontend returned status: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Frontend connection failed: {str(e)}")
        return False


def main():
    """Run all tests"""
    print("🚀 Testing Frontend Authentication")
    print("=" * 50)

    # Test backend auth
    token = test_backend_auth_endpoints()

    # Test frontend
    frontend_ok = test_frontend_connection()

    print("\n" + "=" * 50)
    print("📊 Frontend Authentication Test Results:")

    if token:
        print("✅ Backend Authentication: WORKING")
        print(f"   - Token: {token[:50]}...")
    else:
        print("❌ Backend Authentication: FAILED")

    if frontend_ok:
        print("✅ Frontend Connection: WORKING")
    else:
        print("❌ Frontend Connection: FAILED")

    if token and frontend_ok:
        print("\n🎉 Frontend authentication should work!")
        print("\n📋 Next Steps:")
        print("1. Start the frontend: cd ../synteraiq-ui && npm run dev")
        print("2. Access: http://localhost:3000")
        print("3. Use the test token for authentication")
        print("4. Test smart upload functionality")
    else:
        print("\n⚠️  Some tests failed. Please check the issues above.")

    return token is not None and frontend_ok


if __name__ == "__main__":
    main()
