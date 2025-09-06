#!/usr/bin/env python3
"""Test the endpoint directly"""

import requests
import json
import time

# Test data
test_data = {
    "email": f"endpointtest{int(time.time())}@example.com",
    "password": "TestPass123!",
    "first_name": "Endpoint",
    "last_name": "Test"
}

print("Testing endpoint with data:", test_data)

# Make request
response = requests.post(
    "http://localhost:8000/api/v1/core/accounts/public/signup-min",
    json=test_data,
    headers={"Content-Type": "application/json"}
)

print(f"\nStatus Code: {response.status_code}")
print(f"Response Headers: {dict(response.headers)}")
print(f"Response Text: {response.text}")

if response.status_code == 200:
    try:
        data = response.json()
        print("\nParsed JSON:")
        print(json.dumps(data, indent=2))
    except:
        print("Could not parse JSON response")