# Cross-Utilization Proposal Testing Guide

## Overview
This guide provides step-by-step instructions for testing the cross-utilization workflow in the CapEx system.

## Prerequisites

### 1. Approval Matrix Setup
Ensure the following approval matrix exists:

**Name:** Same Dept Cross-Util (₹0-50L)

**Workflow Type:** Cross-Utilization

**Amount Range:** ₹0 - ₹50,00,000

**Approval Levels:**
- **Level 1: Source HOD**
  - Business Role: HOD
  - SLA: 48 hours
  - Resolver: Source Department
  - When: Always
  - Purpose: Allocates budget from source department projects

- **Level 2: SPG**
  - Business Role: SPG
  - SLA: 48 hours
  - Resolver: Organization Level
  - When: Shortfall Exists
  - Purpose: Reviews and approves budget reallocation when HOD cannot fulfill

- **Level 3: Donor HODs**
  - Business Role: HOD
  - SLA: 72 hours
  - Resolver: Donor Departments
  - When: Shortfall Exists
  - Purpose: HODs from donor departments approve releasing their budget

### 2. User Setup
Ensure the following users exist with proper role mappings:

- **Requester User** - Employee in a department
- **HOD User** - Has HOD business role for the requesting department
- **SPG User** - Has SPG business role (organization level)
- **Donor HOD User(s)** - HOD of department(s) with available budget

### 3. Budget Setup
Ensure departments have:
- **AOP projects** with allocated budget
- **Available budget** in projects for cross-utilization

---

## Test Scenario 1: Same Department - Full Allocation (No Shortfall)

### Objective
Test when source HOD can fully allocate from their own department's projects.

### Steps

#### Step 1: Create Cross-Utilization Request
1. Navigate to **Cross-Utilization Requests** page
2. Click **"Create Request"** button
3. Fill in the form:
   - **Request Type**: Internal (same department)
   - **Requesting Amount**: ₹10,00,000 (10 lakhs)
   - **Justification**: "Need budget for urgent infrastructure upgrade"
   - **Priority**: High/Medium/Low

#### Step 2: HOD Allocates Budget
1. Login as **HOD user** for the requesting department
2. Navigate to **Pending Approvals** or **Workflow Runs**
3. Find the cross-utilization request
4. Click **"Allocate Budget"**
5. Select project(s) from your department:
   - Project A: ₹6,00,000
   - Project B: ₹4,00,000
   - **Total**: ₹10,00,000 (full amount)
6. Click **"Approve & Allocate"**

#### Expected Results
- ✅ Request status: **Approved**
- ✅ Workflow completes (no Level 2/3 needed)
- ✅ Budget allocated: ₹10,00,000
- ✅ Shortfall: ₹0
- ✅ Budget released from source department projects

---

## Test Scenario 2: Same Department - Partial Allocation (Shortfall Exists)

### Objective
Test when source HOD cannot fully allocate, triggering SPG and donor approvals.

### Steps

#### Step 1: Create Cross-Utilization Request
1. Navigate to **Cross-Utilization Requests** page
2. Click **"Create Request"** button
3. Fill in the form:
   - **Request Type**: Internal (same department)
   - **Requesting Amount**: ₹30,00,000 (30 lakhs)
   - **Justification**: "Major system upgrade required"
   - **Priority**: High

#### Step 2: HOD Partial Allocation
1. Login as **HOD user** for the requesting department
2. Navigate to **Pending Approvals**
3. Find the cross-utilization request
4. Click **"Allocate Budget"**
5. Select available projects (assume limited availability):
   - Project A: ₹8,00,000
   - Project B: ₹7,00,000
   - **Total**: ₹15,00,000 (partial)
6. Click **"Approve with Partial Allocation"**

#### Expected Results After Step 2
- ⏳ Request status: **Pending** (moves to Level 2)
- 📊 Allocated: ₹15,00,000
- ⚠️ Shortfall: ₹15,00,000
- ➡️ Workflow advances to **Level 2: SPG**

#### Step 3: SPG Reviews and Approves
1. Login as **SPG user**
2. Navigate to **Pending Approvals**
3. Find the cross-utilization request
4. Review:
   - Requested amount: ₹30,00,000
   - HOD allocated: ₹15,00,000
   - Shortfall: ₹15,00,000
   - Available donor departments/projects shown
5. Click **"Approve Budget Reallocation"**

#### Expected Results After Step 3
- ⏳ Request status: **Pending** (moves to Level 3)
- ➡️ Workflow advances to **Level 3: Donor HODs**
- 📧 Notifications sent to HODs of donor departments

#### Step 4: Donor HOD(s) Approve
1. Login as **Donor HOD user** (different department)
2. Navigate to **Pending Approvals**
3. Find the cross-utilization request
4. Review:
   - Requesting department needs: ₹15,00,000
   - Your department can contribute from projects
5. Select donor projects to release budget:
   - Donor Project X: ₹10,00,000
   - Donor Project Y: ₹5,00,000
   - **Total**: ₹15,00,000
6. Click **"Approve & Release Budget"**

#### Expected Results After Step 4
- ✅ Request status: **Approved**
- ✅ Workflow completes
- ✅ Total allocated: ₹30,00,000
  - Source department: ₹15,00,000
  - Donor department: ₹15,00,000
- ✅ Shortfall: ₹0
- ✅ Budget movements recorded

---

## Test Scenario 3: Rejection Scenarios

### 3A: HOD Rejects Request
1. Login as **HOD user**
2. Navigate to pending cross-util request
3. Click **"Reject"**
4. Provide reason: "Insufficient justification"
5. Expected: Request status = **Rejected**, workflow ends

### 3B: SPG Rejects Request
1. Complete Step 1-2 from Scenario 2 (partial allocation)
2. Login as **SPG user**
3. Click **"Reject"**
4. Provide reason: "Budget reallocation not aligned with strategic priorities"
5. Expected: Request status = **Rejected**, workflow ends

### 3C: Donor HOD Rejects
1. Complete Steps 1-3 from Scenario 2
2. Login as **Donor HOD user**
3. Click **"Reject"**
4. Provide reason: "Cannot release budget from critical projects"
5. Expected: Request status = **Rejected**, workflow ends

---

## Verification Checklist

### UI Verification
- [ ] Request shows in **Cross-Utilization Requests** list
- [ ] Approval levels displayed correctly in workflow run
- [ ] Conditional steps (L2, L3) only appear when shortfall exists
- [ ] Budget allocation UI shows source and donor projects
- [ ] Approval chain visible with correct resolvers (Source HOD, SPG, Donor HODs)

### Data Verification
Check database tables:

```sql
-- View cross-util requests
SELECT id, requested_amount, allocated_amount, status
FROM cross_utilization_requests
WHERE id = '<request_id>';

-- View workflow run
SELECT id, status, current_step
FROM workflow_runs
WHERE entity_id = '<request_id>';

-- View approval steps
SELECT step_number, assigned_to_type, status, business_role_code
FROM workflow_run_steps
WHERE workflow_run_id = '<run_id>'
ORDER BY step_number;

-- View budget movements
SELECT source_type, destination_type, amount, status
FROM budget_movements
WHERE cross_util_request_id = '<request_id>';
```

### Workflow Logic Verification
- [ ] **Level 1 (HOD)** always executes
- [ ] **Level 2 (SPG)** only executes when shortfall > 0
- [ ] **Level 3 (Donor HODs)** only executes when shortfall > 0
- [ ] Workflow skips L2/L3 when full allocation in L1
- [ ] Correct resolver assignment:
  - L1: Source department HOD
  - L2: Organization-level SPG users
  - L3: HODs from donor departments

### Email/Notification Verification
- [ ] Requester receives confirmation on request creation
- [ ] HOD receives notification for L1 approval
- [ ] SPG receives notification when shortfall exists (L2)
- [ ] Donor HODs receive notification when shortfall exists (L3)
- [ ] Requester notified on final approval/rejection

---

## Common Issues & Troubleshooting

### Issue 1: Level 2/3 Not Triggering
**Symptom:** SPG/Donor levels don't appear even with shortfall

**Check:**
- Approval matrix `when` condition = "shortfall_exists"
- `allocated_amount < requested_amount` in database
- Workflow engine evaluating conditions correctly

**Fix:** Verify approval matrix configuration

### Issue 2: Wrong HOD Getting Notification
**Symptom:** HOD from wrong department receives approval request

**Check:**
- Resolver configuration in approval level
- Role mapping: User → Business Role (HOD) → Department
- Department context passed to workflow

**Fix:** Verify role mappings and resolver logic

### Issue 3: Donor Selection Not Working
**Symptom:** Cannot select donor projects or departments

**Check:**
- Projects have `available_budget > 0`
- Projects belong to different departments
- Budget movements API working

**Fix:** Verify budget availability and API endpoints

### Issue 4: Workflow Stuck
**Symptom:** Workflow not advancing after approval

**Check:**
- Workflow step status updated to "completed"
- Next step conditions evaluated
- Temporal workflow running

**Fix:** Check Temporal logs and workflow execution

---

## Test Data Setup Scripts

### Create Test Department
```sql
INSERT INTO departments (id, account_id, name, code)
VALUES
  (gen_random_uuid(), '<account_id>', 'Engineering', 'ENG'),
  (gen_random_uuid(), '<account_id>', 'Marketing', 'MKT');
```

### Create Test Projects with Budget
```sql
INSERT INTO aop_projects (id, account_id, department_id, name, allocated_budget, available_budget)
VALUES
  (gen_random_uuid(), '<account_id>', '<dept_id>', 'Infrastructure 2025', 5000000, 5000000),
  (gen_random_uuid(), '<account_id>', '<dept_id>', 'Platform Upgrade', 3000000, 3000000);
```

### Assign HOD Role
```sql
INSERT INTO role_maps (id, account_id, user_id, business_role_code, department_id)
VALUES (gen_random_uuid(), '<account_id>', '<user_id>', 'HOD', '<dept_id>');
```

---

## Success Criteria

### Functional Requirements Met
- ✅ Cross-utilization requests can be created
- ✅ Dynamic approval flow based on allocation
- ✅ Conditional steps (L2, L3) work correctly
- ✅ HOD can allocate from department projects
- ✅ SPG reviews budget reallocation
- ✅ Donor HODs approve releasing budget
- ✅ Budget movements tracked accurately

### User Experience
- ✅ Clear status indicators at each step
- ✅ Intuitive budget allocation interface
- ✅ Appropriate error messages
- ✅ Timely notifications
- ✅ Audit trail visible

### Performance
- ✅ Workflow advances within seconds after approval
- ✅ Budget calculations accurate
- ✅ No race conditions or deadlocks

---

## Next Steps After Testing

1. **Document Issues** - Log any bugs or unexpected behavior
2. **Gather Feedback** - Note UX improvements from testers
3. **Performance Testing** - Test with larger datasets
4. **Edge Cases** - Test boundary conditions (₹0, max amounts)
5. **Security Testing** - Verify permissions and authorization

---

## Support & Questions

For issues or questions during testing:
- Check workflow run logs in Temporal UI
- Review application logs for errors
- Verify approval matrix configuration
- Check role mappings and department assignments

**Happy Testing! 🚀**
