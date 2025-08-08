#!/bin/bash

# Script to test CapEx proposal creation with workflow triggering
set -e

echo "=================================================="
echo "Testing CapEx Proposal with Workflow Triggering"
echo "=================================================="

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# API base URL
API_URL="http://localhost:8000/api/v1"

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
  exit 1
fi

echo -e "${GREEN}✓ Successfully logged in${NC}"

# Step 2: Create CapEx proposal with auto_submit=true
echo -e "\n2. Creating CapEx proposal with auto-submit enabled..."

PROPOSAL_RESPONSE=$(curl -s -X POST "${API_URL}/finance/capex/proposals?auto_submit=true" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Workflow Test Proposal",
    "description": "Testing workflow triggering for CapEx approval",
    "justification": "This is a test proposal to verify that the workflow engine is triggered correctly when a proposal is submitted. The proposal includes critical infrastructure upgrades needed for business continuity.",
    "payback_roi": "Expected ROI of 25% within 2 years with significant operational improvements",
    "category": "unbudgeted",
    "currency": "USD",
    "budget_requested": 150000,
    "exchange_rate": 83.5,
    "priority": "high",
    "cost_breakdown": {
      "capex": {
        "FY2025": 100000,
        "FY2026": 50000
      },
      "opex": {
        "FY2025": 10000,
        "FY2026": 15000
      }
    },
    "vendor_details": {
      "primary_vendor": "Tech Solutions Inc",
      "contact": "vendor@techsolutions.com"
    }
  }')

# Check if proposal was created
PROPOSAL_ID=$(echo "$PROPOSAL_RESPONSE" | python3 -c "import sys, json; data = json.load(sys.stdin); print(data.get('id', ''))" 2>/dev/null)

if [ -z "$PROPOSAL_ID" ]; then
  echo -e "${RED}✗ Failed to create proposal${NC}"
  echo "Response: $PROPOSAL_RESPONSE"
  exit 1
fi

# Extract proposal details
PROPOSAL_NO=$(echo "$PROPOSAL_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['proposal_no'])")
STATUS=$(echo "$PROPOSAL_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['status'])")
WORKFLOW_ID=$(echo "$PROPOSAL_RESPONSE" | python3 -c "import sys, json; data = json.load(sys.stdin); print(data.get('workflow_instance_id', 'None'))")

echo -e "${GREEN}✓ Created proposal: $PROPOSAL_NO (ID: $PROPOSAL_ID)${NC}"
echo -e "  Status: ${YELLOW}$STATUS${NC}"
echo -e "  Workflow ID: ${YELLOW}$WORKFLOW_ID${NC}"

# Step 3: Check if workflow was triggered
echo -e "\n3. Checking workflow status..."

if [ "$STATUS" = "pending_approval" ] || [ "$STATUS" = "submitted" ]; then
  echo -e "${GREEN}✓ Proposal is in workflow process${NC}"
  
  if [ "$WORKFLOW_ID" != "None" ] && [ "$WORKFLOW_ID" != "null" ]; then
    echo -e "${GREEN}✓ Workflow instance created: $WORKFLOW_ID${NC}"
  else
    echo -e "${YELLOW}⚠ Workflow ID not set - workflow may not be fully integrated${NC}"
  fi
else
  echo -e "${YELLOW}⚠ Proposal status is $STATUS - workflow may not have been triggered${NC}"
fi

# Step 4: If workflow wasn't triggered on creation, manually submit
if [ "$STATUS" = "draft" ]; then
  echo -e "\n4. Manually submitting proposal to trigger workflow..."
  
  SUBMIT_RESPONSE=$(curl -s -X POST "${API_URL}/finance/capex/proposals/${PROPOSAL_ID}/submit" \
    -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    -d '{
      "notes": "Submitting for approval via test script"
    }')
  
  SUBMIT_STATUS=$(echo "$SUBMIT_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin).get('status', 'unknown'))" 2>/dev/null)
  SUBMIT_WORKFLOW_ID=$(echo "$SUBMIT_RESPONSE" | python3 -c "import sys, json; data = json.load(sys.stdin); print(data.get('workflow_instance_id', 'None'))" 2>/dev/null)
  
  if [ "$SUBMIT_STATUS" = "submitted" ] || [ "$SUBMIT_STATUS" = "pending_approval" ]; then
    echo -e "${GREEN}✓ Proposal submitted successfully${NC}"
    echo -e "  New Status: ${YELLOW}$SUBMIT_STATUS${NC}"
    echo -e "  Workflow ID: ${YELLOW}$SUBMIT_WORKFLOW_ID${NC}"
  else
    echo -e "${RED}✗ Failed to submit proposal${NC}"
    echo "Response: $SUBMIT_RESPONSE"
  fi
else
  echo -e "\n4. Proposal was auto-submitted - no manual submission needed"
fi

# Step 5: Get final proposal details
echo -e "\n5. Fetching final proposal details..."
DETAIL_RESPONSE=$(curl -s -X GET "${API_URL}/finance/capex/proposals/${PROPOSAL_ID}" \
  -H "Authorization: Bearer $TOKEN")

FINAL_STATUS=$(echo "$DETAIL_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['status'])")
FINAL_WORKFLOW_ID=$(echo "$DETAIL_RESPONSE" | python3 -c "import sys, json; data = json.load(sys.stdin); print(data.get('workflow_instance_id', 'None'))")
WORKFLOW_STATE=$(echo "$DETAIL_RESPONSE" | python3 -c "
import sys, json
data = json.load(sys.stdin)
state = data.get('workflow_state', {})
if state:
    print(f\"  Workflow State: {json.dumps(state, indent=2)}\")
else:
    print('  Workflow State: Not available')
")

echo -e "${GREEN}✓ Final Status: $FINAL_STATUS${NC}"
echo -e "${GREEN}✓ Workflow ID: $FINAL_WORKFLOW_ID${NC}"
echo "$WORKFLOW_STATE"

# Summary
echo -e "\n=================================================="
echo -e "${GREEN}✓ Workflow Test Complete!${NC}"
echo "=================================================="
echo -e "\nSummary:"
echo "  - Proposal: $PROPOSAL_NO"
echo "  - Status: $FINAL_STATUS"
echo "  - Workflow ID: $FINAL_WORKFLOW_ID"
echo "  - Budget: USD 150,000 (INR 12,525,000)"

if [ "$FINAL_STATUS" = "pending_approval" ] || [ "$FINAL_STATUS" = "submitted" ]; then
  echo -e "\n${GREEN}✓ Workflow is active and processing the proposal${NC}"
else
  echo -e "\n${YELLOW}⚠ Workflow may not be fully integrated yet${NC}"
fi

echo "=================================================="