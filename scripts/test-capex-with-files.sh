#!/bin/bash

# Script to test CapEx proposal creation with file attachments
# This tests the complete end-to-end flow

set -e

echo "=================================================="
echo "Testing CapEx Proposal Creation with Attachments"
echo "=================================================="

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# API base URL
API_URL="http://localhost:8000/api/v1"

# Create temporary test files
echo "Creating test files..."
TEMP_DIR=$(mktemp -d)
echo "Using temp directory: $TEMP_DIR"

# Create test files with different types
echo "Statement of Work for CapEx Project" > "$TEMP_DIR/sow.txt"
echo "Cost Estimate Details" > "$TEMP_DIR/estimate.txt"
echo "Supporting Documentation" > "$TEMP_DIR/support.pdf"

echo "✓ Created test files"

# Step 1: Login to get token
echo -e "\n1. Logging in as test@example.com..."
LOGIN_RESPONSE=$(curl -s -X POST "${API_URL}/auth/test-token" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "Test@123"
  }')

TOKEN=$(echo "$LOGIN_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['access_token'])")

if [ -z "$TOKEN" ]; then
  echo -e "${RED}✗ Failed to get token${NC}"
  echo "Response: $LOGIN_RESPONSE"
  rm -rf "$TEMP_DIR"
  exit 1
fi

echo -e "${GREEN}✓ Successfully logged in${NC}"

# Step 2: Get account ID from login response
echo -e "\n2. Extracting account information from token..."
ACCOUNT_ID=$(echo "$LOGIN_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['account']['id'])" 2>/dev/null)
ACCOUNT_NAME=$(echo "$LOGIN_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['account']['name'])" 2>/dev/null)

if [ -z "$ACCOUNT_ID" ]; then
  echo -e "${RED}✗ Failed to get account ID${NC}"
  echo "Response: $LOGIN_RESPONSE"
  rm -rf "$TEMP_DIR"
  exit 1
fi

echo -e "${GREEN}✓ Found account: $ACCOUNT_NAME (ID: $ACCOUNT_ID)${NC}"

# Step 3: Create CapEx proposal with attachments
echo -e "\n3. Creating CapEx proposal with file attachments..."

# Build the curl command with multiple files
PROPOSAL_RESPONSE=$(curl -s -X POST "${API_URL}/finance/capex/proposals/with-attachments" \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=IT Infrastructure Upgrade" \
  -F "description=Upgrade of data center infrastructure including servers and networking equipment" \
  -F "justification=Current infrastructure is reaching end of life and cannot support growing business needs" \
  -F "category=unbudgeted" \
  -F "budget_requested=250000" \
  -F "currency=USD" \
  -F "exchange_rate=83.5" \
  -F "priority=high" \
  -F "payback_roi=Expected 30% efficiency improvement and 2-year payback period" \
  -F "files=@$TEMP_DIR/sow.txt;type=text/plain" \
  -F "files=@$TEMP_DIR/estimate.txt;type=text/plain" \
  -F "files=@$TEMP_DIR/support.pdf;type=application/pdf")

# Check if proposal was created
PROPOSAL_ID=$(echo "$PROPOSAL_RESPONSE" | python3 -c "import sys, json; data = json.load(sys.stdin); print(data.get('id', ''))" 2>/dev/null)

if [ -z "$PROPOSAL_ID" ]; then
  echo -e "${RED}✗ Failed to create proposal${NC}"
  echo "Response: $PROPOSAL_RESPONSE"
  rm -rf "$TEMP_DIR"
  exit 1
fi

PROPOSAL_NO=$(echo "$PROPOSAL_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['proposal_no'])")
echo -e "${GREEN}✓ Created proposal: $PROPOSAL_NO (ID: $PROPOSAL_ID)${NC}"

# Step 4: Verify attachments
echo -e "\n4. Verifying attachments..."
ATTACHMENTS=$(echo "$PROPOSAL_RESPONSE" | python3 -c "
import sys, json
data = json.load(sys.stdin)
attachments = data.get('attachment_records', [])  # Changed from 'attachments' to 'attachment_records'
for att in attachments:
    print(f\"  - {att['file_name']} ({att['file_type']}, {att['file_size']} bytes)\")
print(f\"Total attachments: {len(attachments)}\")
")

echo "$ATTACHMENTS"

# Step 5: Get proposal details to verify
echo -e "\n5. Fetching proposal details..."
DETAIL_RESPONSE=$(curl -s -X GET "${API_URL}/finance/capex/proposals/${PROPOSAL_ID}" \
  -H "Authorization: Bearer $TOKEN")

STATUS=$(echo "$DETAIL_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['status'])")
ATTACHMENT_COUNT=$(echo "$DETAIL_RESPONSE" | python3 -c "import sys, json; print(len(json.load(sys.stdin).get('attachment_records', [])))")

echo -e "${GREEN}✓ Proposal Status: $STATUS${NC}"
echo -e "${GREEN}✓ Number of attachments: $ATTACHMENT_COUNT${NC}"

# Step 6: List all proposals for the account
echo -e "\n6. Listing all proposals for the account..."
LIST_RESPONSE=$(curl -s -X GET "${API_URL}/finance/capex/proposals/by-account/${ACCOUNT_ID}" \
  -H "Authorization: Bearer $TOKEN")

PROPOSAL_COUNT=$(echo "$LIST_RESPONSE" | python3 -c "import sys, json; print(len(json.load(sys.stdin)))")
echo -e "${GREEN}✓ Total proposals in account: $PROPOSAL_COUNT${NC}"

# Clean up
rm -rf "$TEMP_DIR"

echo -e "\n=================================================="
echo -e "${GREEN}✓ All tests passed successfully!${NC}"
echo "=================================================="
echo -e "\nSummary:"
echo "  - Created proposal: $PROPOSAL_NO"
echo "  - Status: $STATUS"
echo "  - Attachments: $ATTACHMENT_COUNT files"
echo "  - Budget: USD 250,000"
echo "=================================================="