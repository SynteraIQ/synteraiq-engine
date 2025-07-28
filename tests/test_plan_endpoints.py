#!/usr/bin/env python3
"""
Test script for plan endpoints
"""

import requests
import json
from uuid import uuid4

# Configuration
BASE_URL = "http://localhost:5001"
TEST_ACCOUNT_ID = "550e8400-e29b-41d4-a716-446655440000"  # Use a valid UUID

def test_plan_endpoints():
    """Test all plan-related endpoints"""
    
    print("🧪 Testing Plan Endpoints")
    print("=" * 50)
    
    # Test 1: Get available plans
    print("\n1. Testing GET /accounts/plans")
    try:
        response = requests.get(f"{BASE_URL}/accounts/plans")
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            plans = response.json()
            print("✅ Available plans retrieved successfully")
            print(f"Plans: {list(plans.keys())}")
        else:
            print(f"❌ Failed: {response.text}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 2: Get account plan
    print(f"\n2. Testing GET /accounts/{TEST_ACCOUNT_ID}/plan")
    try:
        response = requests.get(f"{BASE_URL}/accounts/{TEST_ACCOUNT_ID}/plan")
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            plan = response.json()
            print("✅ Account plan retrieved successfully")
            print(f"Current tier: {plan.get('tier', 'N/A')}")
        elif response.status_code == 404:
            print("⚠️ Account not found (expected for test)")
        else:
            print(f"❌ Failed: {response.text}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 3: Get account usage
    print(f"\n3. Testing GET /accounts/{TEST_ACCOUNT_ID}/usage")
    try:
        response = requests.get(f"{BASE_URL}/accounts/{TEST_ACCOUNT_ID}/usage")
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            usage = response.json()
            print("✅ Account usage retrieved successfully")
            print(f"Usage: {usage}")
        elif response.status_code == 404:
            print("⚠️ Account not found (expected for test)")
        else:
            print(f"❌ Failed: {response.text}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 4: Upgrade account plan
    print(f"\n4. Testing POST /accounts/{TEST_ACCOUNT_ID}/upgrade")
    try:
        upgrade_data = {"tier": "professional"}
        response = requests.post(
            f"{BASE_URL}/accounts/{TEST_ACCOUNT_ID}/upgrade",
            json=upgrade_data,
            headers={"Content-Type": "application/json"}
        )
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            result = response.json()
            print("✅ Account plan upgraded successfully")
            print(f"Result: {result}")
        elif response.status_code == 404:
            print("⚠️ Account not found (expected for test)")
        else:
            print(f"❌ Failed: {response.text}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    print("\n" + "=" * 50)
    print("✅ Plan endpoints test completed!")

if __name__ == "__main__":
    test_plan_endpoints() 