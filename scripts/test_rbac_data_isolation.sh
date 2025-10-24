#!/bin/bash

###############################################################################
# RBAC Data Isolation Testing Script
#
# This script helps you test workspace-level data isolation across all
# membership types and CapEx endpoints.
#
# Prerequisites:
# 1. API server running on localhost:8000
# 2. Test data created (users, workspaces, departments)
# 3. Valid user credentials
###############################################################################

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
API_BASE="${API_BASE:-http://localhost:8000/api/v1}"
TOKEN=""

###############################################################################
# Helper Functions
###############################################################################

print_header() {
    echo ""
    echo -e "${BLUE}============================================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}============================================================${NC}"
}

print_test() {
    echo -e "\n${YELLOW}🧪 Test: $1${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

###############################################################################
# Login and Get Token
###############################################################################

login() {
    local email=$1
    local password=$2

    print_test "Logging in as $email"

    local response=$(curl -s -X POST "$API_BASE/auth/login" \
        -H "Content-Type: application/json" \
        -d "{\"email\":\"$email\",\"password\":\"$password\"}")

    TOKEN=$(echo $response | jq -r '.access_token')

    if [ "$TOKEN" = "null" ] || [ -z "$TOKEN" ]; then
        print_error "Login failed for $email"
        echo "Response: $response"
        return 1
    fi

    print_success "Logged in as $email"
    print_info "Token: ${TOKEN:0:20}..."
    return 0
}

###############################################################################
# Test Membership APIs
###############################################################################

test_department_membership() {
    local dept_id=$1
    local user_id=$2

    print_header "Testing Department Membership API"

    # Get department members
    print_test "GET /department-memberships/departments/{id}/members"
    local response=$(curl -s -X GET "$API_BASE/core/department-memberships/departments/$dept_id/members" \
        -H "Authorization: Bearer $TOKEN")

    local count=$(echo $response | jq '.count')
    if [ "$count" != "null" ]; then
        print_success "Found $count members in department"
    else
        print_error "Failed to get department members"
        echo "Response: $response"
    fi

    # Assign user to department
    print_test "POST /department-memberships/departments/{id}/members"
    response=$(curl -s -X POST "$API_BASE/core/department-memberships/departments/$dept_id/members" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d "{\"user_id\":\"$user_id\",\"department_id\":\"$dept_id\",\"role\":\"member\"}")

    local assigned_user=$(echo $response | jq -r '.user_id')
    if [ "$assigned_user" = "$user_id" ]; then
        print_success "User assigned to department successfully"
    else
        print_info "User may already be assigned (this is ok)"
    fi
}

test_workspace_membership() {
    local workspace_id=$1
    local user_id=$2

    print_header "Testing Workspace Membership API"

    # Get workspace members
    print_test "GET /workspace-memberships/workspaces/{id}/members"
    local response=$(curl -s -X GET "$API_BASE/core/workspace-memberships/workspaces/$workspace_id/members" \
        -H "Authorization: Bearer $TOKEN")

    local count=$(echo $response | jq '.count')
    if [ "$count" != "null" ]; then
        print_success "Found $count members in workspace"
    else
        print_error "Failed to get workspace members"
        echo "Response: $response"
    fi

    # Assign user to workspace
    print_test "POST /workspace-memberships/workspaces/{id}/members"
    response=$(curl -s -X POST "$API_BASE/core/workspace-memberships/workspaces/$workspace_id/members" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d "{\"user_id\":\"$user_id\",\"workspace_id\":\"$workspace_id\",\"status\":\"active\"}")

    local assigned_user=$(echo $response | jq -r '.user_id')
    if [ "$assigned_user" = "$user_id" ]; then
        print_success "User assigned to workspace successfully"
    else
        print_info "User may already be assigned (this is ok)"
    fi
}

test_account_membership() {
    local account_id=$1
    local user_id=$2

    print_header "Testing Account Membership API"

    # Get account members
    print_test "GET /account-memberships/accounts/{id}/members"
    local response=$(curl -s -X GET "$API_BASE/core/account-memberships/accounts/$account_id/members" \
        -H "Authorization: Bearer $TOKEN")

    local count=$(echo $response | jq '.count')
    if [ "$count" != "null" ]; then
        print_success "Found $count members in account"
    else
        print_error "Failed to get account members"
        echo "Response: $response"
    fi
}

###############################################################################
# Test Data Isolation
###############################################################################

test_proposal_isolation() {
    local workspace_id=$1

    print_header "Testing Proposal Data Isolation"

    # Test without workspace_id (should auto-select or require selection)
    print_test "GET /finance/proposals (no workspace_id)"
    local response=$(curl -s -X GET "$API_BASE/finance/proposals" \
        -H "Authorization: Bearer $TOKEN")

    local total=$(echo $response | jq '.data.meta.pagination.total')
    local code=$(echo $response | jq -r '.error.code')

    if [ "$total" != "null" ]; then
        print_success "Auto-selected workspace, found $total proposals"
    elif [ "$code" = "WORKSPACE_REQUIRED" ]; then
        print_success "Multi-workspace user detected, selection required"
        local workspaces=$(echo $response | jq -r '.error.detail.workspaces[]')
        print_info "Available workspaces: $workspaces"
    else
        print_error "Unexpected response"
        echo "Response: $response"
    fi

    # Test with specific workspace_id
    if [ -n "$workspace_id" ]; then
        print_test "GET /finance/proposals?workspace_id=$workspace_id"
        response=$(curl -s -X GET "$API_BASE/finance/proposals?workspace_id=$workspace_id" \
            -H "Authorization: Bearer $TOKEN")

        total=$(echo $response | jq '.data.meta.pagination.total')
        if [ "$total" != "null" ]; then
            print_success "Found $total proposals in workspace"
        else
            print_error "Failed to get proposals"
            echo "Response: $response"
        fi
    fi
}

test_project_isolation() {
    local workspace_id=$1

    print_header "Testing Project Data Isolation"

    # Test without workspace_id
    print_test "GET /finance/aop/projects (no workspace_id)"
    local response=$(curl -s -X GET "$API_BASE/finance/aop/projects" \
        -H "Authorization: Bearer $TOKEN")

    local total=$(echo $response | jq '.data.meta.pagination.total')
    local code=$(echo $response | jq -r '.error.code')

    if [ "$total" != "null" ]; then
        print_success "Auto-selected workspace, found $total projects"
    elif [ "$code" = "WORKSPACE_REQUIRED" ]; then
        print_success "Multi-workspace user detected, selection required"
    else
        print_error "Unexpected response"
        echo "Response: $response"
    fi

    # Test with specific workspace_id
    if [ -n "$workspace_id" ]; then
        print_test "GET /finance/aop/projects?workspace_id=$workspace_id"
        response=$(curl -s -X GET "$API_BASE/finance/aop/projects?workspace_id=$workspace_id" \
            -H "Authorization: Bearer $TOKEN")

        total=$(echo $response | jq '.data.meta.pagination.total')
        if [ "$total" != "null" ]; then
            print_success "Found $total projects in workspace"
        else
            print_error "Failed to get projects"
            echo "Response: $response"
        fi
    fi
}

test_approval_isolation() {
    local workspace_id=$1

    print_header "Testing Approval Data Isolation"

    # Test without workspace_id
    print_test "GET /finance/approvals (no workspace_id)"
    local response=$(curl -s -X GET "$API_BASE/finance/approvals" \
        -H "Authorization: Bearer $TOKEN")

    local total=$(echo $response | jq '.data.meta.pagination.total')
    local code=$(echo $response | jq -r '.error.code')

    if [ "$total" != "null" ]; then
        print_success "Auto-selected workspace, found $total approvals"
    elif [ "$code" = "WORKSPACE_REQUIRED" ]; then
        print_success "Multi-workspace user detected, selection required"
    else
        print_error "Unexpected response"
        echo "Response: $response"
    fi
}

###############################################################################
# Main Test Flow
###############################################################################

main() {
    print_header "RBAC Data Isolation Testing Suite"

    echo ""
    echo "This script will test:"
    echo "  1. Membership APIs (Department, Workspace, Account)"
    echo "  2. Data isolation (Proposals, Projects, Approvals)"
    echo "  3. Different user scenarios"
    echo ""

    # Prompt for credentials
    read -p "Enter email: " EMAIL
    read -sp "Enter password: " PASSWORD
    echo ""

    # Login
    if ! login "$EMAIL" "$PASSWORD"; then
        print_error "Login failed. Exiting."
        exit 1
    fi

    echo ""
    read -p "Enter workspace ID (or press Enter to skip): " WORKSPACE_ID
    read -p "Enter department ID (or press Enter to skip): " DEPARTMENT_ID
    read -p "Enter user ID to test with (or press Enter to skip): " USER_ID

    # Test Memberships
    if [ -n "$DEPARTMENT_ID" ] && [ -n "$USER_ID" ]; then
        test_department_membership "$DEPARTMENT_ID" "$USER_ID"
    fi

    if [ -n "$WORKSPACE_ID" ] && [ -n "$USER_ID" ]; then
        test_workspace_membership "$WORKSPACE_ID" "$USER_ID"
    fi

    # Test Data Isolation
    test_proposal_isolation "$WORKSPACE_ID"
    test_project_isolation "$WORKSPACE_ID"
    test_approval_isolation "$WORKSPACE_ID"

    print_header "Testing Complete!"
    echo ""
    print_success "All tests executed"
    print_info "Review the output above for any failures"
    echo ""
}

# Run main function
main

