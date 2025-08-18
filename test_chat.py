#!/usr/bin/env python3
"""
Simple test script for chat API integration.

Run this after starting the backend server:
1. task dev (start backend)
2. python test_chat.py
"""

import requests
import json

# Configuration
BASE_URL = "http://localhost:8000/api/v1"

# Test credentials
TEST_EMAIL = "test@example.com"
TEST_PASSWORD = "Test@123"


def get_auth_token():
    """Get authentication token."""
    print("🔐 Getting auth token...")
    response = requests.post(
        f"{BASE_URL}/auth/login",
        json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
    )
    
    if response.status_code == 200:
        data = response.json()
        token = data.get("access_token")
        print("✅ Auth successful")
        return token
    else:
        print(f"❌ Auth failed: {response.status_code}")
        print(response.text)
        return None


def test_chat_message(token, message="Hello, can you help me?", agent_type="general"):
    """Test sending a chat message."""
    print(f"\n💬 Sending message: '{message}' to {agent_type} agent")
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "message": message,
        "agent_type": agent_type,
        "context": {
            "test": True
        }
    }
    
    response = requests.post(
        f"{BASE_URL}/chat/message",
        headers=headers,
        json=payload
    )
    
    if response.status_code == 200:
        data = response.json()
        print("✅ Chat response received:")
        print(f"   Response: {data['response']['text'][:200]}...")
        print(f"   Agent: {data['response'].get('agent', 'unknown')}")
        return True
    else:
        print(f"❌ Chat failed: {response.status_code}")
        print(response.text)
        return False


def test_list_agents(token):
    """Test listing available agents."""
    print("\n📋 Getting available agents...")
    
    headers = {
        "Authorization": f"Bearer {token}"
    }
    
    response = requests.get(
        f"{BASE_URL}/chat/agents",
        headers=headers
    )
    
    if response.status_code == 200:
        data = response.json()
        print("✅ Available agents:")
        for agent in data.get("agents", []):
            print(f"   - {agent['name']} ({agent['id']}): {agent['description']}")
        return True
    else:
        print(f"❌ Failed to get agents: {response.status_code}")
        return False


def main():
    """Run chat API tests."""
    print("🚀 Testing Chat API Integration")
    print("=" * 50)
    
    # Get auth token
    token = get_auth_token()
    if not token:
        print("\n❌ Cannot proceed without authentication")
        return
    
    # Test listing agents
    test_list_agents(token)
    
    # Test different agent types
    test_cases = [
        ("Hello, what can you help me with?", "general"),
        ("Help me create a CapEx proposal for new servers", "capex"),
        ("I need to upload AOP budget data for FY2025", "aop"),
    ]
    
    for message, agent in test_cases:
        test_chat_message(token, message, agent)
    
    print("\n" + "=" * 50)
    print("✅ Chat API tests completed!")


if __name__ == "__main__":
    main()