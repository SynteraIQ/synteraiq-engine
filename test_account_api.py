#!/usr/bin/env python3
"""Test Account API endpoints."""

import requests
import json
import sys

BASE_URL = "http://localhost:8000"

# Test creating an account
print("Testing Account API...")

# 1. Check server health
try:
    response = requests.get(f"{BASE_URL}/health")
    print(f"Health check: {response.status_code} - {response.json()}")
except Exception as e:
    print(f"Server not running: {e}")
    sys.exit(1)

# 2. Create account
account_data = {
    "name": "Acme Corporation",
    "slug": "acme-corp",
    "display_name": "ACME Corp"
}

print(f"\nCreating account with data: {json.dumps(account_data, indent=2)}")

try:
    response = requests.post(
        f"{BASE_URL}/api/v1/core/accounts/",
        json=account_data,
        headers={"Content-Type": "application/json"}
    )
    
    print(f"Status: {response.status_code}")
    print(f"Headers: {dict(response.headers)}")
    
    if response.status_code == 201:
        print(f"Success! Response: {json.dumps(response.json(), indent=2)}")
    else:
        print(f"Error response: {response.text}")
        
except Exception as e:
    print(f"Request error: {e}")

# 3. List accounts
print("\nListing accounts...")
try:
    response = requests.get(f"{BASE_URL}/api/v1/core/accounts/")
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        print(f"Accounts: {json.dumps(response.json(), indent=2)}")
    else:
        print(f"Error: {response.text}")
except Exception as e:
    print(f"Request error: {e}")