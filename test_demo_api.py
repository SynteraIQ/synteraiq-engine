#!/usr/bin/env python3
"""
Demo API Testing Script

This script tests the Synteraiq Engine API endpoints with the demo data.
It demonstrates various API capabilities including authentication, CRUD operations,
and AI assistant interactions.
"""

import json
import sys
from datetime import datetime
from decimal import Decimal

import requests
from requests.exceptions import ConnectionError, RequestException

# API Base URL
BASE_URL = "http://localhost:5001"

# Demo credentials
DEMO_USERS = {
    "admin": {"email": "admin@demo.com", "password": "demo123"},
    "manager": {"email": "manager@demo.com", "password": "demo123"},
    "director": {"email": "director@demo.com", "password": "demo123"},
    "viewer": {"email": "viewer@demo.com", "password": "demo123"},
}


class APITester:
    def __init__(self):
        self.session = requests.Session()
        self.token = None
        self.current_user = None

    def test_health(self):
        """Test health endpoint."""
        print("\n🏥 Testing Health Endpoint...")
        try:
            response = self.session.get(f"{BASE_URL}/health")
            if response.status_code == 200:
                print("✅ Health check passed:", response.json())
            else:
                print(f"❌ Health check failed: {response.status_code}")
        except ConnectionError:
            print("❌ Cannot connect to API. Is the server running on port 5001?")
            sys.exit(1)

    def test_login(self, user_type="admin"):
        """Test login endpoint."""
        print(f"\n🔐 Testing Login for {user_type}...")
        user = DEMO_USERS[user_type]
        
        response = self.session.post(
            f"{BASE_URL}/auth/login",
            json={"email": user["email"], "password": user["password"]}
        )
        
        if response.status_code == 200:
            data = response.json()
            self.token = data.get("access_token")
            self.current_user = data.get("user")
            self.session.headers.update({"Authorization": f"Bearer {self.token}"})
            print(f"✅ Login successful for {user['email']}")
            print(f"   User: {self.current_user['first_name']} {self.current_user['last_name']}")
            print(f"   Account: {data.get('account', {}).get('name', 'N/A')}")
            return True
        else:
            print(f"❌ Login failed: {response.status_code} - {response.text}")
            return False

    def test_accounts(self):
        """Test accounts endpoints."""
        print("\n🏢 Testing Accounts Endpoints...")
        
        # Get current account
        response = self.session.get(f"{BASE_URL}/accounts/current")
        if response.status_code == 200:
            account = response.json()
            print(f"✅ Current account: {account['name']} (ID: {account['id']})")
            return account
        else:
            print(f"❌ Failed to get current account: {response.status_code}")
            return None

    def test_organizations(self, account_id):
        """Test organizations endpoints."""
        print("\n🏛️ Testing Organizations Endpoints...")
        
        # List organizations
        response = self.session.get(f"{BASE_URL}/accounts/{account_id}/organizations")
        if response.status_code == 200:
            orgs = response.json()
            print(f"✅ Found {len(orgs)} organization(s)")
            for org in orgs:
                print(f"   - {org['name']} (ID: {org['id']})")
            return orgs
        else:
            print(f"❌ Failed to list organizations: {response.status_code}")
            return []

    def test_assistants(self):
        """Test assistants endpoints."""
        print("\n🤖 Testing Assistants Endpoints...")
        
        # List assistants
        response = self.session.get(f"{BASE_URL}/assistants")
        if response.status_code == 200:
            assistants = response.json()
            print(f"✅ Found {len(assistants)} assistant(s)")
            for assistant in assistants:
                print(f"   - {assistant['name']} ({assistant['type']}) - {assistant['description']}")
            return assistants
        else:
            print(f"❌ Failed to list assistants: {response.status_code}")
            return []

    def test_capex_proposals(self):
        """Test CapEx proposals endpoints."""
        print("\n💰 Testing CapEx Proposals Endpoints...")
        
        # List proposals
        response = self.session.get(f"{BASE_URL}/assistants/capex/proposals")
        if response.status_code == 200:
            proposals = response.json()
            print(f"✅ Found {len(proposals)} proposal(s)")
            for proposal in proposals[:3]:  # Show first 3
                print(f"   - {proposal['proposal_number']}: {proposal['title']}")
                print(f"     Amount: ${proposal['requested_amount']:,.2f} - Status: {proposal['status']}")
            return proposals
        else:
            print(f"❌ Failed to list proposals: {response.status_code}")
            return []

    def test_create_proposal(self):
        """Test creating a new CapEx proposal."""
        print("\n📝 Testing Create CapEx Proposal...")
        
        new_proposal = {
            "title": "API Test Proposal",
            "description": "Test proposal created via API",
            "justification": "Testing API functionality",
            "requested_amount": 50000.00,
            "risk_level": "LOW",
            "estimated_roi": 15.5,
            "payback_period_months": 12,
            "start_date": datetime.utcnow().isoformat(),
            "end_date": datetime.utcnow().isoformat(),
        }
        
        response = self.session.post(
            f"{BASE_URL}/assistants/capex/proposals",
            json=new_proposal
        )
        
        if response.status_code in [200, 201]:
            proposal = response.json()
            print(f"✅ Created proposal: {proposal.get('proposal_number', 'N/A')}")
            return proposal
        else:
            print(f"❌ Failed to create proposal: {response.status_code} - {response.text}")
            return None

    def test_agents(self):
        """Test agent endpoints."""
        print("\n🤖 Testing Agent Endpoints...")
        
        # List available agents
        response = self.session.get(f"{BASE_URL}/agents")
        if response.status_code == 200:
            agents = response.json()
            print(f"✅ Found {len(agents)} agent(s)")
            for agent in agents:
                print(f"   - {agent['name']} ({agent['type']}) - {agent['description']}")
            return agents
        else:
            print(f"❌ Failed to list agents: {response.status_code}")
            return []

    def test_agent_execution(self):
        """Test agent execution with sample data."""
        print("\n⚡ Testing Agent Execution...")
        
        # Test cost estimator agent
        test_data = {
            "agent_type": "cost_estimator",
            "input_data": {
                "description": "Cloud migration project involving AWS services",
                "scope": "Migrate 50 servers to AWS EC2 instances"
            }
        }
        
        response = self.session.post(
            f"{BASE_URL}/agents/execute",
            json=test_data
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Agent execution successful")
            print(f"   Estimated cost: ${result.get('output', {}).get('estimated_cost', 'N/A'):,.2f}")
            return result
        else:
            print(f"❌ Failed to execute agent: {response.status_code}")
            return None

    def test_oauth_providers(self):
        """Test OAuth provider endpoints."""
        print("\n🔑 Testing OAuth Providers...")
        
        providers = ["google", "microsoft"]
        for provider in providers:
            # Note: We can't fully test OAuth without actual provider setup
            # Just check if the endpoints exist
            response = self.session.get(f"{BASE_URL}/oauth/{provider}")
            if response.status_code in [302, 307]:  # Redirect expected
                print(f"✅ OAuth {provider} endpoint available")
            else:
                print(f"❓ OAuth {provider} endpoint status: {response.status_code}")

    def test_temporal_workflows(self):
        """Test Temporal workflow endpoints."""
        print("\n⚙️ Testing Temporal Workflows...")
        
        # Check workflow status endpoint
        response = self.session.get(f"{BASE_URL}/temporal/workflows")
        if response.status_code == 200:
            workflows = response.json()
            print(f"✅ Temporal integration active")
            print(f"   Active workflows: {len(workflows)}")
        else:
            print(f"❓ Temporal endpoint status: {response.status_code}")

    def test_smart_upload(self):
        """Test smart upload capabilities."""
        print("\n📤 Testing Smart Upload...")
        
        # Test file analysis (without actual file)
        test_metadata = {
            "filename": "test_aop_data.xlsx",
            "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "schema_type": "aop_plan"
        }
        
        response = self.session.post(
            f"{BASE_URL}/smart-upload/analyze",
            json=test_metadata
        )
        
        if response.status_code == 200:
            print("✅ Smart upload analysis endpoint available")
        else:
            print(f"❓ Smart upload status: {response.status_code}")

    def run_all_tests(self):
        """Run all API tests."""
        print("=" * 60)
        print("🚀 SYNTERAIQ ENGINE API DEMO TEST")
        print("=" * 60)
        
        # Test health
        self.test_health()
        
        # Test authentication
        if not self.test_login("admin"):
            print("\n❌ Login failed. Cannot continue tests.")
            return
        
        # Test account management
        account = self.test_accounts()
        if account:
            self.test_organizations(account["id"])
        
        # Test assistants
        self.test_assistants()
        
        # Test CapEx functionality
        self.test_capex_proposals()
        self.test_create_proposal()
        
        # Test agents
        self.test_agents()
        self.test_agent_execution()
        
        # Test integrations
        self.test_oauth_providers()
        self.test_temporal_workflows()
        self.test_smart_upload()
        
        # Test with different user roles
        print("\n" + "=" * 60)
        print("🔄 Testing Different User Roles")
        print("=" * 60)
        
        for user_type in ["manager", "director", "viewer"]:
            if self.test_login(user_type):
                proposals = self.test_capex_proposals()
                if user_type == "viewer":
                    # Test that viewer cannot create
                    print("\n🔒 Testing Viewer Restrictions...")
                    response = self.test_create_proposal()
                    if response is None:
                        print("✅ Viewer correctly restricted from creating proposals")
        
        print("\n" + "=" * 60)
        print("✅ API DEMO TEST COMPLETE!")
        print("=" * 60)


def main():
    """Main function to run API tests."""
    tester = APITester()
    
    try:
        tester.run_all_tests()
    except KeyboardInterrupt:
        print("\n\n⚠️ Test interrupted by user")
    except Exception as e:
        print(f"\n\n❌ Test error: {str(e)}")


if __name__ == "__main__":
    main()