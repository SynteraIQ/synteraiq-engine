#!/usr/bin/env python3
"""Test the Account API endpoints."""

import requests
import json

BASE_URL = "http://localhost:8000"

# Test data
account_data = {
    "name": "Acme Corporation",
    "slug": "acme-corp",
    "display_name": "ACME Corp",
    "account_type": "enterprise",
    "description": "Test enterprise account"
}

print("Testing Account API...")

# 1. Create an account
print("\n1. Creating account...")
response = requests.post(f"{BASE_URL}/api/v1/core/accounts/", json=account_data)
print(f"Status: {response.status_code}")
if response.status_code == 201:
    account = response.json()
    print(f"Created account: {json.dumps(account, indent=2)}")
    account_id = account["id"]
else:
    print(f"Error: {response.text}")
    exit(1)

# 2. Get the account
print(f"\n2. Getting account {account_id}...")
response = requests.get(f"{BASE_URL}/api/v1/core/accounts/{account_id}")
print(f"Status: {response.status_code}")
print(f"Response: {json.dumps(response.json(), indent=2)}")

# 3. List accounts
print("\n3. Listing accounts...")
response = requests.get(f"{BASE_URL}/api/v1/core/accounts/")
print(f"Status: {response.status_code}")
print(f"Response: {json.dumps(response.json(), indent=2)}")

# 4. Update account
print(f"\n4. Updating account {account_id}...")
update_data = {"display_name": "ACME Corporation Inc."}
response = requests.patch(f"{BASE_URL}/api/v1/core/accounts/{account_id}", json=update_data)
print(f"Status: {response.status_code}")
print(f"Response: {json.dumps(response.json(), indent=2)}")

print("\nAll tests completed!")