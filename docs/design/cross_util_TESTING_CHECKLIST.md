# Cross-Utilization Testing Checklist

**Date**: 2025-11-08 (Updated: 2025-11-16)
**Purpose**: Complete testing guide for cross-utilization feature
**Tester**: Ready for tomorrow's testing

---

## ⚠️ IMPORTANT UPDATE (2025-11-16)

**Cross-Util Approval Matrix Architecture Simplified**

### Key Changes:
1. **ONE matrix per playbook** (not 4 with different amount ranges)
2. **NO amount fields** required in cross-util matrix conditions
3. **Uniqueness enforced** - system blocks duplicate cross-util matrices
4. **Simpler testing** - fewer matrices to configure

### What This Means for Testing:
- Instead of creating 4 cross-util matrices (₹5-10L, ₹10-15L, ₹15-20L, >₹20L), create just **ONE**
- The single matrix handles ALL cross-util requests regardless of amount
- Senior approval (VP/EVP/CEO) happens in the regular proposal approval chain, not in cross-util matrix
- All test scenarios below remain valid with this simpler architecture

**See Section 5 below for updated matrix configuration**

---

## Pre-Testing Setup (Required)

### 1. Database Migration ✅
- [x] Migration applied: `add_cross_util_fields`
- [x] Fields added: `requesting_department_id`, `fiscal_year`
- [x] Verify with: `python3 -m alembic current`

### 2. Business Roles Configuration

**Navigate to**: Governance > Business Roles

Create these roles if not present:

- [ ] **HOD** - Head of Department (scope: `department`)
- [ ] **SPG** - Strategic Planning Group (scope: `account`)
- [ ] **VP** - Vice President (scope: `account`)
- [ ] **EVP** - Executive Vice President (scope: `account`)
- [ ] **DY_CEO** - Deputy CEO (scope: `account`)
- [ ] **CEO** - Chief Executive Officer (scope: `account`)

### 3. Assign HODs to Test Departments

**Navigate to**: Governance > Departments

For at least 3 test departments:
- [ ] Department A: Assign HOD (initiator department)
- [ ] Department B: Assign HOD (donor department 1)
- [ ] Department C: Assign HOD (donor department 2)

**Test the HOD Assignment UI**:
- [ ] Click "HOD" button on department row
- [ ] Dialog opens showing user selection
- [ ] Select a user, click "Assign HOD"
- [ ] Success message appears
- [ ] HOD name shows in dialog on reopen
- [ ] Click "Remove" button works
- [ ] Can reassign to different user

### 4. Assign Account-Level Roles

**Navigate to**: Governance > Role Mappings

- [ ] Assign user to SPG role
- [ ] Assign user to VP role (for ₹5-10L approvals)
- [ ] Assign user to EVP role (for ₹10-15L approvals)
- [ ] Assign user to DY_CEO role (for ₹15-20L approvals)
- [ ] Assign user to CEO role (for >₹20L approvals)

### 5. Configure Approval Matrices

**Navigate to**: Playbooks > [Your Playbook] > Approval Matrix

⚠️ **IMPORTANT CHANGE (2025-11-16)**: Cross-util matrices have been simplified. You now need only **ONE** cross-util matrix per playbook (not multiple matrices for different amount ranges).

**Create ONE Cross-Util Matrix:**

**Matrix: Cross-Utilization Approvals**
- [ ] Name: "Cross-Utilization Approvals"
- [ ] Priority: 100
- [ ] Conditions:
  ```json
  {
    "workflow_type": "cross_utilization",
    "is_budgeted": true
  }
  ```
  **Note**: NO `amount_min` or `amount_max` fields - this matrix applies to ALL cross-util requests

- [ ] Approval Levels (3 levels):
  - Level 1: HOD (requesting_department) - Always executes
  - Level 2: SPG (account level) - Conditional (when shortfall exists)
  - Level 3: HOD (donor_departments, parallel) - Conditional (when shortfall exists)

**Key Changes:**
- ✅ Only ONE cross-util matrix per playbook (not 4)
- ✅ No amount ranges needed
- ✅ System will block creation of duplicate cross-util matrices
- ✅ Simpler to configure and test
- ✅ Senior approval level (VP/EVP/CEO) is now part of the regular proposal approval chain (after cross-util budget assembly)

### 6. Test Data Setup

**Create test AOP projects** with available budget:
- [ ] Department A: Project A1 (₹50L budget, ₹30L available)
- [ ] Department B: Project B1 (₹40L budget, ₹25L available)
- [ ] Department B: Project B2 (₹30L budget, ₹20L available)
- [ ] Department C: Project C1 (₹35L budget, ₹15L available)

---

## Test Scenario 1: Basic Flow with Full Allocation (₹7L)

**Expected Senior Approver**: VP (amount in ₹5-10L range)

### Step 1: Create Cross-Util Request
- [ ] Create proposal with ₹100L total
- [ ] Department A has only ₹93L budget (shortfall: ₹7L)
- [ ] System creates cross-util request
- [ ] Request status: `draft` or `submitted`

### Step 2: Allocate from Projects (Initiator)
- [ ] Select Project B1: ₹4L
- [ ] Select Project C1: ₹3L
- [ ] Click "Allocate Budget"
- [ ] **Expected**: Success message
- [ ] **Expected**: Total allocated = ₹7L
- [ ] **Expected**: Request status = `allocated`
- [ ] **Expected**: Donor HOD steps generated in logs

### Step 3: View Workflow Preview (After Allocation)
**API Test**:
```bash
GET /playbooks/{slug}/cross-utilization/{id}/workflow-preview
```

**Expected Response**:
- [ ] Step 1: Your Submission - ✅ Completed
- [ ] Step 2: Initiator HOD Approval - ⏱ Pending
  - [ ] Approver name shows (Department A HOD)
- [ ] Step 3: SPG Allocation - Will be skipped (full amount allocated)
- [ ] Step 4: Donor HOD Approvals - ⏱ Pending
  - [ ] Substep for Department B HOD (₹4L)
  - [ ] Substep for Department C HOD (₹3L)
  - [ ] Both marked as parallel execution
- [ ] Step 5: Senior Approval - ⏱ Pending
  - [ ] Role: VP
  - [ ] Approver name shows
- [ ] Important notes section present

**Frontend Test**:
- [ ] Navigate to cross-util detail page
- [ ] WorkflowPreview component renders
- [ ] All steps visible with correct status
- [ ] Can expand/collapse step details
- [ ] Refresh button works
- [ ] Auto-refresh indicator shows (if enabled)

### Step 4: HOD Approves (No Edits)
- [ ] Department A HOD logs in
- [ ] Sees approval task
- [ ] Reviews allocations
- [ ] Approves without changes
- [ ] **Expected**: Workflow advances to donor HOD step

### Step 5: Donor HODs Approve (Parallel)
- [ ] Department B HOD logs in, approves ₹4L
- [ ] Department C HOD logs in, approves ₹3L
- [ ] **Expected**: Both approvals recorded
- [ ] **Expected**: Workflow advances to VP

### Step 6: VP Approves
- [ ] VP logs in
- [ ] Sees approval for ₹7L cross-util
- [ ] Approves
- [ ] **Expected**: Cross-util approvals complete
- [ ] **Expected**: Budget transfer executes
- [ ] **Expected**: Proposal continues to standard approval chain

### Step 7: Verify Budget Transfers
- [ ] Check Department A budget: increased by ₹7L
- [ ] Check Department B (Project B1): decreased by ₹4L
- [ ] Check Department C (Project C1): decreased by ₹3L
- [ ] Check budget_movements table has entries
- [ ] Check allocations status = `completed`

---

## Test Scenario 2: Partial Allocation with SPG (₹18L)

**Expected Senior Approver**: DY_CEO (amount in ₹15-20L range)

### Step 1: Create Request (₹18L shortfall)
- [ ] Create proposal requiring ₹18L cross-util
- [ ] Request created successfully

### Step 2: HOD Allocates Partial Amount
- [ ] Department A HOD selects Project B1: ₹8L
- [ ] Department A HOD selects Project B2: ₹5L
- [ ] Total = ₹13L (shortfall remaining: ₹5L)
- [ ] Click "Allocate Budget"
- [ ] **Expected**: Success with shortfall message
- [ ] **Expected**: Request status indicates partial

### Step 3: View Preview (After Partial Allocation)
- [ ] Step 1: Completed
- [ ] Step 2: Initiator HOD - ⏱ Pending
- [ ] Step 3: SPG Allocation - ⏱ Will activate (shortfall exists)
  - [ ] Shows remaining shortfall: ₹5L
- [ ] Step 4: Donor HOD Approvals - ⏱ Pending
  - [ ] Note: "Will include HODs from both HOD and SPG allocations"
- [ ] Step 5: Senior Approval - ⏱ Pending
  - [ ] Role: DY_CEO (for ₹18L total)

### Step 4: HOD Approves Partial Allocation
- [ ] HOD reviews ₹13L allocation
- [ ] Approves
- [ ] **Expected**: SPG step activates

### Step 5: SPG Allocates Remaining ₹5L
- [ ] SPG user logs in
- [ ] Sees shortfall of ₹5L
- [ ] Selects Project C1: ₹5L
- [ ] Submits allocation
- [ ] **Expected**: Now have 3 donor departments (B twice, C once)

### Step 6: View Updated Preview (After SPG)
- [ ] Step 3: SPG Allocation - ✅ Completed
- [ ] Step 4: Donor HOD Approvals - ⏱ In Progress
  - [ ] Department B HOD: ₹13L (Projects B1 + B2)
  - [ ] Department C HOD: ₹5L (Project C1)
  - [ ] Total: 2 unique HODs to approve

### Step 7: Donor HODs Approve (2 approvers)
- [ ] Department B HOD approves ₹13L
- [ ] Department C HOD approves ₹5L
- [ ] **Expected**: All donor approvals complete

### Step 8: DY_CEO Approves
- [ ] DY_CEO logs in
- [ ] Sees ₹18L cross-util approval
- [ ] Approves
- [ ] **Expected**: Budget transfer executes for ₹18L total

---

## Test Scenario 3: Large Amount with CEO Approval (₹25L)

**Expected Senior Approver**: CEO (amount >₹20L)

### Step 1-2: Create and Allocate
- [ ] Create request for ₹25L
- [ ] Allocate from 3 different departments
  - Project B1: ₹10L (Dept B)
  - Project B2: ₹8L (Dept B)
  - Project C1: ₹7L (Dept C)

### Step 3: View Preview
- [ ] Senior approval step shows: CEO
- [ ] Approval reason: "Cross-util amount: ₹25L requires CEO approval"

### Step 4: Complete Workflow
- [ ] HOD approves
- [ ] Department B HOD approves ₹18L (combined)
- [ ] Department C HOD approves ₹7L
- [ ] CEO approves (not DY_CEO)
- [ ] **Expected**: Success

---

## Test Scenario 4: Donor HOD Rejects

### Setup
- [ ] Create request for ₹10L
- [ ] Allocate from 2 departments (₹5L each)

### Test Rejection Flow
- [ ] HOD approves
- [ ] Department B HOD **REJECTS**
- [ ] **Expected**: Entire request cancelled
- [ ] **Expected**: Department C HOD approval task cancelled
- [ ] **Expected**: Budget reservations released
- [ ] **Expected**: Initiator notified
- [ ] **Expected**: SPG notified (if involved)

---

## Test Scenario 5: Preview at Different Stages

Test that preview updates correctly:

### Stage 1: After Initiation (Before Allocation)
- [ ] Create request but don't allocate yet
- [ ] View preview
- [ ] **Expected**:
  - Step 2 shows HOD name
  - Step 4 shows "TBD" for donor HODs
  - Senior approval shows role based on amount

### Stage 2: After HOD Full Allocation
- [ ] Allocate full amount
- [ ] View preview
- [ ] **Expected**:
  - Actual donor HOD names revealed
  - SPG step marked as "skipped"

### Stage 3: After HOD Partial Allocation
- [ ] Allocate partial amount
- [ ] View preview
- [ ] **Expected**:
  - SPG step shows as "active"
  - Shows shortfall amount

### Stage 4: After SPG Allocation
- [ ] SPG allocates remaining
- [ ] View preview
- [ ] **Expected**:
  - Complete donor HOD list
  - All departments and amounts visible

### Stage 5: During Donor Approvals
- [ ] One donor HOD approves, other pending
- [ ] View preview
- [ ] **Expected**:
  - Progress shows "1 of 2 approved"
  - Approved substep has green badge
  - Pending substep has gray badge

### Stage 6: Completed
- [ ] All approvals complete
- [ ] View preview
- [ ] **Expected**:
  - All steps marked completed
  - Completion timestamp shown

---

## API Endpoint Tests

### 1. POST /departments/{id}/assign-hod
```bash
curl -X POST /department-memberships/departments/{dept_id}/assign-hod \
  -H "Content-Type: application/json" \
  -d '{"user_id": "..."}'
```
- [ ] Returns 201 with HOD details
- [ ] Replaces existing HOD
- [ ] Returns 404 if department not found
- [ ] Returns 404 if user not found
- [ ] Returns 404 if HOD role not configured

### 2. GET /departments/{id}/hod
```bash
curl /department-memberships/departments/{dept_id}/hod
```
- [ ] Returns HOD details if assigned
- [ ] Returns null if no HOD
- [ ] Returns 403 if no permission

### 3. DELETE /departments/{id}/hod
```bash
curl -X DELETE /department-memberships/departments/{dept_id}/hod
```
- [ ] Returns 204 on success
- [ ] Returns 404 if no HOD assigned
- [ ] Soft deletes RoleMap entry

### 4. GET /cross-utilization/{id}/workflow-preview
```bash
curl /playbooks/{slug}/cross-utilization/{id}/workflow-preview
```
- [ ] Returns preview with steps
- [ ] Updates based on request status
- [ ] Returns 404 if request not found
- [ ] Returns 403 if no permission
- [ ] Response has correct structure:
  - `request_id`
  - `status`
  - `workflow_preview.steps` (array)
  - `workflow_preview.important_notes` (optional)

---

## Frontend Component Tests

### HOD Assignment Dialog
- [ ] Opens when "HOD" button clicked
- [ ] Shows current HOD if assigned
- [ ] User dropdown populates with all users
- [ ] "Assign HOD" button disabled if no user selected
- [ ] "Remove" button only shows if HOD assigned
- [ ] Success toast on assign
- [ ] Error toast on failure
- [ ] Dialog closes after successful assign
- [ ] Refetches department list after assign

### Workflow Preview Component
- [ ] Renders all steps in order
- [ ] Shows correct status icons (✅ ⏱ ○ ✖)
- [ ] Color-coded badges (green/blue/gray)
- [ ] Current step has blue background
- [ ] Expandable sections work
- [ ] Substeps display correctly
- [ ] Progress indicator shows for parallel steps
- [ ] Important notes section displays
- [ ] Refresh button works
- [ ] Auto-refresh indicator shows
- [ ] Loading state displays
- [ ] Error state with retry button
- [ ] Dark mode support works

---

## Error Handling Tests

### 1. Missing HOD Assignment
- [ ] Create request where initiator dept has no HOD
- [ ] **Expected**: Preview shows "TBD" for initiator HOD
- [ ] **Expected**: Clear error message when workflow tries to execute

### 2. Missing Business Role
- [ ] Delete SPG role from database
- [ ] Create request that needs SPG
- [ ] **Expected**: Error message: "SPG business role not configured"

### 3. No Matching Approval Matrix
- [ ] Create request with amount not covered by matrices (e.g., ₹2L)
- [ ] **Expected**: Error: "No approval matrix found for cross-utilization"

### 4. Donor Department Has No HOD
- [ ] Allocate from department with no HOD assigned
- [ ] **Expected**: Preview shows "TBD"
- [ ] **Expected**: Workflow fails with clear message

### 5. Insufficient Budget
- [ ] Try to allocate ₹30L from project with only ₹20L available
- [ ] **Expected**: Error during budget reservation

---

## Performance Tests

### Workflow Generation
- [ ] Time the workflow generation
- [ ] **Expected**: < 100ms for simple request
- [ ] **Expected**: < 200ms for complex request (5+ donor depts)

### Preview Generation
- [ ] Time the preview generation
- [ ] **Expected**: < 200ms for all stages
- [ ] **Expected**: < 300ms with many substeps

### API Response Times
- [ ] HOD assignment: < 500ms
- [ ] Workflow preview: < 300ms
- [ ] Allocate from projects: < 1000ms

---

## Data Integrity Tests

### 1. Check Database After Allocation
```sql
-- Check request has new fields
SELECT requesting_department_id, fiscal_year
FROM cross_utilization_requests
WHERE id = '...';

-- Check allocations have donor_department_id
SELECT donor_department_id, donor_project_id
FROM cross_utilization_allocations
WHERE request_id = '...';

-- Check initiator_hod_context has donor_hod_steps
SELECT initiator_hod_context
FROM cross_utilization_requests
WHERE id = '...';
```

- [ ] `requesting_department_id` is populated
- [ ] `fiscal_year` matches current year
- [ ] `donor_department_id` is NOT NULL
- [ ] `donor_project_id` matches selected project
- [ ] `initiator_hod_context` contains `donor_hod_steps` array

### 2. Check Budget Reservations
```sql
-- Check budget reservations created
SELECT * FROM budget_reservations
WHERE entity_type = 'CrossUtilizationAllocation';

-- Check aop_project_years updated
SELECT reserved_amount, available_amount
FROM aop_project_years
WHERE project_id IN (...);
```

- [ ] Reservations created for each allocation
- [ ] Reserved amounts match allocated amounts
- [ ] Available amounts decreased

### 3. Check Budget Movements After Transfer
```sql
-- Check budget movements
SELECT * FROM budget_movements
WHERE movement_type = 'cross_utilization';
```

- [ ] One movement per allocation
- [ ] From/to budgets correct
- [ ] Amounts match allocations

---

## Regression Tests (Ensure We Didn't Break Anything)

### Standard Proposal Flow (Without Cross-Util)
- [ ] Create proposal with sufficient budget
- [ ] **Expected**: No cross-util request created
- [ ] **Expected**: Regular approval flow works
- [ ] **Expected**: No cross-util preview generated

### Unbudgeted Proposal Flow
- [ ] Create unbudgeted proposal
- [ ] **Expected**: Unbudgeted workflow still works
- [ ] **Expected**: Different approval matrix matches

### Department Management
- [ ] Create new department
- [ ] Edit department details
- [ ] Delete department (without HOD)
- [ ] Manage department members
- [ ] **Expected**: All existing functionality works

---

## Security & Permission Tests

### 1. HOD Assignment Permissions
- [ ] User without `department.hod.assign` cannot assign HOD
- [ ] Returns 403 Forbidden
- [ ] User with permission can assign

### 2. Cross-Util Read Permissions
- [ ] User without `finance.cross_utilization.read` cannot view preview
- [ ] Returns 403 Forbidden
- [ ] User with permission can view

### 3. Cross-Util Create Permissions
- [ ] User without `finance.cross_utilization.create` cannot create request
- [ ] Returns 403 Forbidden

---

## Edge Cases

### 1. Same HOD for Multiple Donor Departments
- [ ] Create allocation where 2 departments have same HOD
- [ ] **Expected**: Single approval step for that HOD
- [ ] **Expected**: Shows combined amount

### 2. Very Large Number of Donor Departments
- [ ] Create allocation from 10+ different departments
- [ ] **Expected**: Preview still renders correctly
- [ ] **Expected**: Performance acceptable
- [ ] **Expected**: All parallel approvals work

### 3. Zero Shortfall (Exact Match)
- [ ] Allocate exactly the requested amount
- [ ] **Expected**: allocation_complete = true
- [ ] **Expected**: SPG step skipped
- [ ] **Expected**: Status = 'allocated'

### 4. Tiny Shortfall (₹1)
- [ ] Allocate requested_amount - ₹1
- [ ] **Expected**: SPG step activates for ₹1
- [ ] **Expected**: Workflow handles correctly

---

## Clean Up After Testing

- [ ] Delete test cross-util requests
- [ ] Reset test department budgets
- [ ] Remove test HOD assignments (if needed)
- [ ] Clear test approval matrices (if created just for testing)

---

## Critical Issues to Watch For

### ⚠️ Migration Issues
- If migration didn't apply, run manually:
  ```bash
  python3 -m alembic upgrade head
  ```

### ⚠️ Missing Fields Errors
- If you see `AttributeError: 'CrossUtilizationRequest' object has no attribute 'requesting_department_id'`:
  - Migration didn't apply
  - Restart application after migration

### ⚠️ Workflow Generation Failures
- Check logs for: "Failed to generate donor HOD steps"
- This is logged but doesn't fail allocation
- Investigate if workflow preview is empty

### ⚠️ HOD Not Found
- Most common issue will be: "HOD not found for department"
- Solution: Use Departments > HOD button to assign

### ⚠️ Approval Matrix Not Matched
- Check that matrix conditions include: `"workflow_type": "cross_utilization"`
- Check amount ranges don't have gaps

---

## Success Criteria

All tests should pass:
- ✅ HOD assignment works end-to-end
- ✅ Workflow generates with correct approvers
- ✅ Preview shows at all stages
- ✅ Donor HOD steps generated dynamically
- ✅ Amount-based senior approval routing works
- ✅ SPG conditional step works correctly
- ✅ Parallel donor approvals execute
- ✅ Budget transfers complete successfully
- ✅ Frontend components render correctly
- ✅ No regression in existing features

---

## Notes for Tomorrow's Testing

**Start with**:
1. Verify migration applied (`python3 -m alembic current`)
2. Configure business roles and HOD assignments first
3. Create simple test case before complex ones

**If something doesn't work**:
1. Check logs for detailed error messages
2. Verify configuration (roles, HOD assignments, matrices)
3. Check database for new fields

**Documentation References**:
- Configuration Guide: `/docs/design/cross_util_approval_matrix_config.md`
- Implementation Complete: `/docs/design/cross_util_IMPLEMENTATION_COMPLETE.md`
- Workflow Examples: `/docs/design/cross_util_workflow_preview_example.md`

Good luck with testing! 🚀
