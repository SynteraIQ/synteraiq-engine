#!/usr/bin/env python3
"""
Quick test script to verify CapEx endpoints are working.
Run this before using Postman to ensure everything is set up correctly.
"""

import requests
import json
from datetime import datetime
import sys

BASE_URL = "http://localhost:8000/api/v1"

def test_health():
    """Test if server is running."""
    try:
        response = requests.get(f"{BASE_URL.replace('/api/v1', '')}/health")
        if response.status_code == 200:
            print("✅ Server is running")
            return True
        else:
            print(f"❌ Server returned status {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print("❌ Cannot connect to server. Please start it with: task dev")
        return False

def get_test_token():
    """Get test token for test@example.com."""
    try:
        response = requests.get(f"{BASE_URL}/auth/test-token")
        if response.status_code == 200:
            data = response.json()
            print("✅ Got test token")
            return data.get("access_token"), data.get("account_id"), data.get("user_id")
        else:
            print(f"❌ Failed to get token: {response.text}")
            return None, None, None
    except Exception as e:
        print(f"❌ Error getting token: {e}")
        return None, None, None

def test_proposal_with_custom_number(token):
    """Test creating proposal with custom number."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    custom_no = f"CPX-2024-01-{datetime.now().strftime('%H%M%S')}"
    
    payload = {
        "proposal_no": custom_no,
        "name": "Test Proposal with Custom Number",
        "description": "Testing custom proposal number feature",
        "category": "UNBUDGETED",
        "budget_requested": 50000,
        "priority": "high"
    }
    
    try:
        response = requests.post(
            f"{BASE_URL}/capex/proposals",
            headers=headers,
            json=payload
        )
        
        if response.status_code == 201:
            data = response.json()
            if data.get("proposal_no") == custom_no:
                print(f"✅ Created proposal with custom number: {custom_no}")
                return data.get("id")
            else:
                print(f"❌ Proposal number mismatch: expected {custom_no}, got {data.get('proposal_no')}")
                return None
        else:
            print(f"❌ Failed to create proposal: {response.text}")
            return None
    except Exception as e:
        print(f"❌ Error creating proposal: {e}")
        return None

def test_proposal_auto_number(token):
    """Test creating proposal with auto-generated number."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "name": "Test Proposal with Auto Number",
        "description": "Testing auto-generated proposal number",
        "category": "BUDGETED",
        "budget_requested": 25000,
        "priority": "medium"
    }
    
    try:
        response = requests.post(
            f"{BASE_URL}/capex/proposals",
            headers=headers,
            json=payload
        )
        
        if response.status_code == 201:
            data = response.json()
            proposal_no = data.get("proposal_no", "")
            if proposal_no.startswith("CPX-"):
                print(f"✅ Created proposal with auto number: {proposal_no}")
                return data.get("id")
            else:
                print(f"❌ Invalid auto-generated number: {proposal_no}")
                return None
        else:
            print(f"❌ Failed to create proposal: {response.text}")
            return None
    except Exception as e:
        print(f"❌ Error creating proposal: {e}")
        return None

def test_multi_currency(token):
    """Test multi-currency support."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "name": "Multi-Currency Test Proposal",
        "description": "Testing EUR to base currency conversion",
        "category": "UNBUDGETED",
        "currency": "EUR",
        "budget_requested": 10000,
        "exchange_rate": 0.92,  # EUR to USD
        "priority": "low"
    }
    
    try:
        response = requests.post(
            f"{BASE_URL}/capex/proposals",
            headers=headers,
            json=payload
        )
        
        if response.status_code == 201:
            data = response.json()
            if (data.get("currency") == "EUR" and 
                float(data.get("exchange_rate", 0)) == 0.92 and
                float(data.get("budget_base", 0)) == 9200.0):
                print("✅ Multi-currency conversion working correctly")
                return data.get("id")
            else:
                print(f"❌ Currency conversion issue: {data}")
                return None
        else:
            print(f"❌ Failed to create multi-currency proposal: {response.text}")
            return None
    except Exception as e:
        print(f"❌ Error testing multi-currency: {e}")
        return None

def test_unified_endpoint(token):
    """Test unified endpoint with form data (without files for now)."""
    headers = {
        "Authorization": f"Bearer {token}"
    }
    
    form_data = {
        "name": "Test Unified Endpoint",
        "description": "Testing form data submission",
        "category": "UNBUDGETED",
        "budget_requested": "30000",
        "priority": "medium",
        "currency": "USD",
        "cost_breakdown": json.dumps({"capex": {"FY24": 30000}})
    }
    
    try:
        response = requests.post(
            f"{BASE_URL}/capex/proposals/with-attachments",
            headers=headers,
            data=form_data  # Note: data, not json for form submission
        )
        
        if response.status_code == 201:
            data = response.json()
            print(f"✅ Unified endpoint working: {data.get('proposal_no')}")
            return data.get("id")
        else:
            print(f"❌ Failed with unified endpoint: {response.text}")
            return None
    except Exception as e:
        print(f"❌ Error testing unified endpoint: {e}")
        return None

def test_list_proposals(token):
    """Test listing proposals."""
    headers = {
        "Authorization": f"Bearer {token}"
    }
    
    try:
        response = requests.get(
            f"{BASE_URL}/capex/proposals",
            headers=headers
        )
        
        if response.status_code == 200:
            data = response.json()
            count = len(data.get("proposals", []))
            print(f"✅ List endpoint working: {count} proposals found")
            return True
        else:
            print(f"❌ Failed to list proposals: {response.text}")
            return False
    except Exception as e:
        print(f"❌ Error listing proposals: {e}")
        return False

def main():
    """Run all tests."""
    print("\n🚀 Testing CapEx Proposal Endpoints\n")
    print("=" * 50)
    
    # Test server health
    if not test_health():
        print("\n⚠️  Please start the server first: task dev")
        sys.exit(1)
    
    # Get test token
    token, account_id, user_id = get_test_token()
    if not token:
        print("\n⚠️  Cannot proceed without token")
        sys.exit(1)
    
    print(f"📝 Account ID: {account_id}")
    print(f"👤 User ID: {user_id}")
    print("\n" + "=" * 50)
    
    # Run tests
    print("\n📋 Running Tests:\n")
    
    # Test 1: Custom proposal number
    proposal_id_1 = test_proposal_with_custom_number(token)
    
    # Test 2: Auto-generated number
    proposal_id_2 = test_proposal_auto_number(token)
    
    # Test 3: Multi-currency
    proposal_id_3 = test_multi_currency(token)
    
    # Test 4: Unified endpoint
    proposal_id_4 = test_unified_endpoint(token)
    
    # Test 5: List proposals
    test_list_proposals(token)
    
    print("\n" + "=" * 50)
    print("\n📊 Test Summary:\n")
    
    if all([proposal_id_1, proposal_id_2, proposal_id_3, proposal_id_4]):
        print("✅ All tests passed! You can now use Postman for detailed testing.")
        print("\n📮 Postman Instructions:")
        print("1. Import: postman_collections/capex_proposal_complete.json")
        print("2. Import: postman_collections/capex_environment.json")
        print("3. Run 'Get Test Token' first")
        print("4. Run other tests in sequence")
        print("\n📎 For attachment tests, create some test files:")
        print("   - test_files/sow.pdf")
        print("   - test_files/estimate.xlsx")
        print("   - test_files/technical_specs.pdf")
    else:
        print("❌ Some tests failed. Please check the errors above.")
    
    print("\n" + "=" * 50)

if __name__ == "__main__":
    main()