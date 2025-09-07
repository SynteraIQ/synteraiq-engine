#!/usr/bin/env python3
"""
Simple Workspace Endpoint Test
Just test the endpoints without creating new accounts
"""

import requests
import json

BASE_URL = "http://localhost:8001"

def test_workspace_list():
    """Test workspace list endpoint"""
    print("🧪 Testing Workspace List Endpoint")
    print("=" * 50)
    
    # Test without authentication first
    url = f"{BASE_URL}/api/v1/core/workspaces/"
    response = requests.get(url)
    
    print(f"📍 GET {url}")
    print(f"📊 Status: {response.status_code}")
    print(f"📄 Response: {response.text}")
    
    if response.status_code == 401:
        print("✅ Expected 401 - authentication required")
        return True
    elif response.status_code == 422:
        print("✅ Expected 422 - validation error for missing account_id")
        return True
    else:
        print(f"❌ Unexpected status: {response.status_code}")
        return False

def test_workspace_get():
    """Test workspace get endpoint"""
    print("\n🧪 Testing Workspace Get Endpoint")
    print("=" * 50)
    
    # Test with dummy UUID
    workspace_id = "00000000-0000-0000-0000-000000000000"
    url = f"{BASE_URL}/api/v1/core/workspaces/{workspace_id}"
    response = requests.get(url)
    
    print(f"📍 GET {url}")
    print(f"📊 Status: {response.status_code}")
    print(f"📄 Response: {response.text}")
    
    if response.status_code == 401:
        print("✅ Expected 401 - authentication required")
        return True
    elif response.status_code == 404:
        print("✅ Expected 404 - workspace not found")
        return True
    else:
        print(f"❌ Unexpected status: {response.status_code}")
        return False

if __name__ == "__main__":
    print("🚀 Starting Simple Workspace Endpoint Tests")
    print("=" * 60)
    
    try:
        list_result = test_workspace_list()
        get_result = test_workspace_get()
        
        if list_result and get_result:
            print("\n✅ All endpoint tests passed!")
        else:
            print("\n❌ Some tests failed")
            
    except requests.exceptions.ConnectionError:
        print("❌ Connection failed - is the server running?")
    except Exception as e:
        print(f"❌ Test failed with error: {e}")