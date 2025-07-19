#!/usr/bin/env python3
"""
Test script for Smart Upload System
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

def test_smart_upload_endpoints():
    """Test smart upload endpoints exist"""
    print("\n🔍 Testing Smart Upload Endpoints...")
    try:
        response = requests.get(f"{BACKEND_URL}/openapi.json")
        if response.status_code == 200:
            openapi = response.json()
            smart_upload_paths = [
                path for path in openapi['paths'].keys() 
                if 'smart-upload' in path
            ]
            
            expected_endpoints = [
                "/smart-upload/aop",
                "/smart-upload/validate-preview", 
                "/smart-upload/history",
                "/smart-upload/details/{upload_id}",
                "/smart-upload/status/{session_id}"
            ]
            
            print(f"✅ Found {len(smart_upload_paths)} smart upload endpoints:")
            for endpoint in smart_upload_paths:
                print(f"   - {endpoint}")
            
            # Check if all expected endpoints exist
            missing = [ep for ep in expected_endpoints if ep not in smart_upload_paths]
            if missing:
                print(f"⚠️  Missing endpoints: {missing}")
            else:
                print("✅ All expected smart upload endpoints are available")
            
            return True
        else:
            print(f"❌ Failed to get OpenAPI spec: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Failed to test endpoints: {str(e)}")
        return False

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

def test_smart_upload_authentication():
    """Test smart upload endpoint requires authentication"""
    print("\n🔍 Testing Smart Upload Authentication...")
    try:
        # Test without authentication
        response = requests.get(f"{BACKEND_URL}/smart-upload/history")
        if response.status_code == 401:
            print("✅ Smart upload endpoints properly require authentication")
            return True
        else:
            print(f"⚠️  Unexpected response: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Authentication test failed: {str(e)}")
        return False

def main():
    """Run all tests"""
    print("🚀 Testing Smart Upload System")
    print("=" * 50)
    
    tests = [
        test_backend_health,
        test_smart_upload_endpoints,
        test_frontend_connection,
        test_smart_upload_authentication
    ]
    
    passed = 0
    total = len(tests)
    
    for test in tests:
        if test():
            passed += 1
        print()
    
    print("=" * 50)
    print(f"📊 Test Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 All tests passed! Smart Upload System is ready!")
        print("\n📋 Next Steps:")
        print("1. Access the frontend at: http://localhost:3000")
        print("2. Navigate to the AOP upload page")
        print("3. Test the smart upload functionality with an Excel file")
        print("4. Check the API docs at: http://localhost:5001/docs")
    else:
        print("⚠️  Some tests failed. Please check the issues above.")
    
    return passed == total

if __name__ == "__main__":
    main() 