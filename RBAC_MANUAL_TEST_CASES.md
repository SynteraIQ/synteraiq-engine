# RBAC Manual Test Cases

## Overview
Manual test cases to verify workspace-level data isolation in the proposals list endpoint.

## Test Environment Setup

### Prerequisites
1. Database with test data
2. API server running
3. API client (Postman/curl)
4. Test users configured

### Test Users Required

#### 1. Admin User (system.admin)
- **Email:** `admin@test.com`
- **Permission:** `system.admin`
- **Workspaces:** N/A (can access all)

#### 2. Regular User - Single Workspace
- **Email:** `user.workspace1@test.com`
- **Workspaces:** Workspace A only
- **Expected:** Can only see Workspace A data

#### 3. Regular User - Multiple Workspaces
- **Email:** `user.multi@test.com`
- **Workspaces:** Workspace A, Workspace B
- **Expected:** Can see data from both workspaces

#### 4. Regular User - No Workspaces
- **Email:** `user.none@test.com`
- **Workspaces:** None
- **Expected:** Cannot see any workspace data

### Test Data Required

#### Workspaces
- **Workspace A:** `workspace_a_uuid`
- **Workspace B:** `workspace_b_uuid`

#### Proposals
- **Proposal 1:** Account-level (workspace_id = NULL)
- **Proposal 2:** Workspace A (workspace_id = workspace_a_uuid)
- **Proposal 3:** Workspace A (workspace_id = workspace_a_uuid)
- **Proposal 4:** Workspace B (workspace_id = workspace_b_uuid)

---

## Test Cases

### Test Category 1: Admin Access

#### TC-1.1: Admin - List All Proposals (Account Level)
**Objective:** Verify admin can see all proposals regardless of workspace

**Pre-conditions:**
- User has `system.admin` permission
- Database has proposals in multiple workspaces

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals" \
  -H "Authorization: Bearer {admin_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ✅ HTTP 200 OK
- ✅ Returns ALL proposals (Proposal 1, 2, 3, 4)
- ✅ Includes account-level proposals
- ✅ Includes all workspace proposals

---

#### TC-1.2: Admin - List Proposals for Specific Workspace
**Objective:** Verify admin can filter by specific workspace

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id={workspace_a_uuid}" \
  -H "Authorization: Bearer {admin_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ✅ HTTP 200 OK
- ✅ Returns only Workspace A proposals (Proposal 2, 3)
- ✅ Does NOT include account-level proposals
- ✅ Does NOT include other workspace proposals

---

#### TC-1.3: Admin - List Account-Level Proposals
**Objective:** Verify admin can explicitly request account-level data

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id=null" \
  -H "Authorization: Bearer {admin_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ✅ HTTP 200 OK
- ✅ Returns only account-level proposals (Proposal 1)
- ✅ Does NOT include workspace-specific proposals

---

### Test Category 2: Regular User - Single Workspace

#### TC-2.1: Single Workspace - No Filter
**Objective:** Verify user sees only their workspace data by default

**Pre-conditions:**
- User is member of Workspace A only

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals" \
  -H "Authorization: Bearer {user_workspace1_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ✅ HTTP 200 OK
- ✅ Returns only Workspace A proposals (Proposal 2, 3)
- ❌ Does NOT include account-level proposals
- ❌ Does NOT include Workspace B proposals

---

#### TC-2.2: Single Workspace - Filter by Own Workspace
**Objective:** Verify user can explicitly filter by their workspace

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id={workspace_a_uuid}" \
  -H "Authorization: Bearer {user_workspace1_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ✅ HTTP 200 OK
- ✅ Returns Workspace A proposals (Proposal 2, 3)

---

#### TC-2.3: Single Workspace - Denied: Account Level
**Objective:** Verify user CANNOT access account-level data

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id=null" \
  -H "Authorization: Bearer {user_workspace1_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ❌ HTTP 403 Forbidden
- ❌ Error: "Access denied: Account-level access requires system.admin"

---

#### TC-2.4: Single Workspace - Denied: Other Workspace
**Objective:** Verify user CANNOT access other workspaces

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id={workspace_b_uuid}" \
  -H "Authorization: Bearer {user_workspace1_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ❌ HTTP 403 Forbidden
- ❌ Error: "Access denied: You are not a member of workspace {workspace_b_uuid}"

---

### Test Category 3: Regular User - Multiple Workspaces

#### TC-3.1: Multiple Workspaces - No Filter
**Objective:** Verify user sees data from ALL their workspaces

**Pre-conditions:**
- User is member of Workspace A and Workspace B

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals" \
  -H "Authorization: Bearer {user_multi_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ✅ HTTP 200 OK
- ✅ Returns proposals from BOTH workspaces (Proposal 2, 3, 4)
- ❌ Does NOT include account-level proposals

---

#### TC-3.2: Multiple Workspaces - Filter by Workspace A
**Objective:** Verify user can filter by one of their workspaces

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id={workspace_a_uuid}" \
  -H "Authorization: Bearer {user_multi_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ✅ HTTP 200 OK
- ✅ Returns only Workspace A proposals (Proposal 2, 3)

---

#### TC-3.3: Multiple Workspaces - Filter by Workspace B
**Objective:** Verify user can filter by another of their workspaces

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id={workspace_b_uuid}" \
  -H "Authorization: Bearer {user_multi_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ✅ HTTP 200 OK
- ✅ Returns only Workspace B proposals (Proposal 4)

---

### Test Category 4: Regular User - No Workspaces

#### TC-4.1: No Workspaces - No Filter
**Objective:** Verify user with no workspace access sees empty results

**Pre-conditions:**
- User has NO workspace memberships

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals" \
  -H "Authorization: Bearer {user_none_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ✅ HTTP 200 OK
- ✅ Returns empty list `[]`
- ✅ No error thrown (just no data accessible)

---

#### TC-4.2: No Workspaces - Try to Access Workspace
**Objective:** Verify user cannot access workspaces they're not member of

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id={workspace_a_uuid}" \
  -H "Authorization: Bearer {user_none_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ❌ HTTP 403 Forbidden
- ❌ Error: "Access denied: You are not a member of workspace {workspace_a_uuid}"

---

### Test Category 5: Edge Cases

#### TC-5.1: Invalid Workspace ID
**Objective:** Verify proper error handling for non-existent workspace

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id=00000000-0000-0000-0000-000000000000" \
  -H "Authorization: Bearer {user_workspace1_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ❌ HTTP 403 Forbidden
- ❌ Error: "Access denied: You are not a member of workspace..."

---

#### TC-5.2: Malformed Workspace ID
**Objective:** Verify validation for invalid UUID format

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id=invalid-uuid" \
  -H "Authorization: Bearer {user_workspace1_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ❌ HTTP 422 Unprocessable Entity
- ❌ Validation error for workspace_id parameter

---

#### TC-5.3: No Authentication Token
**Objective:** Verify authentication is required

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ❌ HTTP 401 Unauthorized
- ❌ Error: "Not authenticated" or similar

---

#### TC-5.4: Expired Token
**Objective:** Verify expired tokens are rejected

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals" \
  -H "Authorization: Bearer {expired_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ❌ HTTP 401 Unauthorized
- ❌ Error: "Token expired" or similar

---

#### TC-5.5: Inactive Workspace Membership
**Objective:** Verify inactive memberships are not honored

**Pre-conditions:**
- User has workspace membership with status = 'inactive'

**Steps:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals?workspace_id={workspace_a_uuid}" \
  -H "Authorization: Bearer {user_inactive_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ❌ HTTP 403 Forbidden
- ❌ Error: "Access denied: You are not a member of workspace..."

---

### Test Category 6: Backward Compatibility

#### TC-6.1: Other Endpoints Unchanged
**Objective:** Verify other endpoints still work without RBAC

**Steps:**
```bash
# Get single proposal (should still use current_user.workspace_id)
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals/{proposal_id}" \
  -H "Authorization: Bearer {user_workspace1_token}" \
  -H "Content-Type: application/json"

# Search proposals (should still use current_user.workspace_id)
curl -X GET "http://localhost:8000/api/v1/finance/capex/proposals/search?status=approved" \
  -H "Authorization: Bearer {user_workspace1_token}" \
  -H "Content-Type: application/json"
```

**Expected Result:**
- ✅ HTTP 200 OK
- ✅ Endpoints work exactly as before
- ✅ No breaking changes

---

## Test Execution Checklist

### Pre-Test Setup
- [ ] Create test database with sample data
- [ ] Create test users with appropriate permissions
- [ ] Create test workspaces
- [ ] Assign users to workspaces
- [ ] Create test proposals in different workspaces
- [ ] Obtain JWT tokens for each test user

### Execute Tests
- [ ] **Admin Tests:** TC-1.1 to TC-1.3 (3 tests)
- [ ] **Single Workspace:** TC-2.1 to TC-2.4 (4 tests)
- [ ] **Multiple Workspaces:** TC-3.1 to TC-3.3 (3 tests)
- [ ] **No Workspaces:** TC-4.1 to TC-4.2 (2 tests)
- [ ] **Edge Cases:** TC-5.1 to TC-5.5 (5 tests)
- [ ] **Backward Compatibility:** TC-6.1 (1 test)

**Total:** 18 test cases

### Post-Test Validation
- [ ] All admin tests passed
- [ ] All regular user tests passed
- [ ] All access denial tests returned 403
- [ ] No breaking changes to existing endpoints
- [ ] Performance is acceptable (< 200ms response time)

---

## Quick Test Script

### Bash Script for Automated Testing

```bash
#!/bin/bash

# Configuration
BASE_URL="http://localhost:8000/api/v1/finance/capex"
ADMIN_TOKEN="your_admin_token_here"
USER1_TOKEN="your_user1_token_here"
WORKSPACE_A_ID="your_workspace_a_id_here"
WORKSPACE_B_ID="your_workspace_b_id_here"

echo "=== RBAC Manual Tests ==="

# TC-1.1: Admin - List All
echo "\n[TC-1.1] Admin - List All Proposals"
curl -s -X GET "$BASE_URL/proposals" \
  -H "Authorization: Bearer $ADMIN_TOKEN" | jq '.data | length'

# TC-1.2: Admin - Filter by Workspace
echo "\n[TC-1.2] Admin - Filter by Workspace A"
curl -s -X GET "$BASE_URL/proposals?workspace_id=$WORKSPACE_A_ID" \
  -H "Authorization: Bearer $ADMIN_TOKEN" | jq '.data | length'

# TC-2.3: User - Denied Account Level (should fail with 403)
echo "\n[TC-2.3] User - Access Account Level (should be 403)"
curl -s -w "\nHTTP Status: %{http_code}\n" -X GET "$BASE_URL/proposals?workspace_id=null" \
  -H "Authorization: Bearer $USER1_TOKEN" | jq '.message'

# TC-2.4: User - Denied Other Workspace (should fail with 403)
echo "\n[TC-2.4] User - Access Other Workspace (should be 403)"
curl -s -w "\nHTTP Status: %{http_code}\n" -X GET "$BASE_URL/proposals?workspace_id=$WORKSPACE_B_ID" \
  -H "Authorization: Bearer $USER1_TOKEN" | jq '.message'

echo "\n=== Tests Complete ==="
```

---

## Test Results Template

### Test Execution Date: _________
### Tester: _________
### Environment: _________

| Test ID | Test Name | Status | Notes |
|---------|-----------|--------|-------|
| TC-1.1  | Admin - List All | ⬜ PASS / ⬜ FAIL | |
| TC-1.2  | Admin - Filter Workspace | ⬜ PASS / ⬜ FAIL | |
| TC-1.3  | Admin - Account Level | ⬜ PASS / ⬜ FAIL | |
| TC-2.1  | Single WS - No Filter | ⬜ PASS / ⬜ FAIL | |
| TC-2.2  | Single WS - Own WS | ⬜ PASS / ⬜ FAIL | |
| TC-2.3  | Single WS - Account Denied | ⬜ PASS / ⬜ FAIL | |
| TC-2.4  | Single WS - Other WS Denied | ⬜ PASS / ⬜ FAIL | |
| TC-3.1  | Multi WS - No Filter | ⬜ PASS / ⬜ FAIL | |
| TC-3.2  | Multi WS - Filter A | ⬜ PASS / ⬜ FAIL | |
| TC-3.3  | Multi WS - Filter B | ⬜ PASS / ⬜ FAIL | |
| TC-4.1  | No WS - Empty Result | ⬜ PASS / ⬜ FAIL | |
| TC-4.2  | No WS - Access Denied | ⬜ PASS / ⬜ FAIL | |
| TC-5.1  | Invalid WS ID | ⬜ PASS / ⬜ FAIL | |
| TC-5.2  | Malformed WS ID | ⬜ PASS / ⬜ FAIL | |
| TC-5.3  | No Auth Token | ⬜ PASS / ⬜ FAIL | |
| TC-5.4  | Expired Token | ⬜ PASS / ⬜ FAIL | |
| TC-5.5  | Inactive Membership | ⬜ PASS / ⬜ FAIL | |
| TC-6.1  | Backward Compatibility | ⬜ PASS / ⬜ FAIL | |

**Overall Result:** ⬜ PASS / ⬜ FAIL

**Issues Found:**
1. _________________
2. _________________
3. _________________

