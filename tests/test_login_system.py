#!/usr/bin/env python3
"""
Test script for Login System
"""

import requests
import json
import time

# Configuration
BACKEND_URL = "http://localhost:5001"
FRONTEND_URL = "http://localhost:3000"

def test_backend_health():
    """Test backend health endpoint"""
    print("🔍 Testing Backend Health...")
    try:
        response = requests.get(f"{BACKEND_URL}/health")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Backend is healthy: {data['message']}")
            return True
        else:
            print(f"❌ Backend health check failed: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Backend connection failed: {str(e)}")
        return False

def test_auth_endpoints():
    """Test authentication endpoints"""
    print("\n🔍 Testing Authentication Endpoints...")
    try:
        response = requests.get(f"{BACKEND_URL}/openapi.json")
        if response.status_code == 200:
            openapi = response.json()
            auth_paths = [
                path for path in openapi['paths'].keys() 
                if 'auth' in path
            ]
            
            expected_auth_endpoints = [
                "/auth/test-token",
                "/auth/me", 
                "/auth/setup-tier",
                "/auth/logout"
            ]
            
            print(f"✅ Found {len(auth_paths)} auth endpoints:")
            for endpoint in auth_paths:
                print(f"   - {endpoint}")
            
            # Check if all expected endpoints exist
            missing = [ep for ep in expected_auth_endpoints if ep not in auth_paths]
            if missing:
                print(f"⚠️  Missing endpoints: {missing}")
                return False
            else:
                print("✅ All expected auth endpoints are available")
                return True
        else:
            print(f"❌ Failed to get OpenAPI spec: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Failed to test auth endpoints: {str(e)}")
        return False

def test_token_generation():
    """Test JWT token generation"""
    print("\n🔍 Testing Token Generation...")
    try:
        response = requests.post(f"{BACKEND_URL}/auth/test-token?email=test@example.com")
        if response.status_code == 200:
            data = response.json()
            if data.get('success') and data.get('token'):
                print("✅ Token generation successful")
                print(f"   - Token: {data['token'][:50]}...")
                print(f"   - User: {data['user']['email']}")
                return data['token']
            else:
                print("❌ Token generation failed - invalid response")
                return None
        else:
            print(f"❌ Token generation failed: {response.status_code}")
            return None
    except Exception as e:
        print(f"❌ Token generation error: {str(e)}")
        return None

def test_authenticated_endpoints(token):
    """Test endpoints that require authentication"""
    print("\n🔍 Testing Authenticated Endpoints...")
    headers = {"Authorization": f"Bearer {token}"}
    
    tests = [
        ("/auth/me", "GET"),
        ("/auth/setup-tier", "POST"),
        ("/auth/logout", "POST"),
        ("/smart-upload/history?limit=5", "GET")
    ]
    
    passed = 0
    total = len(tests)
    
    for endpoint, method in tests:
        try:
            if method == "GET":
                response = requests.get(f"{BACKEND_URL}{endpoint}", headers=headers)
            else:
                response = requests.post(f"{BACKEND_URL}{endpoint}", headers=headers)
            
            if response.status_code in [200, 201]:
                print(f"✅ {method} {endpoint} - Success")
                passed += 1
            else:
                print(f"❌ {method} {endpoint} - Failed ({response.status_code})")
        except Exception as e:
            print(f"❌ {method} {endpoint} - Error: {str(e)}")
    
    print(f"📊 Authenticated endpoints: {passed}/{total} passed")
    return passed == total

def test_unauthorized_access():
    """Test that endpoints properly reject unauthorized access"""
    print("\n🔍 Testing Unauthorized Access...")
    
    tests = [
        ("/auth/me", "GET"),
        ("/auth/setup-tier", "POST"), 
        ("/auth/logout", "POST"),
        ("/smart-upload/history", "GET")
    ]
    
    passed = 0
    total = len(tests)
    
    for endpoint, method in tests:
        try:
            if method == "GET":
                response = requests.get(f"{BACKEND_URL}{endpoint}")
            else:
                response = requests.post(f"{BACKEND_URL}{endpoint}")
            
            if response.status_code == 401:
                print(f"✅ {method} {endpoint} - Properly requires authentication")
                passed += 1
            else:
                print(f"❌ {method} {endpoint} - Unexpected response: {response.status_code}")
        except Exception as e:
            print(f"❌ {method} {endpoint} - Error: {str(e)}")
    
    print(f"📊 Unauthorized access tests: {passed}/{total} passed")
    return passed == total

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
    print("🚀 Testing Login System")
    print("=" * 50)
    
    # Test backend health
    if not test_backend_health():
        print("❌ Backend health check failed. Exiting.")
        return False
    
    # Test auth endpoints exist
    if not test_auth_endpoints():
        print("❌ Auth endpoints check failed. Exiting.")
        return False
    
    # Test token generation
    token = test_token_generation()
    if not token:
        print("❌ Token generation failed. Exiting.")
        return False
    
    # Test authenticated endpoints
    auth_success = test_authenticated_endpoints(token)
    
    # Test unauthorized access
    unauth_success = test_unauthorized_access()
    
    # Test frontend
    frontend_success = test_frontend_connection()
    
    print("\n" + "=" * 50)
    print("📊 Login System Test Results:")
    print(f"✅ Backend Health: PASSED")
    print(f"✅ Auth Endpoints: PASSED") 
    print(f"✅ Token Generation: PASSED")
    print(f"{'✅' if auth_success else '❌'} Authenticated Endpoints: {'PASSED' if auth_success else 'FAILED'}")
    print(f"{'✅' if unauth_success else '❌'} Unauthorized Access: {'PASSED' if unauth_success else 'FAILED'}")
    print(f"{'✅' if frontend_success else '❌'} Frontend Connection: {'PASSED' if frontend_success else 'FAILED'}")
    
    overall_success = auth_success and unauth_success and frontend_success
    
    if overall_success:
        print("\n🎉 Login System is working correctly!")
        print("\n📋 Next Steps:")
        print("1. Access the frontend at: http://localhost:3000")
        print("2. Use the test token for authentication")
        print("3. Test the smart upload functionality")
        print("4. Check the API docs at: http://localhost:5001/docs")
    else:
        print("\n⚠️  Some tests failed. Please check the issues above.")
    
    return overall_success

if __name__ == "__main__":
    main() 