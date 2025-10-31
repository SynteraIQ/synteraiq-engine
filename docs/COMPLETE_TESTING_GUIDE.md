# Complete CapEx Testing Guide 🧪

**Date:** 2025-10-30
**Purpose:** End-to-end testing from users to proposals
**Status:** Ready for testing

---

## 📋 Testing Flow Overview

```
1. Users & Roles Setup
   ↓
2. Platform Configuration
   ↓
3. AOP Upload
   ↓
4. Approval Matrix Setup
   ↓
5. Create Proposal (No Cross-Util)
   ↓
6. Create Proposal (Internal Cross-Util)
   ↓
7. Create Proposal (External Cross-Util)
   ↓
8. Approve/Reject Flow
   ↓
9. Budget Tracking Verification
   ↓
10. Audit Trail Verification
```

---

## 1️⃣ Users & Roles Setup

### Step 1.1: Create Business Roles

**Navigate to:** `/{slug}/settings/business-roles` or Business Roles Management

**Create the following business roles:**

| Code | Name | Description | Can Approve |
|------|------|-------------|-------------|
| EMPLOYEE | Employee | General Employee | No |
| HOD | Head of Department | Department Head | Yes |
| SPG | Strategic Planning Group | Strategic Planning Member | Yes |
| GM | General Manager | General Manager | Yes |
| VP | Vice President | Vice President | Yes |
| CEO | Chief Executive Officer | CEO | Yes |

**How to create:**
1. Click "Create Business Role"
2. Fill in:
   - **Code:** Uppercase code (e.g., HOD)
   - **Name:** Display name (e.g., Head of Department)
   - **Description:** Role description (optional)
   - **Can Approve:** Whether this role can approve proposals
3. Save

**Auto-filled by backend:**
- **Scope:** Defaults to "account" (account-level role)
- **Category:** Defaults to "approval" (used in workflows)

**Note:** You don't need to enter scope or category - they're auto-set!

**Important:**
- **Codes must be unique** and match what approval matrix uses
- **Levels determine approval hierarchy** (higher = more authority)
- **SPG role is special** - used for cross-utilization allocation

**✅ Verification:**
- [ ] All 6 business roles created
- [ ] Codes are uppercase (EMPLOYEE, HOD, SPG, GM, VP, CEO)
- [ ] Can Approve is correct for each role
- [ ] Scope auto-set to "account" (verify in backend)
- [ ] Category auto-set to "approval" (verify in backend)
- [ ] No duplicate codes

---

### Step 1.2: Create Users

**Navigate to:** `/{slug}/settings/users` or User Management

**Create the following test users:**

| Name | Email | Role |
|------|-------|------|
| Rajesh Kumar | rajesh.kumar@test.com | Proposal Creator |
| Priya Sharma | priya.sharma@test.com | HOD |
| Amit Patel | amit.patel@test.com | SPG Member |
| Suresh Reddy | suresh.reddy@test.com | General Manager |
| Kavita Singh | kavita.singh@test.com | Vice President |
| Vikram Rao | vikram.rao@test.com | CEO |

**How to create:**
1. Click "Add User"
2. Fill in: Name, Email
3. Save

---

### Step 1.3: Assign Business Roles to Users

**Navigate to:** User Business Roles management

**Assign roles to users:**

| User | Business Role | Department | Notes |
|------|---------------|------------|-------|
| Rajesh Kumar | Employee | AERO | Can create proposals |
| Priya Sharma | HOD | AERO | Head of Department |
| Amit Patel | SPG | SPG | Strategic Planning |
| Suresh Reddy | GM | AERO | General Manager |
| Kavita Singh | VP | AERO | Vice President |
| Vikram Rao | CEO | Executive | Chief Executive |

**How to assign:**
1. Go to user profile
2. Click "Assign Business Role"
3. Select: Business Role, Department
4. Save

**✅ Verification:**
- [ ] All 6 users created
- [ ] All business roles assigned
- [ ] Each user has correct department

---

### Step 1.4: Platform Roles (Permissions)

**Navigate to:** Role & Permissions management

**Assign platform permissions:**

| User | Platform Role | Permissions |
|------|---------------|-------------|
| Rajesh | Proposal Creator | capex.proposal.create, capex.proposal.read |
| Priya | Department HOD | capex.proposal.*, capex.project.read |
| Amit | SPG Admin | capex.*, budget.* |
| Suresh | Approver | capex.proposal.approve, capex.proposal.read |
| Kavita | Approver | capex.proposal.approve, capex.proposal.read |
| Vikram | Admin | *.* (all permissions) |

**✅ Verification:**
- [ ] All users have correct permissions
- [ ] Test login for each user
- [ ] Verify menu items visible based on permissions

---

## 2️⃣ Platform Configuration

### Step 2.1: Create Departments

**Navigate to:** `/{slug}/settings/departments`

**Create departments with codes:**

| Department Name | Code | Description |
|----------------|------|-------------|
| Aeronautical | AERO | Aeronautical Operations |
| Engineering | ENGG | Engineering Department |
| IT | IT | Information Technology |
| Finance | FIN | Finance Department |
| Admin | ADMN | Administration |

**How to create:**
1. Click "Add Department"
2. Fill: Name, Code, Description
3. Save

**✅ Verification:**
- [ ] All 5 departments created
- [ ] Each has a unique code
- [ ] Codes are uppercase (AERO, ENGG, etc.)

---

### Step 2.2: Create Playbook (Optional)

**Navigate to:** `/{slug}/playbooks`

**Create CapEx Playbook:**
- Name: "CapEx 2025"
- Code: "capex-2025"
- Description: "Capital Expenditure for FY 2025"

**✅ Verification:**
- [ ] Playbook created
- [ ] Accessible by users

---

## 3️⃣ AOP Upload

### Step 3.1: Prepare AOP Excel

**Create Excel with these columns:**

| Project No | Project Name | Department | Type | Nature | Priority | FY2025 Planned | Category | Location | WBS Number | MYTP | IO/WBS Issued |
|------------|--------------|------------|------|--------|----------|----------------|----------|----------|------------|------|---------------|
| AERO-2025-001 | MLCP | AERO | CapEx | New | High | 200 | Infrastructure | Terminal 1 | WBS-001 | Yes | Yes |
| AERO-2025-002 | Security System | AERO | CapEx | Upgrade | Medium | 150 | Security | Terminal 2 | WBS-002 | Yes | No |
| IT-2025-001 | ERP System | IT | CapEx | New | Critical | 300 | Software | HQ | WBS-003 | Yes | Yes |
| ENGG-2025-001 | Runway Repair | ENGG | CapEx | Maintenance | High | 500 | Infrastructure | Runway 1 | WBS-004 | No | Yes |

**Important:**
- Values in **Lakhs** (L)
- All required fields filled
- Valid department codes

---

### Step 3.2: Upload AOP

**Navigate to:** `/{slug}/finance/capex/aop`

**Upload steps:**
1. Click "Upload AOP"
2. Select fiscal year: 2025
3. Choose Excel file
4. Click "Upload"
5. Wait for processing

**Expected result:**
```
✅ Upload successful
✅ 4 projects imported
✅ Budget allocations created
✅ No errors
```

**✅ Verification:**
- [ ] Upload shows "Success" status
- [ ] All 4 projects visible in list
- [ ] Click each project → Sidebar shows ALL fields:
  - [ ] Project No (auto-generated: AERO-2025-001)
  - [ ] Fiscal Year (2025)
  - [ ] Department, Type, Nature, Priority
  - [ ] Category, Location
  - [ ] WBS: IO/WBS Issued (✓ Yes or ✗ No)
  - [ ] WBS Number
  - [ ] Planning: MYTP (✓ Yes or ✗ No)
  - [ ] Currency (INR)
  - [ ] Budget metrics

---

### Step 3.3: Verify Budget Allocations

**API Endpoint:** `GET /api/v1/finance/budget/allocations?fiscal_year=2025`

**Or in UI (if implemented):** `/{slug}/finance/budget/allocations`

**Check:**
- [ ] Budget allocations created for each project
- [ ] Available budget = Planned budget
- [ ] Allocated = 0
- [ ] Reserved = 0

**SQL Verification (Optional):**
```sql
SELECT
  ap.project_no,
  ap.name,
  ba.total as total_budget,
  ba.allocated_amount,
  ba.reserved,
  ba.available_budget
FROM aop_projects ap
JOIN budget_allocations ba ON ba.aop_project_id = ap.id
WHERE ap.fiscal_year = 2025;
```

---

## 4️⃣ Approval Matrix Setup

### Step 4.1: Create Approval Matrix

**Navigate to:** `/{slug}/finance/capex/approval-matrices`

**Create matrix: "Standard CapEx Approval"**

**Approval Levels:**

```json
{
  "name": "Standard CapEx Approval (0-50L)",
  "department_id": null,
  "fiscal_year": 2025,
  "conditions": {
    "amount_min": 0,
    "amount_max": 5000000,
    "is_budgeted": true
  },
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "HOD",
      "sla_hours": 24,
      "can_delegate": true
    }
  ]
},
{
  "name": "Standard CapEx Approval (50L-1Cr)",
  "department_id": null,
  "fiscal_year": 2025,
  "conditions": {
    "amount_min": 5000001,
    "amount_max": 10000000,
    "is_budgeted": true
  },
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "HOD",
      "sla_hours": 24,
      "can_delegate": true
    },
    {
      "level": 2,
      "business_role_code": "GM",
      "sla_hours": 48,
      "can_delegate": true
    }
  ]
},
{
  "name": "Standard CapEx Approval (1Cr-1.5Cr)",
  "department_id": null,
  "fiscal_year": 2025,
  "conditions": {
    "amount_min": 10000001,
    "amount_max": 15000000,
    "is_budgeted": true
  },
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "HOD",
      "sla_hours": 24,
      "can_delegate": true
    },
    {
      "level": 2,
      "business_role_code": "GM",
      "sla_hours": 48,
      "can_delegate": true
    },
    {
      "level": 3,
      "business_role_code": "VP",
      "sla_hours": 72,
      "can_delegate": false
    }
  ]
},
{
  "name": "Standard CapEx Approval (>1.5Cr)",
  "department_id": null,
  "fiscal_year": 2025,
  "conditions": {
    "amount_min": 15000001,
    "amount_max": null,
    "is_budgeted": true
  },
  "approval_levels": [
    {
      "level": 1,
      "business_role_code": "HOD",
      "sla_hours": 24,
      "can_delegate": true
    },
    {
      "level": 2,
      "business_role_code": "GM",
      "sla_hours": 48,
      "can_delegate": true
    },
    {
      "level": 3,
      "business_role_code": "VP",
      "sla_hours": 72,
      "can_delegate": false
    },
    {
      "level": 4,
      "business_role_code": "CEO",
      "sla_hours": 120,
      "can_delegate": false
    }
  ]
}
```

**Note:** All amounts are in absolute rupees (₹). Examples:
- `5000000` = ₹50 Lakhs
- `10000000` = ₹1 Crore
- `15000000` = ₹1.5 Crores

**How to create:**
1. Click "Create Approval Matrix"
2. Fill name, fiscal year
3. Add approval levels one by one
4. Save

**✅ Verification:**
- [ ] Matrix created
- [ ] 4 levels configured
- [ ] Dual hierarchy (proposal + cross-util) set up
- [ ] Amount ranges correct

---

## 5️⃣ Create Proposal (No Cross-Util)

### Test Case 5.1: Simple Proposal Within Budget

**Login as:** Rajesh Kumar (rajesh.kumar@test.com)

**Navigate to:** `/{slug}/finance/capex/proposals`

**Create proposal:**

| Field | Value |
|-------|-------|
| Proposal Name | "New Parking Equipment" |
| Department | AERO |
| AOP Project | MLCP (AERO-2025-001) |
| Amount | ₹30 Lakhs |
| Priority | Medium |
| Category | Budgeted |
| Justification | "Required for capacity increase" |

**Steps:**
1. Click "Create Proposal"
2. Fill all fields
3. Select AOP project: MLCP
4. Enter amount: 30 (in Lakhs)
5. No cross-utilization needed (amount < available)
6. Click "Save as Draft"
7. Verify proposal saved
8. Click "Submit"

**Expected:**
```
✅ Proposal number auto-generated: AERO-2025-001
✅ Budget reserved: ₹30L
✅ Workflow created
✅ Steps visible:
   1. Initiator: Submit (Completed ✓)
   2. HOD Approval (Pending)
   3. GM Approval (Pending)
```

**✅ Verification:**
- [ ] Proposal created with auto number
- [ ] Status: Pending Approval
- [ ] Workflow visible in sidebar
- [ ] Budget reserved (check budget allocation)
- [ ] Available budget reduced by ₹30L

**Check Budget:**
```
MLCP Project:
  Total: ₹200L
  Allocated: ₹0
  Reserved: ₹30L
  Available: ₹170L
```

---

## 6️⃣ Create Proposal (Internal Cross-Util)

### Test Case 6.1: Internal Cross-Utilization

**Login as:** Rajesh Kumar

**Create proposal:**

| Field | Value |
|-------|-------|
| Proposal Name | "Additional Security Cameras" |
| Department | AERO |
| AOP Project | Security System (₹150L available) |
| Amount | ₹180 Lakhs |
| Priority | High |

**Steps:**
1. Click "Create Proposal"
2. Select project: Security System (₹150L)
3. Enter amount: 180 (Lakhs)
4. **Alert shows:** "Budget Shortfall: ₹30L"
5. **Options appear:**
   - Internal Cross-Util (same department)
   - External Cross-Util (other departments)
6. **Select:** Internal Cross-Util
7. **Dialog opens:** Select projects from same department
8. **Select:** MLCP project (₹170L available)
9. **Allocate:** ₹30L from MLCP
10. Click "Save & Continue"
11. Click "Submit"

**Expected Workflow:**
```
✅ Proposal submitted
✅ Workflow steps:
   1. Initiator: Submit (Completed ✓)
   2. Cross-Util: SPG Internal (Pending) ← Auto-complete
   3. HOD Approval (Pending)
   4. GM Approval (Pending)
```

**✅ Verification:**
- [ ] Proposal created
- [ ] Shortfall detected: ₹30L
- [ ] Internal cross-util selected
- [ ] Budget reserved from MLCP: ₹30L
- [ ] SPG step auto-completed (internal)
- [ ] Waiting for HOD approval

**Check Budgets:**
```
Security System:
  Available: ₹150L → All reserved for proposal

MLCP:
  Reserved: ₹30L (for cross-util) + ₹30L (previous) = ₹60L
  Available: ₹140L
```

---

## 7️⃣ Create Proposal (External Cross-Util)

### Test Case 7.1: External Cross-Utilization

**Login as:** Rajesh Kumar

**Create proposal:**

| Field | Value |
|-------|-------|
| Proposal Name | "Emergency Runway Lighting" |
| Department | AERO |
| AOP Project | Security System (₹0 available now) |
| Amount | ₹200 Lakhs |
| Priority | Critical |

**Steps:**
1. Click "Create Proposal"
2. Select project: Security System (₹0 available)
3. Enter amount: 200 Lakhs
4. **Alert:** "Shortfall: ₹200L"
5. **Select:** External Cross-Util
6. Fill justification
7. Click "Submit"

**Expected Workflow:**
```
✅ Proposal submitted
✅ Cross-util request created
✅ Workflow steps:
   1. Initiator: Submit (Completed ✓)
   2. Initiator HOD: Approve Request (Pending) ← Priya
   3. SPG: Allocate Budget (Placeholder)
   4. [Dynamic HOD approvals will be injected]
   5. [Main proposal approvals after]
```

**✅ Verification:**
- [ ] Proposal created
- [ ] Cross-util request created
- [ ] Workflow has Initiator HOD step
- [ ] SPG placeholder step visible
- [ ] Waiting for Priya (HOD) to approve request

---

## 8️⃣ Approval Flow Testing

### Step 8.1: Initiator HOD Approves Cross-Util Request

**Login as:** Priya Sharma (priya.sharma@test.com)

**Navigate to:** `/{slug}/finance/capex/approvals`

**Should see:**
- Approval for "Emergency Runway Lighting"
- Step: "Initiator HOD: Approve Cross-Util Request"

**Actions:**
1. Click approval
2. Review request details
3. Click "Approve"
4. Add note: "Approved for critical safety"
5. Submit

**Expected:**
```
✅ Initiator HOD approved
✅ Step completed
✅ Next: SPG to allocate budget
```

---

### Step 8.2: SPG Allocates Budget

**Login as:** Amit Patel (amit.patel@test.com)

**Navigate to:** `/{slug}/finance/capex/cross-utilization/[request-id]`

**Should see:**
- Cross-util request details
- Requested: ₹200L
- Button: "Allocate Budget"

**Actions:**
1. Click "Allocate Budget"
2. **Select projects from ANY department:**
   - IT ERP System: ₹100L
   - ENGG Runway Repair: ₹100L
3. Fill amounts:
   - IT: ₹100L
   - ENGG: ₹100L
   - Total: ₹200L ✓
4. Click "Save Allocations"

**Expected:**
```
✅ Allocations saved
✅ Budget reserved from donor projects
✅ Workflow updated: Dynamic HOD steps injected
✅ New steps:
   - IT HOD: Approve ₹100L (Pending)
   - ENGG HOD: Approve ₹100L (Pending)
```

**✅ Verification:**
- [ ] Allocations saved
- [ ] Budget reserved from IT and ENGG
- [ ] Workflow shows new steps for donor HODs
- [ ] SPG step completed

---

### Step 8.3: Donor HODs Approve

**Create donor HOD users if needed:**
- IT HOD: it.hod@test.com
- ENGG HOD: engg.hod@test.com

**Login as:** IT HOD

**Navigate to:** `/{slug}/finance/capex/approvals`

**Approve:**
1. See approval: "Approve ₹100L from IT ERP System"
2. Review details
3. Click "Approve"
4. Submit

**Repeat for:** ENGG HOD

**Expected:**
```
✅ Both donor HODs approved
✅ Budget transferred from donor projects
✅ Cross-utilization complete
✅ Main proposal approvals begin
✅ Next: AERO HOD approval (Priya)
```

---

### Step 8.4: Main Proposal Approvals

**Login as:** Priya Sharma (priya.sharma@test.com)

**Approve main proposal:**
1. See approval: "Emergency Runway Lighting - HOD Approval"
2. Review
3. Approve

**Login as:** Suresh Reddy (suresh.reddy@test.com)

**Approve:**
1. See approval: "Emergency Runway Lighting - GM Approval"
2. Review
3. Approve

**Expected:**
```
✅ All approvals complete
✅ Proposal status: Approved
✅ Budget allocated (not just reserved)
✅ Receiver project gets budget from donors
```

---

## 9️⃣ Budget Tracking Verification

### Check Final Budget State

**Navigate to:** `/{slug}/finance/capex/aop`

**Verify budgets:**

**AERO Projects:**
```
Security System (Receiver):
  Total: ₹150L
  Allocated: ₹200L (₹150L original + ₹100L from cross-util)
  Available: ₹0
```

**IT Project (Donor):**
```
ERP System:
  Total: ₹300L
  Allocated: ₹100L (to AERO)
  Available: ₹200L
```

**ENGG Project (Donor):**
```
Runway Repair:
  Total: ₹500L
  Allocated: ₹100L (to AERO)
  Available: ₹400L
```

**✅ Verification:**
- [ ] Receiver project got budget
- [ ] Donor projects reduced
- [ ] All calculations correct
- [ ] No negative budgets

---

### Check Budget Movements

**SQL Query:**
```sql
SELECT
  cbm.movement_type,
  cbm.from_entity_name,
  cbm.to_entity_name,
  cbm.amount,
  cbm.reason,
  cbm.performed_at
FROM capex_budget_movements cbm
WHERE cbm.proposal_id = '<proposal_id>'
ORDER BY cbm.performed_at;
```

**Expected movements:**
1. `create` - Proposal created
2. `reserve` - Budget reserved
3. `transfer_out` - From IT ERP (₹100L)
4. `transfer_in` - To Security System (₹100L)
5. `transfer_out` - From ENGG Runway (₹100L)
6. `transfer_in` - To Security System (₹100L)
7. `allocate` - Final allocation

**✅ Verification:**
- [ ] All movements recorded
- [ ] Audit trail complete
- [ ] Before/after amounts correct

---

## 🔟 Rejection Flow Testing

### Test Case 10.1: Reject at HOD Level

**Create new proposal:**
- Amount: ₹40L
- Within budget

**Submit proposal**

**Login as:** HOD

**Reject:**
1. See approval
2. Click "Reject"
3. Reason: "Budget reallocated to higher priority"
4. Submit

**Expected:**
```
✅ Proposal rejected
✅ Status: Rejected
✅ Budget reservation released
✅ Available budget restored
```

**✅ Verification:**
- [ ] Proposal status: Rejected
- [ ] Reserved budget released
- [ ] Available budget = Original amount
- [ ] Budget movement recorded (release)

---

### Test Case 10.2: Reject Cross-Util at Donor HOD

**Create external cross-util proposal**

**SPG allocates budget**

**Login as:** Donor HOD

**Reject:**
1. See donor HOD approval
2. Click "Reject"
3. Reason: "Budget needed for own department"
4. Submit

**Expected:**
```
✅ Cross-util allocation rejected
✅ Budget reservation released from donor
✅ Cross-util request still pending
✅ SPG can re-allocate from other projects
```

**✅ Verification:**
- [ ] Allocation rejected
- [ ] Budget released from donor project
- [ ] Request still active
- [ ] Can re-allocate

---

## 1️⃣1️⃣ Sidebar Display Verification

### Check ALL Excel Fields Display

**For each project, verify sidebar shows:**

**Basic Information:**
- [ ] Project No (AERO-2025-001)
- [ ] Project Name
- [ ] Description
- [ ] Department (AERO)
- [ ] Fiscal Year (2025)
- [ ] Type (CapEx)
- [ ] Nature (New)
- [ ] Priority (High) - with badge

**Additional Fields:**
- [ ] Category (Infrastructure)
- [ ] Location (Terminal 1) - with pin icon

**WBS Information Section:**
- [ ] IO/WBS Issued (✓ Yes with green check OR ✗ No with gray X)
- [ ] WBS Number (WBS-001)

**Planning Section:**
- [ ] Covered in MYTP (✓ Yes OR ✗ No)
- [ ] Currency (INR) - with currency icon

**Budget Metrics:**
- [ ] Total Budget
- [ ] Planned
- [ ] Actuals
- [ ] Balance

**Metadata:**
- [ ] Created date
- [ ] Updated date

---

## 1️⃣2️⃣ Complete Test Checklist

### Setup Phase
- [ ] 6 business roles created (EMPLOYEE, HOD, SPG, GM, VP, CEO)
- [ ] 6 users created
- [ ] Business roles assigned to users
- [ ] Platform roles assigned
- [ ] 5 departments created with codes
- [ ] Playbook created
- [ ] Approval matrix configured

### AOP Phase
- [ ] Excel prepared with all fields
- [ ] AOP uploaded successfully
- [ ] 4 projects imported
- [ ] All fields visible in sidebar
- [ ] Budget allocations created

### Simple Proposal
- [ ] Proposal created within budget
- [ ] Auto number generated (DEPT-YYYY-XXX)
- [ ] Workflow created
- [ ] Budget reserved
- [ ] HOD approval works
- [ ] GM approval works
- [ ] Proposal approved
- [ ] Budget allocated

### Internal Cross-Util
- [ ] Shortfall detected
- [ ] Internal option works
- [ ] Project selector shows same dept
- [ ] Budget allocated internally
- [ ] SPG step auto-completed
- [ ] Approvals flow correctly

### External Cross-Util
- [ ] External cross-util requested
- [ ] Initiator HOD approval
- [ ] SPG sees all projects
- [ ] SPG allocates from multiple depts
- [ ] Dynamic HOD steps injected
- [ ] Donor HODs approve/reject
- [ ] Budget transferred
- [ ] Receiver gets budget
- [ ] Main approvals continue
- [ ] Final approval completes

### Rejection Flow
- [ ] HOD rejection releases budget
- [ ] Donor HOD rejection works
- [ ] Budget movements recorded

### Budget Tracking
- [ ] All budgets accurate
- [ ] Movements recorded
- [ ] Audit trail complete
- [ ] No negative budgets

### UI/UX
- [ ] Sidebar shows ALL 21 fields
- [ ] Icons display correctly
- [ ] Checkmarks for booleans
- [ ] Budget indicators work
- [ ] No console errors
- [ ] Responsive on mobile

---

## 🎯 Success Criteria

**All tests must pass:**
✅ Users and roles configured
✅ AOP upload successful
✅ Approval matrix works
✅ Simple proposals approved
✅ Internal cross-util works
✅ External cross-util works
✅ Rejections work
✅ Budget tracking accurate
✅ Audit trail complete
✅ UI displays all fields
✅ No errors in console
✅ No database errors

---

## 📊 Test Results Template

```
Test Date: _____________
Tester: _____________

SETUP: ✅ / ❌
AOP UPLOAD: ✅ / ❌
SIMPLE PROPOSAL: ✅ / ❌
INTERNAL CROSS-UTIL: ✅ / ❌
EXTERNAL CROSS-UTIL: ✅ / ❌
REJECTION FLOW: ✅ / ❌
BUDGET TRACKING: ✅ / ❌
UI DISPLAY: ✅ / ❌

OVERALL: ✅ PASS / ❌ FAIL

Notes:
_________________________________
_________________________________
```

---

## 🚨 Common Issues & Fixes

**Issue: Budget not reserving**
- Check: Budget allocations exist
- Fix: Run AOP upload again

**Issue: Workflow not creating**
- Check: Approval matrix exists
- Fix: Create approval matrix

**Issue: HOD step not showing**
- Check: User has HOD business role
- Fix: Assign business role

**Issue: Cross-util not working**
- Check: Budget allocations exist for donor projects
- Fix: Verify budget_allocations table

**Issue: Sidebar not showing fields**
- Check: API returns all fields
- Fix: Verify get_project_with_details endpoint

---

**READY TO TEST!** 🚀

Follow this guide step by step for complete validation!

