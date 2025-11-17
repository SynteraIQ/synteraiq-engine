# Cross-Utilization Proposal Testing Guide

## ⚠️ ARCHITECTURE CHANGE (2025-11-16)

**IMPORTANT**: The cross-util approval matrix system has been simplified:

### What Changed:
1. **Single Matrix Per Playbook**: Only ONE cross-util approval matrix allowed per playbook (was: 4 matrices for different amount ranges)
2. **No Amount Ranges**: Cross-util matrices no longer require `amount_min` or `amount_max` fields
3. **Universal Application**: The single cross-util matrix applies to ALL cross-util requests regardless of shortfall amount
4. **Simplified Configuration**: Easier to set up and test

### Configuration Example:
```json
{
  "name": "Cross-Utilization Approvals",
  "conditions": {
    "workflow_type": "cross_utilization",
    "is_budgeted": true
    // NO amount_min or amount_max fields!
  },
  "approval_levels": [
    {"level": 1, "business_role_code": "HOD"},
    {"level": 2, "business_role_code": "SPG"},
    {"level": 3, "business_role_code": "HOD"}
  ]
}
```

### Impact on Testing:
- ✅ Simpler setup - create just one cross-util matrix instead of four
- ✅ No need to test different amount ranges for cross-util matrices
- ✅ System will prevent creating duplicate cross-util matrices
- ✅ All test scenarios below still work with the single matrix

### Migration:
If you have multiple cross-util matrices configured:
1. Delete all but one cross-util matrix
2. Remove `amount_min` and `amount_max` from the remaining matrix's conditions (optional but recommended)
3. The system will now use this single matrix for ALL cross-util requests

---

## 🎯 Current Testing Status (Updated: 2025-01-09)

### ✅ Completed Setup (Ready)

**1. Permission System Cleanup (v3.0.0)**
- ✅ Reduced from 86 to 45 permissions
- ✅ Removed 30 unimplemented permissions (workflows, knowledge, templates)
- ✅ Removed 11 READ permissions (now public to authenticated users)
- ✅ Updated all routers to remove READ permission checks
- ✅ Fixed naming: `admin.playbook.seed` → `playbook.seed`
- ✅ Single source of truth: `permissions.json` only

**2. Test Users Created (16 users, Password: Test@1234)**

| Email | Name | Intended Role |
|-------|------|---------------|
| roja.rani@gmrgroup.in | Roja Rani | System Admin (existing) |
| aditya.reddy@gmrgroup.in | Aditya Reddy | CEO |
| priya.sharma@gmrgroup.in | Priya Sharma | EVP |
| rahul.kumar@gmrgroup.in | Rahul Kumar | DCEO |
| meera.patel@gmrgroup.in | Meera Patel | VP - Finance |
| vikram.singh@gmrgroup.in | Vikram Singh | VP - Operations |
| suresh.nair@gmrgroup.in | Suresh Nair | GM - Engineering |
| kavita.desai@gmrgroup.in | Kavita Desai | GM - IT |
| amit.verma@gmrgroup.in | Amit Verma | HOD - Engineering |
| deepa.iyer@gmrgroup.in | Deepa Iyer | HOD - IT |
| anand.krishnan@gmrgroup.in | Anand Krishnan | SPG Member |
| neha.gupta@gmrgroup.in | Neha Gupta | SPG Member |
| rajesh.menon@gmrgroup.in | Rajesh Menon | Initiator/Employee |
| sneha.pillai@gmrgroup.in | Sneha Pillai | Initiator/Employee |
| admin.rbac@gmrgroup.in | RBAC Admin | RBAC Administrator |
| auditor@gmrgroup.in | Audit User | Viewer/Auditor |

**3. Business Roles Already Created (7 roles)**
- ✅ CEO
- ✅ EVP
- ✅ DCEO
- ✅ VP
- ✅ GM
- ✅ HOD
- ✅ SPG

---

### ⏳ Completed (To Resume Tomorrow)

**1. Create 7 Platform Roles through UI**

Login as: **roja.rani@gmrgroup.in** (has account-admin role with system.admin permission)

Create these roles (Name, Description, Permissions):

**Role 1: System Admin**
- Name: System Admin
- Description: Full system administration access - grants all permissions
- Permissions: (1)
  - system.admin

**Role 2: RBAC Administrator**
- Name: RBAC Administrator
- Description: Manage platform roles, permissions, and user role assignments
- Permissions: (9)
  - user.create, user.update, user.delete
  - role.create, role.update, role.delete, role.assign
  - core.business_role.create, core.business_role.update, core.business_role.delete

**Role 3: Approver**
- Name: Approver
- Description: Can approve or reject CapEx proposals
- Permissions: (1)
  - capex.approval.approve

**Role 4: HOD Approver**
- Name: HOD Approver
- Description: Can approve or reject CapEx proposals as HOD
- Permissions: (1)
  - capex.approval.approve

**Role 5: SPG Member**
- Name: SPG Member
- Description: Strategic Planning Group - review and approve high-value proposals
- Permissions: (1)
  - capex.approval.approve

**Role 6: Initiator**
- Name: Initiator
- Description: Can create and submit CapEx proposals
- Permissions: (4)
  - capex.proposal.create, capex.proposal.update
  - capex.proposal.delete, capex.proposal.submit

**Role 7: Viewer**
- Name: Viewer
- Description: Read-only access for viewing and auditing
- Permissions: (2)
  - audit.read, audit.export

  **Role 8: SPG Admin**
- Name: Viewer
- Description: Read-only access for viewing and auditing
- Permissions: (2)
  - audit.read, audit.export

---

**2. Assign Platform Roles to Users**

| User | Platform Role |
|------|---------------|
| roja.rani@gmrgroup.in | System Admin |
| admin.rbac@gmrgroup.in | RBAC Administrator |
| aditya.reddy@gmrgroup.in (CEO) | Approver |
| priya.sharma@gmrgroup.in (EVP) | Approver |
| rahul.kumar@gmrgroup.in (DCEO) | Approver |
| meera.patel@gmrgroup.in (VP Finance) | Approver |
| vikram.singh@gmrgroup.in (VP Ops) | Approver |
| suresh.nair@gmrgroup.in (GM Eng) | Approver |
| kavita.desai@gmrgroup.in (GM IT) | Approver |
| amit.verma@gmrgroup.in (HOD Eng) | HOD Approver |
| deepa.iyer@gmrgroup.in (HOD IT) | HOD Approver |
| anand.krishnan@gmrgroup.in | SPG Member |
| neha.gupta@gmrgroup.in | SPG Member |
| rajesh.menon@gmrgroup.in | Initiator |
| sneha.pillai@gmrgroup.in | Initiator |
| auditor@gmrgroup.in | Viewer |

---

**3. Map Business Roles to Users with Department Context**

Using Business Role API or UI:

**CEO Level (Account-wide):**
- Map: aditya.reddy → CEO role (no department)

**EVP Level (Account-wide):**
- Map: priya.sharma → EVP role (no department)

**DCEO Level (Account-wide):**
- Map: rahul.kumar → DCEO role (no department)

**VP Level (Account-wide):**
- Map: meera.patel → VP role (no department)
- Map: vikram.singh → VP role (no department)

**GM Level (Account-wide):**
- Map: suresh.nair → GM role (no department)
- Map: kavita.desai → GM role (no department)

**HOD Level (Department-specific):**
- Map: amit.verma → HOD role + Engineering Department
- Map: deepa.iyer → HOD role + IT Department
- (Note: Need to create departments first if they don't exist)

**SPG Level (Account-wide):**
- Map: anand.krishnan → SPG role (no department)
- Map: neha.gupta → SPG role (no department)

---

**4. Create/Verify Approval Matrices**

Two matrices needed (use existing or create new):

**Matrix A: CatchAll (>₹10L Budgeted)**
- Name: CatchAll
- Workflow Type: Budgeted
- Amount Range: ₹10,00,000+
- Levels:
  1. GM (Business Role: GM, SLA: 24h)
  2. VP (Business Role: VP, SLA: 24h)
  3. CEO (Business Role: CEO, SLA: 24h)

**Matrix B: Same Dept Cross-Util (₹0-50L)**
- Name: Same Dept Cross-Util
- Workflow Type: Cross-Utilization
- Amount Range: ₹0 - ₹50,00,000
- Levels:
  1. Source HOD (Business Role: HOD, Resolver: requesting_department, When: Always)
  2. SPG (Business Role: SPG, Resolver: account, When: Shortfall Exists)
  3. Donor HODs (Business Role: HOD, Resolver: donor_departments, When: Shortfall Exists)

---

**5. Verify Department and Budget Setup**

Ensure these exist from AOP upload:
- CEO Office Department (with projects C100765, C100764)
- IT Department (with project C100096)
- Engineering Department
- Other departments as needed

---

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
1. **Regular Budgeted Proposal**: Request ₹20L (budgeted) → GM → VP → CEO approval chain
2. **Cross-Util + Regular Approval**: Request ₹60L → **Phase 1: Budget Assembly** (CEO HOD ₹40L → SPG → IT HOD ₹20L) → **Phase 2: Regular Approval** (GM → VP → CEO)
3. **Rejection**: Request rejected at any level

## Prerequisites

### 1. Approval Matrix Setup

Two approval matrices are required for testing:

#### A. Regular Budgeted Approval Matrix

**Name:** CatchAll (>₹10L Budgeted)

**Workflow Type:** Budgeted

**Amount Range:** ₹10,00,000+ (>₹10L)

**Approval Levels:**
- **Level 1: GM** (General Manager)
  - Business Role: GM
  - SLA: 24 hours
  - Purpose: Reviews budget allocation from AOP projects

- **Level 2: VP** (Vice President)
  - Business Role: VP
  - SLA: 24 hours
  - Purpose: Strategic alignment and budget approval

- **Level 3: CEO** (Chief Executive Officer)
  - Business Role: CEO
  - SLA: 24 hours
  - Purpose: Final authorization for large budgeted proposals

#### B. Cross-Utilization Approval Matrix

**Name:** Cross-Utilization Approvals

**Workflow Type:** Cross-Utilization

**Amount Range:** None (applies to ALL cross-util requests)

⚠️ **IMPORTANT CHANGE (2025-11-16)**: Cross-util approval matrices no longer use amount ranges. A single cross-util matrix per playbook applies to ALL cross-utilization requests regardless of shortfall amount.

**Configuration:**
```json
{
  "name": "Cross-Utilization Approvals",
  "conditions": {
    "workflow_type": "cross_utilization",
    "is_budgeted": true
  },
  "approval_levels": [...]
}
```

**Approval Levels:**
- **Level 1: Source HOD**
  - Business Role: HOD
  - SLA: 48 hours
  - Resolver: requesting_department
  - When: Always
  - Purpose: Allocates budget from source department projects

- **Level 2: SPG** (Strategic Planning Group)
  - Business Role: SPG
  - SLA: 48 hours
  - Resolver: account (organization level)
  - When: Shortfall Exists
  - Purpose: Reviews and approves budget reallocation when HOD cannot fulfill

- **Level 3: Donor HODs**
  - Business Role: HOD
  - SLA: 72 hours
  - Resolver: donor_departments
  - When: Shortfall Exists
  - Purpose: HODs from donor departments approve releasing their budget

**Key Points:**
- ✅ Only ONE cross-util matrix allowed per playbook
- ✅ No amount_min or amount_max fields required
- ✅ Applies to all cross-util requests (₹5L, ₹10L, ₹50L, etc.)
- ✅ Simplifies configuration and testing

### 2. User Setup
Ensure the following users exist with proper role mappings:

**For Regular Budgeted Workflow (Scenario 1):**
- **Requester User** - Employee in CEO Office department
- **GM User** - Has GM business role (organization level)
- **VP User** - Has VP business role (organization level)
- **CEO User** - Has CEO business role (organization level)

**For Cross-Utilization + Regular Workflow (Scenario 2 - Both Phases):**

*Phase 1 - Budget Assembly:*
- **Requester User** - Employee in CEO Office department
- **CEO Office HOD** - Has HOD business role for CEO Office department
- **SPG User** - Has SPG business role (organization level)
- **IT Department HOD** - Has HOD business role for IT department (donor department)

*Phase 2 - Proposal Approval:*
- **GM User** - Has GM business role (organization level)
- **VP User** - Has VP business role (organization level)
- **CEO User** - Has CEO business role (organization level)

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

## Test Scenario 1: Regular Budgeted Proposal (Standard Workflow)

### Objective
Test the **standard budgeted approval workflow** when requesting budget from department's own AOP projects. This follows the regular GM → VP → CEO approval chain (CatchAll matrix for >₹10L).

### Why This Is Important
When a department has sufficient budget in their own AOP projects, this is a **regular budgeted proposal**, NOT cross-utilization. Cross-utilization only applies when there's a shortfall requiring budget from other departments.

### Approval Matrix Used
**CatchAll** (>₹10L Budgeted)
- Level 1: GM (24 hours)
- Level 2: VP (24 hours)
- Level 3: CEO (24 hours)

### Steps

#### Step 1: Create Budgeted Proposal
1. Navigate to **CapEx Proposals** page
2. Click **"Create Proposal"** button
3. Fill in the form:
   - **Proposal Type**: Budgeted
   - **Department**: CEO Office
   - **Amount**: ₹20,00,000 (20 lakhs)
   - **Link to AOP Project**: Select **CEO Surplus Budget (C100765)** or **Discretionary Spend (C100764)**
   - **Title**: "Infrastructure Modernization Project"
   - **Justification**: "Upgrade critical infrastructure for improved efficiency"
   - **Priority**: High
   - **Fiscal Year**: 2025
4. Click **"Submit for Approval"**

#### Step 2: GM Approves (Level 1)
1. Login as **GM user** (suresh.nair@gmrgroup.in or kavita.desai@gmrgroup.in)
2. Navigate to **Pending Approvals**
3. Find the proposal "Infrastructure Modernization Project"
4. Review:
   - Amount: ₹20,00,000
   - Linked to: CEO Surplus Budget (C100765)
   - Budget available: ₹50 Cr
   - Justification and details
5. Add approval notes: "Approved - Budget available in AOP"
6. Click **"Approve"**

#### Expected Results After Step 2
- ⏳ Proposal status: **Pending** (moves to Level 2)
- ➡️ Workflow advances to **Level 2: VP**
- 🔔 VP receives notification

#### Step 3: VP Approves (Level 2)
1. Login as **VP user** (meera.patel@gmrgroup.in or vikram.singh@gmrgroup.in)
2. Navigate to **Pending Approvals**
3. Find the proposal
4. Review GM's approval and proposal details
5. Add approval notes: "Approved - Strategic alignment confirmed"
6. Click **"Approve"**

#### Expected Results After Step 3
- ⏳ Proposal status: **Pending** (moves to Level 3)
- ➡️ Workflow advances to **Level 3: CEO**
- 🔔 CEO receives notification

#### Step 4: CEO Final Approval (Level 3)
1. Login as **CEO user** (aditya.reddy@gmrgroup.in)
2. Navigate to **Pending Approvals**
3. Find the proposal
4. Review complete approval chain (GM → VP)
5. Add final approval notes: "Approved - Authorized for execution"
6. Click **"Approve"**

#### Expected Results After Step 4
- ✅ Proposal status: **Approved**
- ✅ Workflow completes successfully
- ✅ Budget allocated: ₹20,00,000 from CEO Surplus Budget
- ✅ AOP project budget reserved/allocated
- ✅ Complete approval chain: GM → VP → CEO
- ✅ All participants notified of final approval
- ✅ Proposal ready for execution

### Key Learnings
- ✅ Regular budgeted proposals use standard approval matrices (GM/VP/CEO)
- ✅ Budget allocated from department's own AOP projects
- ✅ No cross-utilization workflow needed when budget is available in-house
- ✅ Three-level approval for amounts >₹10L

---

## Test Scenario 2: Cross-Utilization + Regular Approval (Two-Phase Workflow)

### Objective
Test the **complete two-phase workflow** for cross-utilization proposals:
- **Phase 1**: Cross-utilization budget assembly (HOD → SPG → Donor HODs)
- **Phase 2**: Regular proposal approval (GM → VP → CEO)

### Context
CEO Office HOD can only allocate ₹40L from their department's projects. The ₹20L shortfall triggers cross-utilization workflow to get budget from IT department. Once the ₹60L budget is fully assembled, the proposal goes through standard approval workflow.

### Steps

### **PHASE 1: Cross-Utilization Budget Assembly**

#### Phase 1 - Step 1: Create Cross-Utilization Request
1. Navigate to **Cross-Utilization Requests** page
2. Click **"Create Request"** button
3. Fill in the form:
   - **Department**: CEO Office
   - **Request Type**: Internal (same department)
   - **Requesting Amount**: ₹60,00,000 (60 lakhs / 6 Crores)
   - **Justification**: "Major system upgrade and infrastructure modernization required"
   - **Priority**: High

#### Phase 1 - Step 2: CEO Office HOD Partial Allocation
1. Login as **HOD user** for CEO Office (amit.verma@gmrgroup.in - if mapped to CEO Office)
2. Navigate to **Pending Approvals**
3. Find the cross-utilization request
4. Click **"Allocate Budget"**
5. HOD decides to partially allocate from CEO Office projects:
   - **CEO Surplus Budget (C100765)**: ₹25,00,000
   - **Discretionary Spend (C100764)**: ₹15,00,000
   - **Total Allocated**: ₹40,00,000 (partial)
   - **Shortfall Created**: ₹20,00,000 (60L requested - 40L allocated)
6. Click **"Approve with Partial Allocation"**

#### Expected Results After Phase 1 - Step 2
- ⏳ Request status: **Pending** (moves to Level 2)
- 📊 Allocated by CEO HOD: ₹40,00,000
- ⚠️ Shortfall: ₹20,00,000
- ➡️ Workflow advances to **Level 2: SPG**
- 🔔 SPG users receive notification

#### Phase 1 - Step 3: SPG Reviews and Approves
1. Login as **SPG user & SPG Admin** (anand.krishnan@gmrgroup.in or neha.gupta@gmrgroup.in)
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

#### Expected Results After Phase 1 - Step 3
- ⏳ Request status: **Pending** (moves to Level 3)
- ➡️ Workflow advances to **Level 3: Donor HODs**
- 📧 Notifications sent to HODs of potential donor departments (IT, FMS, S & V)

#### Phase 1 - Step 4: Donor HOD(s) Approve and Release Budget
1. Login as **Donor HOD user** (deepa.iyer@gmrgroup.in - IT Department HOD)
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

#### Expected Results After Phase 1 - Step 4 (Budget Assembly Complete)
- ✅ **Phase 1 Complete**: Budget assembly finished
- ✅ Total budget assembled: ₹60,00,000 (100% fulfilled)
  - **CEO Office (Source)**: ₹40,00,000
    - CEO Surplus Budget: ₹25,00,000
    - Discretionary Spend: ₹15,00,000
  - **IT Department (Donor)**: ₹20,00,000
    - Enterprise IT Capex: ₹20,00,000
- ✅ Shortfall: ₹0 (fully resolved)
- ✅ Budget movements recorded in database
- ⏳ **Phase 2 begins**: Proposal now enters regular approval workflow
- ➡️ Workflow advances to **GM (General Manager)** for proposal approval
- 🔔 GM receives notification

---

### **PHASE 2: Regular Proposal Approval**

Now that the ₹60L budget has been assembled from multiple sources (cross-utilization phase complete), the **proposal itself** must go through the standard budgeted approval chain for amounts >₹10L.

**Approval Matrix:** CatchAll (>₹10L Budgeted)
- Level 1: GM (24 hours)
- Level 2: VP (24 hours)
- Level 3: CEO (24 hours)

#### Phase 2 - Step 5: GM Approves Proposal
1. Login as **GM user** (suresh.nair@gmrgroup.in or kavita.desai@gmrgroup.in)
2. Navigate to **Pending Approvals**
3. Find the cross-utilization proposal "Major system upgrade and infrastructure modernization"
4. Review:
   - Amount: ₹60,00,000
   - Budget source: ₹40L from CEO Office + ₹20L from IT Department
   - Cross-util allocation: Approved (Phase 1 complete)
   - Justification and project details
5. Add approval notes: "Approved - Budget assembled via cross-utilization, proposal justified"
6. Click **"Approve"**

#### Expected Results After Phase 2 - Step 5
- ⏳ Proposal status: **Pending** (moves to VP)
- ➡️ Workflow advances to **Level 2: VP**
- 🔔 VP receives notification

#### Phase 2 - Step 6: VP Approves Proposal
1. Login as **VP user** (meera.patel@gmrgroup.in or vikram.singh@gmrgroup.in)
2. Navigate to **Pending Approvals**
3. Find the proposal
4. Review:
   - GM's approval
   - Cross-departmental budget allocation (CEO Office + IT)
   - Strategic alignment
5. Add approval notes: "Approved - Strategic initiative with cross-departmental support"
6. Click **"Approve"**

#### Expected Results After Phase 2 - Step 6
- ⏳ Proposal status: **Pending** (moves to CEO)
- ➡️ Workflow advances to **Level 3: CEO**
- 🔔 CEO receives notification

#### Phase 2 - Step 7: CEO Final Approval
1. Login as **CEO user** (aditya.reddy@gmrgroup.in)
2. Navigate to **Pending Approvals**
3. Find the proposal
4. Review complete approval chain:
   - **Phase 1**: Cross-util budget assembly (CEO HOD → SPG → IT HOD)
   - **Phase 2**: Proposal approvals (GM → VP → CEO)
   - Total budget: ₹60L from two departments
5. Add final approval notes: "Approved - Cross-departmental initiative authorized for execution"
6. Click **"Approve"**

#### Expected Results After Phase 2 - Step 7 (FINAL)
- ✅ **Proposal status: APPROVED** (both phases complete)
- ✅ **Phase 1 Complete**: Budget assembled via cross-utilization
- ✅ **Phase 2 Complete**: Proposal approved via standard workflow
- ✅ Complete approval chain:
  - **Budget Assembly**: CEO HOD → SPG → IT HOD (donor)
  - **Proposal Approval**: GM → VP → CEO
- ✅ Total budget approved: ₹60,00,000
  - CEO Office: ₹40,00,000
  - IT Department: ₹20,00,000 (donor)
- ✅ All participants notified of final approval
- ✅ Proposal ready for execution

### Key Learnings - Two-Phase Workflow
- ✅ **Phase 1 (Cross-Utilization)**: Assembles budget from multiple departments
  - HOD allocates from source department
  - SPG approves budget reallocation strategy
  - Donor HODs approve releasing their budget
  - Output: Fully assembled budget from multiple sources
- ✅ **Phase 2 (Regular Approval)**: Approves the proposal itself
  - GM reviews the proposal with assembled budget
  - VP confirms strategic alignment
  - CEO gives final authorization
  - Output: Approved proposal ready for execution
- ✅ Cross-utilization proposals require **BOTH** workflows to complete
- ✅ Regular budgeted proposals (Scenario 1) only need Phase 2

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
INSERT INTO role_maps (id, account_id, user_id, business_role_id, department_id, created_at, updated_at)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',  -- gmrgroup account_id
  '<user_id>',
  (SELECT id FROM business_roles WHERE code = 'HOD' AND account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'),
  (SELECT id FROM departments WHERE code = 'CEO_OFFICE' AND account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'),
  NOW(),
  NOW()
);

-- Assign HOD role for IT Department
INSERT INTO role_maps (id, account_id, user_id, business_role_id, department_id, created_at, updated_at)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  '<it_hod_user_id>',
  (SELECT id FROM business_roles WHERE code = 'HOD' AND account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'),
  (SELECT id FROM departments WHERE code = 'IT' AND account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'),
  NOW(),
  NOW()
);
```

### Assign SPG Role
```sql
-- Assign SPG role (organization level - no department)
INSERT INTO role_maps (id, account_id, user_id, business_role_id, department_id, created_at, updated_at)
VALUES (
  gen_random_uuid(),
  '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1',
  '<spg_user_id>',
  (SELECT id FROM business_roles WHERE code = 'SPG' AND account_id = '85a6e5c9-26f8-4f92-971e-db0cbb9b77a1'),
  NULL,  -- Organization level
  NOW(),
  NOW()
);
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
