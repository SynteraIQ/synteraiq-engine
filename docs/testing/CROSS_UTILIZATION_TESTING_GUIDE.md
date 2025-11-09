# Cross-Utilization Proposal Testing Guide

## Overview
This guide provides step-by-step instructions for testing the cross-utilization workflow in the CapEx system.

## Quick Reference - Test Configuration

**Testing Department:** CEO Office (CEO_OFFICE)

**Source Projects (CEO Office):**
- CEO Surplus Budget (C100765) - ₹50 Cr available
- Discretionary Spend (C100764) - ₹47 Cr available

**Donor Departments (for shortfall scenarios):**
- IT Department - Enterprise IT Capex (C100096) - ₹63 Cr available
- FMS Department - Township Redevelopment (C100759) - ₹250 Cr available
- S & V Department - Body Scanners (C100758) - ₹317 Cr available

**Test Scenarios:**
1. **Full Allocation**: Request ₹20L → CEO HOD allocates fully → Approved (L1 only)
2. **Partial Allocation**: Request ₹60L → CEO HOD allocates ₹40L → SPG approves → IT HOD donates ₹20L → Approved (L1→L2→L3)
3. **Rejection**: Request rejected at L1, L2, or L3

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

### 3. Budget Setup - CEO Office Department
The following AOP projects are available in **CEO Office** department for testing:

**Project 1: CEO Surplus Budget** (C100765)
- Planned Budget: ₹50,00,00,000 (50 Crores)
- Available: ₹50,00,00,000 (fully available)
- Purpose: General surplus allocation

**Project 2: Discretionary Spend** (C100764)
- Planned Budget: ₹50,00,00,000 (50 Crores)
- Reserved: ₹3,00,00,000 (3 Crores)
- Available: ₹47,00,00,000 (47 Crores)
- Purpose: Discretionary departmental spending

**Total Available Budget in CEO Office**: ₹97 Crores

---

## Test Scenario 1: Same Department - Full Allocation (No Shortfall)

### Objective
Test when CEO Office HOD can fully allocate from their own department's projects.

### Steps

#### Step 1: Create Cross-Utilization Request
1. Navigate to **Cross-Utilization Requests** page
2. Click **"Create Request"** button
3. Fill in the form:
   - **Department**: CEO Office
   - **Request Type**: Internal (same department)
   - **Requesting Amount**: ₹20,00,000 (20 lakhs)
   - **Justification**: "Need budget for urgent infrastructure upgrade"
   - **Priority**: High

#### Step 2: CEO Office HOD Allocates Budget
1. Login as **HOD user** for CEO Office department
2. Navigate to **Pending Approvals** or **Workflow Runs**
3. Find the cross-utilization request
4. Click **"Allocate Budget"**
5. Select project(s) from CEO Office:
   - **CEO Surplus Budget (C100765)**: ₹12,00,000
   - **Discretionary Spend (C100764)**: ₹8,00,000
   - **Total**: ₹20,00,000 (full amount)
6. Click **"Approve & Allocate"**

#### Expected Results
- ✅ Request status: **Approved**
- ✅ Workflow completes (no Level 2/3 needed)
- ✅ Budget allocated: ₹20,00,000
- ✅ Shortfall: ₹0
- ✅ Budget released from CEO Office projects
- ✅ CEO Surplus Budget: ₹12L allocated
- ✅ Discretionary Spend: ₹8L allocated

---

## Test Scenario 2: Same Department - Partial Allocation (Shortfall Exists)

### Objective
Test when CEO Office HOD cannot fully allocate, triggering SPG and donor department approvals.

### Context
CEO Office HOD can only allocate a portion of the requested amount from their department's projects. The shortfall triggers multi-level approval workflow.

### Steps

#### Step 1: Create Cross-Utilization Request
1. Navigate to **Cross-Utilization Requests** page
2. Click **"Create Request"** button
3. Fill in the form:
   - **Department**: CEO Office
   - **Request Type**: Internal (same department)
   - **Requesting Amount**: ₹60,00,000 (60 lakhs / 6 Crores)
   - **Justification**: "Major system upgrade and infrastructure modernization required"
   - **Priority**: High

#### Step 2: CEO Office HOD Partial Allocation
1. Login as **HOD user** for CEO Office
2. Navigate to **Pending Approvals**
3. Find the cross-utilization request
4. Click **"Allocate Budget"**
5. HOD decides to partially allocate from CEO Office projects:
   - **CEO Surplus Budget (C100765)**: ₹25,00,000
   - **Discretionary Spend (C100764)**: ₹15,00,000
   - **Total Allocated**: ₹40,00,000 (partial)
   - **Shortfall Created**: ₹20,00,000 (60L requested - 40L allocated)
6. Click **"Approve with Partial Allocation"**

#### Expected Results After Step 2
- ⏳ Request status: **Pending** (moves to Level 2)
- 📊 Allocated by CEO HOD: ₹40,00,000
- ⚠️ Shortfall: ₹20,00,000
- ➡️ Workflow advances to **Level 2: SPG**
- 🔔 SPG users receive notification

#### Step 3: SPG Reviews and Approves
1. Login as **SPG user**
2. Navigate to **Pending Approvals**
3. Find the cross-utilization request
4. Review allocation details:
   - Requested amount: ₹60,00,000
   - CEO HOD allocated: ₹40,00,000
   - Shortfall: ₹20,00,000
   - Available donor departments/projects displayed:
     - **IT Department** - Enterprise IT Capex (C100096): ₹63 Cr available
     - **FMS Department** - Township Redevelopment (C100759): ₹250 Cr available
     - **S & V Department** - Body Scanners (C100758): ₹317 Cr available
5. Review justification and approve the budget reallocation
6. Click **"Approve Budget Reallocation"**

#### Expected Results After Step 3
- ⏳ Request status: **Pending** (moves to Level 3)
- ➡️ Workflow advances to **Level 3: Donor HODs**
- 📧 Notifications sent to HODs of potential donor departments (IT, FMS, S & V)

#### Step 4: Donor HOD(s) Approve and Release Budget
1. Login as **Donor HOD user** (e.g., IT Department HOD)
2. Navigate to **Pending Approvals**
3. Find the cross-utilization request from CEO Office
4. Review request details:
   - Requesting department: **CEO Office**
   - Amount needed: ₹20,00,000 (shortfall)
   - Justification: "Major system upgrade and infrastructure modernization"
   - Already allocated by CEO HOD: ₹40,00,000
5. Select donor projects from IT department to release budget:
   - **Enterprise IT Capex (C100096)**: ₹20,00,000
   - **Total Donor Contribution**: ₹20,00,000
6. Add donor approval notes: "Approved - Supporting cross-departmental infrastructure initiative"
7. Click **"Approve & Release Budget"**

#### Expected Results After Step 4
- ✅ Request status: **Approved**
- ✅ Workflow completes successfully
- ✅ Total allocated: ₹60,00,000 (100% fulfilled)
  - **CEO Office (Source)**: ₹40,00,000
    - CEO Surplus Budget: ₹25,00,000
    - Discretionary Spend: ₹15,00,000
  - **IT Department (Donor)**: ₹20,00,000
    - Enterprise IT Capex: ₹20,00,000
- ✅ Shortfall: ₹0 (fully resolved)
- ✅ Budget movements recorded in database
- ✅ All participants notified of final approval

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

### Existing Test Data (Pre-configured)

The system already has the following departments and projects configured:

**CEO Office Department:**
- Department Code: `CEO_OFFICE`
- Projects:
  - CEO Surplus Budget (C100765) - ₹50 Cr available
  - Discretionary Spend (C100764) - ₹47 Cr available

**IT Department:**
- Department Code: `IT`
- Projects:
  - Enterprise IT Capex (C100096) - ₹63 Cr available

**FMS Department:**
- Department Code: `FMS`
- Projects:
  - Township Redevelopment (C100759) - ₹250 Cr available

**S & V Department:**
- Department Code: `S_&_V`
- Projects:
  - Body Scanners for PESC Area (C100758) - ₹317 Cr available
  - CTX Machine for PESC Area (C100760) - ₹185 Cr available

### Verify Existing Data
```sql
-- Check CEO Office department and projects
SELECT
  d.name as department,
  p.name as project,
  p.project_no,
  py.planned,
  py.allocated_amount,
  py.reserved_amount,
  (py.planned - py.allocated_amount - py.reserved_amount - py.actuals_till_date) as available
FROM departments d
JOIN aop_projects p ON d.id = p.department_id
JOIN aop_project_years py ON p.id = py.project_id
WHERE d.code = 'CEO_OFFICE' AND p.deleted_at IS NULL;
```

### Assign HOD Role (if not already assigned)
```sql
-- Assign HOD role for CEO Office
INSERT INTO role_maps (id, account_id, user_id, business_role_code, department_id)
VALUES (gen_random_uuid(), '<account_id>', '<user_id>', 'HOD',
  (SELECT id FROM departments WHERE code = 'CEO_OFFICE'));

-- Assign HOD role for IT Department
INSERT INTO role_maps (id, account_id, user_id, business_role_code, department_id)
VALUES (gen_random_uuid(), '<account_id>', '<it_hod_user_id>', 'HOD',
  (SELECT id FROM departments WHERE code = 'IT'));
```

### Assign SPG Role
```sql
-- Assign SPG role (organization level - no department)
INSERT INTO role_maps (id, account_id, user_id, business_role_code, department_id)
VALUES (gen_random_uuid(), '<account_id>', '<spg_user_id>', 'SPG', NULL);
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
