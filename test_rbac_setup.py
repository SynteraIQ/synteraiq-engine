#!/usr/bin/env python3
"""Test RBAC setup"""

import requests
import json
import time

BASE_URL = "http://localhost:8000"

# First signup
email = f"rbac_test_{int(time.time())}@example.com"
signup_data = {
    "email": email,
    "password": "TestPass123!",
    "first_name": "RBAC",
    "last_name": "Test"
}

print("1. Signing up...")
signup_response = requests.post(
    f"{BASE_URL}/api/v1/core/accounts/public/signup",
    json=signup_data
)

if signup_response.status_code != 200:
    print(f"Signup failed: {signup_response.text}")
    exit(1)

access_token = signup_response.json()["data"]["tokens"]["access"]
print("✓ Signup successful")

# Now setup with RBAC
setup_data = {
    "company_name": "RBAC Test Company",
    "slug": "rbac-test",
    "is_admin": True
}

headers = {"Authorization": f"Bearer {access_token}"}

print("\n2. Setting up account with RBAC...")
setup_response = requests.post(
    f"{BASE_URL}/api/v1/core/accounts/setup",
    json=setup_data,
    headers=headers
)

print(f"Setup status: {setup_response.status_code}")
if setup_response.status_code != 200:
    print(f"Setup error: {setup_response.text[:500]}")
    exit(1)

data = setup_response.json()
print(f"\n✓ Setup successful!")
print(f"\nRBAC Summary:")
if "rbac_summary" in data:
    rbac = data["rbac_summary"]
    print(f"  - Permissions created: {rbac.get('permissions_created', 0)}")
    print(f"  - Roles created: {rbac.get('roles_created', 0)}")
    print(f"  - Admin role assigned: {rbac.get('admin_role_assigned', False)}")
else:
    print("  No RBAC summary in response")

if "admin_info" in data:
    admin = data["admin_info"]
    print(f"\nAdmin Info:")
    print(f"  - Admin assigned: {admin.get('admin_assigned', False)}")
    print(f"  - Admin user ID: {admin.get('admin_user_id', 'N/A')}")
    print(f"  - Admin role ID: {admin.get('admin_role_id', 'N/A')}")