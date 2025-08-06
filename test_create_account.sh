#!/bin/bash

echo "Testing Account Creation..."

# Create account
response=$(curl -s -X POST http://localhost:8000/api/v1/core/accounts/ \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Acme Corporation",
    "slug": "acme-corp",
    "display_name": "ACME Corp"
  }')

echo "Response: $response"

# Parse account ID if successful
if echo "$response" | grep -q '"id"'; then
  account_id=$(echo "$response" | jq -r '.id')
  echo "Created account with ID: $account_id"
  
  # Get the account
  echo -e "\nGetting account details..."
  curl -s -X GET "http://localhost:8000/api/v1/core/accounts/$account_id" | jq
  
  # List accounts
  echo -e "\nListing all accounts..."
  curl -s -X GET "http://localhost:8000/api/v1/core/accounts/" | jq
else
  echo "Failed to create account"
  echo "$response" | jq
fi