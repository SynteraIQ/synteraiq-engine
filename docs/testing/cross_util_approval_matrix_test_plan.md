# Cross-Util Approval Matrix - Test Plan

**Date**: 2025-11-16
**Changes**: Simplified cross-util approval matrix logic - removed amount-based matching, enforced one matrix per playbook

---

## Overview of Changes

### 1. Cross-Util Approval Matrix Selection Fix
**File**: `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py:237-249`

**Problem**: Cross-util proposals were falling back to regular approval matrices when `budget_shortfall <= 0`, causing "No approval matrix configured" errors.

**Fix**: Changed condition from `if needs_cross_util and budget_shortfall > 0:` to `if needs_cross_util:` to ALWAYS use cross-util matrices for cross-util proposals regardless of shortfall amount.

**Impact**: Cross-util proposals will now correctly match cross-util approval matrices (with `workflow_type="cross_utilization"`).

---

### 2. Simplified Cross-Util Matrix Configuration
**Files Modified**:
- `api_gateway/contracts/v1/finance/capex/approval_matrix.py:39-63`
- `core_platform/repositories/finance/capex/approval/approval_matrix_repository.py:214-254`
- `core_platform/services/finance/capex/approval/approval_matrix_service.py:139-167, 294-320`

**Changes**:
1. **Made amount fields optional** for cross-util matrices
2. **Enforced uniqueness** - only ONE cross-util matrix allowed per playbook
3. **Added validation** in both create and update operations

**Impact**:
- Simpler configuration - no amount ranges needed for cross-util
- Single cross-util approval chain applies to ALL cross-util requests
- Clear error messages when attempting to create duplicate cross-util matrices

---

## Test Scenarios

### A. Cross-Util Approval Matrix Selection

#### Test A1: Cross-Util Proposal with Valid Matrix
**Setup**:
1. Create a cross-util approval matrix with conditions:
   ```json
   {
     "workflow_type": "cross_utilization",
     "is_budgeted": true
   }
   ```
2. Create a budgeted proposal with:
   - `cross_util_type`: "internal" or "external"
   - `budget_shortfall`: any value (5001, 0, or null)

**Expected Result**:
- ✅ Proposal submission succeeds
- ✅ Cross-util approval matrix is matched
- ✅ Workflow definition is created with cross-util steps
- ✅ No "No approval matrix configured" error

**Verification**:
```sql
SELECT
    p.proposal_no,
    p.cross_util_type,
    p.budget_shortfall,
    wd.name as workflow_name,
    wd.definition->>'matched_matrix_name' as matched_matrix
FROM capex_proposals p
JOIN workflow_definitions wd ON wd.id = p.workflow_definition_id
WHERE p.proposal_no = 'TEST_PROPOSAL_NO';
```

---

#### Test A2: Cross-Util Proposal Without Matrix
**Setup**:
1. Delete all cross-util approval matrices for the playbook
2. Create a budgeted proposal with `cross_util_type` = "internal"

**Expected Result**:
- ❌ Proposal submission fails
- ❌ Error: "No approval matrix configured for proposals with amount ₹X and category 'budgeted'"
- ❌ Error code: "NO_APPROVAL_MATRIX"

**Verification**: Check error response message

---

#### Test A3: Regular Proposal (Non Cross-Util)
**Setup**:
1. Create a regular approval matrix with conditions:
   ```json
   {
     "amount_min": 5,
     "amount_max": 10,
     "is_budgeted": true
   }
   ```
2. Create a budgeted proposal with:
   - `cross_util_type`: null or "none"
   - `amount`: 7 (within range)

**Expected Result**:
- ✅ Proposal submission succeeds
- ✅ Regular approval matrix is matched
- ✅ Workflow does NOT have cross-util flags

**Verification**:
```sql
SELECT
    wd.definition->'items' as steps
FROM workflow_definitions wd
WHERE wd.entity_id = 'PROPOSAL_UUID';
-- Check that steps don't have metadata.is_cross_util_step = true
```

---

### B. Cross-Util Matrix Uniqueness Validation

#### Test B1: Create First Cross-Util Matrix
**API Call**:
```http
POST /api/v1/playbooks/{playbook_slug}/approval-matrices
Content-Type: application/json

{
  "name": "Cross-Utilization Approvals",
  "description": "Approval chain for all cross-util requests",
  "playbook_id": "PLAYBOOK_UUID",
  "conditions": {
    "workflow_type": "cross_utilization",
    "is_budgeted": true
  },
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "HOD",
      "sla_hours": 24,
      "can_delegate": false,
      "is_parallel": false
    },
    {
      "level": 2,
      "business_role_code": "SPG",
      "sla_hours": 48,
      "can_delegate": false,
      "is_parallel": false
    },
    {
      "level": 3,
      "business_role_code": "VP",
      "sla_hours": 72,
      "can_delegate": true,
      "is_parallel": false
    }
  ],
  "priority": 100,
  "is_active": true
}
```

**Expected Result**:
- ✅ Status: 201 Created
- ✅ Matrix created successfully
- ✅ Response includes matrix ID

---

#### Test B2: Attempt to Create Second Cross-Util Matrix (Same Playbook)
**API Call**: Same as B1 but with different name

**Expected Result**:
- ❌ Status: 400 Bad Request
- ❌ Error message: "A cross-utilization approval matrix already exists for this playbook ('Cross-Utilization Approvals'). Only one cross-util matrix is allowed per playbook. Please update the existing matrix or delete it first."
- ❌ No new matrix created

**Verification**:
```sql
SELECT
    id,
    name,
    conditions->>'workflow_type' as workflow_type,
    playbook_id
FROM approval_matrices
WHERE playbook_id = 'PLAYBOOK_UUID'
  AND conditions->>'workflow_type' = 'cross_utilization'
  AND deleted_at IS NULL;
-- Should return only 1 row
```

---

#### Test B3: Create Cross-Util Matrix for Different Playbook
**Setup**: Use a different `playbook_id` in the request

**Expected Result**:
- ✅ Status: 201 Created
- ✅ Second matrix created for different playbook
- ✅ Both matrices can coexist

---

#### Test B4: Update Regular Matrix to Cross-Util (When Cross-Util Exists)
**Setup**:
1. Ensure cross-util matrix exists for playbook
2. Create a regular matrix (no workflow_type)
3. Try to update regular matrix to cross-util

**API Call**:
```http
PUT /api/v1/playbooks/{playbook_slug}/approval-matrices/{regular_matrix_id}
Content-Type: application/json

{
  "conditions": {
    "workflow_type": "cross_utilization",
    "is_budgeted": true
  }
}
```

**Expected Result**:
- ❌ Status: 400 Bad Request
- ❌ Error: "A cross-utilization approval matrix already exists for this playbook. Only one cross-util matrix is allowed per playbook."
- ❌ Matrix not updated

---

#### Test B5: Update Existing Cross-Util Matrix (Should Succeed)
**Setup**: Update the existing cross-util matrix

**API Call**:
```http
PUT /api/v1/playbooks/{playbook_slug}/approval-matrices/{cross_util_matrix_id}
Content-Type: application/json

{
  "name": "Updated Cross-Util Approvals",
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "HOD",
      "sla_hours": 48,
      "can_delegate": false,
      "is_parallel": false
    }
  ]
}
```

**Expected Result**:
- ✅ Status: 200 OK
- ✅ Matrix updated successfully
- ✅ No uniqueness error (updating self is allowed)

---

### C. API Contract Validation

#### Test C1: Create Cross-Util Matrix Without Amount Fields
**API Call**:
```json
{
  "conditions": {
    "workflow_type": "cross_utilization",
    "is_budgeted": true
    // No amount_min or amount_max
  }
}
```

**Expected Result**:
- ✅ Status: 201 Created
- ✅ Validation passes (amount fields not required for cross-util)

---

#### Test C2: Create Regular Matrix Without Amount Fields
**API Call**:
```json
{
  "conditions": {
    "is_budgeted": true
    // No amount_min - should fail
  }
}
```

**Expected Result**:
- ❌ Status: 422 Unprocessable Entity
- ❌ Validation error: "Condition 'amount_min' is required for non-cross-util matrices"

---

#### Test C3: Create Cross-Util Matrix With Amount Fields (Optional)
**API Call**:
```json
{
  "conditions": {
    "workflow_type": "cross_utilization",
    "is_budgeted": true,
    "amount_min": 5,
    "amount_max": 10
  }
}
```

**Expected Result**:
- ✅ Status: 201 Created
- ✅ Amount fields are stored but not used for matching
- ⚠️ Note: Frontend should hide these fields, but API allows them

---

### D. End-to-End Integration Tests

#### Test D1: Complete Cross-Util Workflow
**Steps**:
1. Create cross-util approval matrix
2. Create budgeted proposal with cross_util_type="internal", budget_shortfall=5001
3. Submit proposal
4. Verify workflow created with cross-util steps
5. Approve through HOD → SPG → Senior Leadership
6. Verify cross-util request status updates

**Expected Result**:
- ✅ All steps complete successfully
- ✅ Cross-util request moves through approval stages
- ✅ Final status: approved

---

#### Test D2: Cross-Util with Zero Shortfall
**Steps**:
1. Create proposal with budget_shortfall=0 or null
2. Set cross_util_type="internal"
3. Submit proposal

**Expected Result**:
- ✅ Cross-util matrix still matched (no longer requires shortfall > 0)
- ✅ Workflow created successfully

---

### E. Database Verification Queries

#### Query E1: List All Cross-Util Matrices
```sql
SELECT
    am.id,
    am.name,
    am.playbook_id,
    am.conditions,
    am.approval_levels,
    am.is_active,
    am.created_at
FROM approval_matrices am
WHERE am.conditions->>'workflow_type' = 'cross_utilization'
  AND am.deleted_at IS NULL
ORDER BY am.playbook_id, am.created_at;
```

---

#### Query E2: Check for Duplicate Cross-Util Matrices (Should Return 0 Rows)
```sql
SELECT
    playbook_id,
    COUNT(*) as cross_util_count
FROM approval_matrices
WHERE conditions->>'workflow_type' = 'cross_utilization'
  AND is_active = true
  AND deleted_at IS NULL
GROUP BY playbook_id
HAVING COUNT(*) > 1;
```

---

#### Query E3: Verify Cross-Util Proposal Matching
```sql
SELECT
    p.proposal_no,
    p.cross_util_type,
    p.budget_shortfall,
    p.amount as total_amount,
    wd.definition->>'matched_matrix_name' as matched_matrix,
    wd.definition->>'needs_cross_util' as needs_cross_util,
    am.conditions as matrix_conditions
FROM capex_proposals p
LEFT JOIN workflow_definitions wd ON wd.id = p.workflow_definition_id
LEFT JOIN approval_matrices am ON am.id::text = wd.definition->>'matched_matrix_id'
WHERE p.cross_util_type IN ('internal', 'external')
ORDER BY p.created_at DESC
LIMIT 20;
```

---

## Rollback Plan

If issues are found, rollback by reverting these commits:

1. **Revert workflow resolution fix**:
   ```bash
   git diff HEAD~1 core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py
   ```

2. **Revert API contract changes**:
   ```bash
   git diff HEAD~1 api_gateway/contracts/v1/finance/capex/approval_matrix.py
   ```

3. **Revert repository and service changes**:
   ```bash
   git diff HEAD~1 core_platform/repositories/finance/capex/approval/approval_matrix_repository.py
   git diff HEAD~1 core_platform/services/finance/capex/approval/approval_matrix_service.py
   ```

**Or use**:
```bash
git revert <commit_hash>
```

---

## Frontend Changes Needed (Separate Repo)

**Note**: Backend is complete, but frontend needs these updates:

1. **Approval Matrix Form**:
   - Add "Workflow Type" dropdown: ["Standard Proposal", "Cross-Utilization"]
   - When "Cross-Utilization" selected:
     - Hide "Minimum Amount" field
     - Hide "Maximum Amount" field
     - Show info message: "Cross-utilization matrix applies to all cross-util requests regardless of amount"

2. **Validation**:
   - Before create: Check if cross-util matrix already exists
   - Show error if attempting to create duplicate

3. **Matrix List View**:
   - Add "Type" column showing "Standard" or "Cross-Util"
   - Add badge/indicator for cross-util matrices

---

## Success Criteria

- ✅ Cross-util proposals always match cross-util approval matrices
- ✅ Regular proposals match regular approval matrices with amount ranges
- ✅ Only one cross-util matrix can exist per playbook
- ✅ Clear error messages guide users when validation fails
- ✅ No "No approval matrix configured" errors for valid cross-util proposals
- ✅ All existing regular proposal workflows continue to work

---

## Test Execution Checklist

- [ ] Test A1: Cross-util with valid matrix
- [ ] Test A2: Cross-util without matrix
- [ ] Test A3: Regular proposal matching
- [ ] Test B1: Create first cross-util matrix
- [ ] Test B2: Attempt duplicate cross-util matrix
- [ ] Test B3: Cross-util for different playbook
- [ ] Test B4: Update regular to cross-util (should fail)
- [ ] Test B5: Update existing cross-util (should succeed)
- [ ] Test C1: Cross-util without amounts (should succeed)
- [ ] Test C2: Regular without amounts (should fail)
- [ ] Test C3: Cross-util with amounts (should succeed)
- [ ] Test D1: End-to-end cross-util workflow
- [ ] Test D2: Cross-util with zero shortfall
- [ ] Run Query E2 to verify no duplicates

---

## Notes

- All backend changes are complete and ready for testing
- Frontend changes are documented but not yet implemented (separate repo)
- Database schema supports these changes without migrations
- Existing data is not affected (backward compatible)
