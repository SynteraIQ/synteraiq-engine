#!/bin/bash

# RBAC Manual Test Script
# Run this after setting up test data with setup_rbac_test_data.py

# Configuration (update these values after running setup script)
BASE_URL="http://localhost:8000/api/v1/finance/capex"
LOGIN_URL="http://localhost:8000/api/v1/auth/login"

# Test user credentials
ADMIN_EMAIL="admin@rbac-test.com"
ADMIN_PASSWORD="Admin@123"

USER1_EMAIL="user.workspace1@rbac-test.com"
USER1_PASSWORD="User@123"

USER_MULTI_EMAIL="user.multi@rbac-test.com"
USER_MULTI_PASSWORD="User@123"

USER_NONE_EMAIL="user.none@rbac-test.com"
USER_NONE_PASSWORD="User@123"

# Update these after running setup script
WORKSPACE_A_ID="your-workspace-a-uuid-here"
WORKSPACE_B_ID="your-workspace-b-uuid-here"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to login and get token
login() {
    local email=$1
    local password=$2

    response=$(curl -s -X POST "$LOGIN_URL" \
        -H "Content-Type: application/json" \
        -d "{\"email\":\"$email\",\"password\":\"$password\"}")

    token=$(echo $response | jq -r '.data.token // .token // empty')

    if [ -z "$token" ] || [ "$token" == "null" ]; then
        echo ""
    else
        echo "$token"
    fi
}

# Function to test endpoint
test_endpoint() {
    local test_id=$1
    local test_name=$2
    local token=$3
    local url=$4
    local expected_status=$5

    echo -e "\n${BLUE}[$test_id]${NC} $test_name"
    echo "URL: $url"

    response=$(curl -s -w "\n%{http_code}" -X GET "$url" \
        -H "Authorization: Bearer $token" \
        -H "Content-Type: application/json")

    http_code=$(echo "$response" | tail -n 1)
    body=$(echo "$response" | head -n -1)

    if [ "$http_code" == "$expected_status" ]; then
        echo -e "${GREEN}✅ PASS${NC} - HTTP $http_code (expected $expected_status)"

        # Show data count if successful
        if [ "$http_code" == "200" ]; then
            count=$(echo "$body" | jq '.data | length' 2>/dev/null || echo "N/A")
            message=$(echo "$body" | jq -r '.message' 2>/dev/null || echo "")
            echo "   Data count: $count"
            [ ! -z "$message" ] && echo "   Message: $message"
        elif [ "$http_code" == "403" ]; then
            error=$(echo "$body" | jq -r '.detail // .message' 2>/dev/null || echo "Access denied")
            echo "   Error: $error"
        fi
    else
        echo -e "${RED}❌ FAIL${NC} - HTTP $http_code (expected $expected_status)"
        echo "   Response: $body"
    fi
}

# Main test execution
echo "=========================================="
echo "RBAC Manual Testing Script"
echo "=========================================="

# Step 1: Login as all users
echo -e "\n${YELLOW}Step 1: Authenticating users...${NC}"

echo "Logging in as admin..."
ADMIN_TOKEN=$(login "$ADMIN_EMAIL" "$ADMIN_PASSWORD")
if [ -z "$ADMIN_TOKEN" ]; then
    echo -e "${RED}❌ Failed to login as admin${NC}"
    exit 1
fi
echo -e "${GREEN}✅ Admin token obtained${NC}"

echo "Logging in as user1 (Workspace A only)..."
USER1_TOKEN=$(login "$USER1_EMAIL" "$USER1_PASSWORD")
if [ -z "$USER1_TOKEN" ]; then
    echo -e "${RED}❌ Failed to login as user1${NC}"
    exit 1
fi
echo -e "${GREEN}✅ User1 token obtained${NC}"

echo "Logging in as multi-workspace user..."
USER_MULTI_TOKEN=$(login "$USER_MULTI_EMAIL" "$USER_MULTI_PASSWORD")
if [ -z "$USER_MULTI_TOKEN" ]; then
    echo -e "${RED}❌ Failed to login as multi-workspace user${NC}"
    exit 1
fi
echo -e "${GREEN}✅ Multi-workspace user token obtained${NC}"

echo "Logging in as no-workspace user..."
USER_NONE_TOKEN=$(login "$USER_NONE_EMAIL" "$USER_NONE_PASSWORD")
if [ -z "$USER_NONE_TOKEN" ]; then
    echo -e "${RED}❌ Failed to login as no-workspace user${NC}"
    exit 1
fi
echo -e "${GREEN}✅ No-workspace user token obtained${NC}"

# Step 2: Run tests
echo -e "\n${YELLOW}Step 2: Running RBAC tests...${NC}"
echo "=========================================="

# Admin Tests
echo -e "\n${BLUE}=== Admin User Tests ===${NC}"
test_endpoint "TC-1.1" "Admin - List All Proposals" \
    "$ADMIN_TOKEN" \
    "$BASE_URL/proposals" \
    "200"

test_endpoint "TC-1.2" "Admin - Filter by Workspace A" \
    "$ADMIN_TOKEN" \
    "$BASE_URL/proposals?workspace_id=$WORKSPACE_A_ID" \
    "200"

# Single Workspace User Tests
echo -e "\n${BLUE}=== Single Workspace User Tests ===${NC}"
test_endpoint "TC-2.1" "Single WS - No Filter" \
    "$USER1_TOKEN" \
    "$BASE_URL/proposals" \
    "200"

test_endpoint "TC-2.2" "Single WS - Filter by Own Workspace" \
    "$USER1_TOKEN" \
    "$BASE_URL/proposals?workspace_id=$WORKSPACE_A_ID" \
    "200"

test_endpoint "TC-2.3" "Single WS - Account Level (should be denied)" \
    "$USER1_TOKEN" \
    "$BASE_URL/proposals?workspace_id=null" \
    "403"

test_endpoint "TC-2.4" "Single WS - Other Workspace (should be denied)" \
    "$USER1_TOKEN" \
    "$BASE_URL/proposals?workspace_id=$WORKSPACE_B_ID" \
    "403"

# Multiple Workspaces User Tests
echo -e "\n${BLUE}=== Multiple Workspaces User Tests ===${NC}"
test_endpoint "TC-3.1" "Multi WS - No Filter" \
    "$USER_MULTI_TOKEN" \
    "$BASE_URL/proposals" \
    "200"

test_endpoint "TC-3.2" "Multi WS - Filter by Workspace A" \
    "$USER_MULTI_TOKEN" \
    "$BASE_URL/proposals?workspace_id=$WORKSPACE_A_ID" \
    "200"

test_endpoint "TC-3.3" "Multi WS - Filter by Workspace B" \
    "$USER_MULTI_TOKEN" \
    "$BASE_URL/proposals?workspace_id=$WORKSPACE_B_ID" \
    "200"

# No Workspaces User Tests
echo -e "\n${BLUE}=== No Workspaces User Tests ===${NC}"
test_endpoint "TC-4.1" "No WS - No Filter (empty result)" \
    "$USER_NONE_TOKEN" \
    "$BASE_URL/proposals" \
    "200"

test_endpoint "TC-4.2" "No WS - Access Workspace (should be denied)" \
    "$USER_NONE_TOKEN" \
    "$BASE_URL/proposals?workspace_id=$WORKSPACE_A_ID" \
    "403"

# Summary
echo -e "\n=========================================="
echo -e "${YELLOW}Test execution complete!${NC}"
echo "=========================================="
echo ""
echo "Review the results above and verify:"
echo "✅ All admin tests returned 200"
echo "✅ All access denial tests returned 403"
echo "✅ Data filtering works correctly"
echo ""

