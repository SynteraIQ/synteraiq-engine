#!/usr/bin/env python3
"""
Test script for CapEx API endpoints
"""

import json
import requests
from uuid import uuid4
from datetime import datetime
import jwt

# Configuration
BASE_URL = "http://localhost:8000/api/v1"
SECRET_KEY = "your-secret-key-min-32-chars-change-in-production"  # From token service

# Demo account and user IDs (actual from database)
ACCOUNT_ID = "be72895d-8aed-4240-a6f7-b459a48c496d"  # demo-account
USER_ID = "f57cad2e-2476-4cb5-9c23-cf25abee2f8c"  # test@example.com user from database


def create_token():
    """Create a test JWT token"""
    payload = {
        "sub": USER_ID,
        "user_id": USER_ID,
        "account_id": ACCOUNT_ID,
        "email": "admin@demo.com",
        "exp": datetime.utcnow().timestamp() + 3600  # 1 hour
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm="HS256")
    print(f"✅ Created auth token")
    return token


def test_capex_endpoints(token):
    """Test CapEx CRUD operations"""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    print("\n" + "="*60)
    print("Testing CapEx API Endpoints")
    print("="*60)
    
    # 1. Test Dashboard (GET /dashboard)
    print("\n1. Testing Dashboard Endpoint...")
    response = requests.get(f"{BASE_URL}/finance/capex/proposals/dashboard", headers=headers)
    if response.status_code == 200:
        data = response.json()
        print(f"   ✅ Dashboard retrieved")
        print(f"   - Base Currency: {data.get('base_currency')}")
        print(f"   - Total Proposals: {data.get('total_proposals')}")
    else:
        print(f"   ❌ Failed: {response.status_code} - {response.text[:100]}")
    
    # 2. Create a CapEx Proposal (POST /)
    print("\n2. Creating CapEx Proposal...")
    proposal_data = {
        "name": "New Server Infrastructure",
        "description": "Purchase of new servers for data center expansion",
        "justification": "Current capacity at 95%, need to expand",
        "payback_roi": "Expected ROI in 18 months",
        "category": "unbudgeted",
        "budget_requested_in_currency": 150000.00,
        "priority": "high",
        "cost_breakdown": {
            "capex": {
                "FY24": 100000,
                "FY25": 50000
            }
        }
    }
    
    response = requests.post(f"{BASE_URL}/finance/capex/proposals/", headers=headers, json=proposal_data)
    if response.status_code == 201:
        proposal = response.json()
        proposal_id = proposal['id']
        proposal_no = proposal['proposal_no']
        print(f"   ✅ Proposal created: {proposal_no}")
        print(f"   - ID: {proposal_id}")
        print(f"   - Status: {proposal['status']}")
        print(f"   - Base Currency: {proposal['base_currency']}")
        print(f"   - Budget in Base: {proposal['budget_requested_in_base']}")
    else:
        print(f"   ❌ Failed: {response.status_code} - {response.text[:200]}")
        return
    
    # 3. Get Single Proposal (GET /{id})
    print(f"\n3. Getting Proposal {proposal_no}...")
    response = requests.get(f"{BASE_URL}/finance/capex/proposals/{proposal_id}", headers=headers)
    if response.status_code == 200:
        data = response.json()
        print(f"   ✅ Proposal retrieved")
        print(f"   - Name: {data['name']}")
        print(f"   - Status: {data['status']}")
        print(f"   - Is Editable: {data['is_editable']}")
    else:
        print(f"   ❌ Failed: {response.status_code}")
    
    # 4. Update Proposal (PATCH /{id})
    print(f"\n4. Updating Proposal {proposal_no}...")
    update_data = {
        "priority": "critical",
        "description": "URGENT: Purchase of new servers for data center expansion"
    }
    response = requests.patch(f"{BASE_URL}/finance/capex/proposals/{proposal_id}", headers=headers, json=update_data)
    if response.status_code == 200:
        data = response.json()
        print(f"   ✅ Proposal updated")
        print(f"   - Priority: {data['priority']}")
        print(f"   - Description: {data['description'][:50]}...")
    else:
        print(f"   ❌ Failed: {response.status_code}")
    
    # 5. List Proposals (GET /)
    print("\n5. Listing Proposals...")
    response = requests.get(f"{BASE_URL}/finance/capex/proposals/", headers=headers)
    if response.status_code == 200:
        data = response.json()
        print(f"   ✅ List retrieved")
        print(f"   - Total: {data['total']}")
        print(f"   - Base Currency: {data['base_currency']}")
        print(f"   - Total Budget Requested: {data['total_budget_requested']}")
        if data['proposals']:
            print(f"   - First Proposal: {data['proposals'][0]['name']}")
    else:
        print(f"   ❌ Failed: {response.status_code}")
    
    # 6. Submit Proposal (POST /{id}/submit)
    print(f"\n6. Submitting Proposal {proposal_no}...")
    submit_data = {
        "notes": "Submitting for urgent approval"
    }
    response = requests.post(f"{BASE_URL}/finance/capex/proposals/{proposal_id}/submit", headers=headers, json=submit_data)
    if response.status_code == 200:
        data = response.json()
        print(f"   ✅ Proposal submitted")
        print(f"   - Status: {data['status']}")
        print(f"   - Submitted By: {data['submitted_by']}")
        print(f"   - Is Editable: {data['is_editable']}")
    else:
        print(f"   ❌ Failed: {response.status_code} - {response.text[:200]}")
    
    # 7. Try to update after submit (should fail)
    print(f"\n7. Testing Edit Restriction (should fail)...")
    response = requests.patch(f"{BASE_URL}/finance/capex/proposals/{proposal_id}", headers=headers, json={"priority": "low"})
    if response.status_code == 400:
        print(f"   ✅ Edit correctly blocked for non-DRAFT status")
    else:
        print(f"   ❌ Unexpected response: {response.status_code}")
    
    # 8. Get by Proposal Number
    print(f"\n8. Getting by Proposal Number {proposal_no}...")
    response = requests.get(f"{BASE_URL}/finance/capex/proposals/by-number/{proposal_no}", headers=headers)
    if response.status_code == 200:
        data = response.json()
        print(f"   ✅ Proposal retrieved by number")
        print(f"   - ID: {data['id']}")
        print(f"   - Name: {data['name']}")
    else:
        print(f"   ❌ Failed: {response.status_code}")
    
    # 9. Validate Budget
    print(f"\n9. Validating Budget for {proposal_no}...")
    response = requests.post(f"{BASE_URL}/finance/capex/proposals/{proposal_id}/validate-budget", headers=headers)
    if response.status_code == 200:
        data = response.json()
        print(f"   ✅ Budget validation completed")
        print(f"   - Is Budgeted: {data['is_budgeted']}")
        print(f"   - Validation Note: {data['validation_note']}")
    else:
        print(f"   ❌ Failed: {response.status_code}")
    
    print("\n" + "="*60)
    print("✅ All CapEx API Tests Completed!")
    print("="*60)
    
    return proposal_id


if __name__ == "__main__":
    # Create auth token
    token = create_token()
    
    # Test endpoints
    proposal_id = test_capex_endpoints(token)
    
    print("\n📋 Summary for Frontend Developer:")
    print("-" * 40)
    print("API Base URL: http://localhost:8000/api/v1")
    print("Auth Header: Authorization: Bearer <token>")
    print("\nKey Endpoints:")
    print("  - POST   /finance/capex/proposals/           - Create")
    print("  - GET    /finance/capex/proposals/           - List")
    print("  - GET    /finance/capex/proposals/dashboard  - Dashboard")
    print("  - GET    /finance/capex/proposals/{id}       - Get One")
    print("  - PATCH  /finance/capex/proposals/{id}       - Update (DRAFT only)")
    print("  - POST   /finance/capex/proposals/{id}/submit - Submit")
    print("\nDocs: http://localhost:8000/docs")