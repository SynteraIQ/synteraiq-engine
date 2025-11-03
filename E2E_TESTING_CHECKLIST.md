# CapEx System - End-to-End Testing Checklist

**Date:** November 3, 2025
**Duration:** 1 Day (8 hours)
**Objective:** Prove all core CapEx workflows function correctly through UI

---

## 📋 Testing Timeline

| Time | Phase | Duration | Status |
|------|-------|----------|--------|
| 9:00 - 10:00 | **Setup Phase** | 1 hour | ⏳ |
| 10:00 - 11:00 | **AOP Upload** | 1 hour | ⏳ |
| 11:00 - 12:30 | **Budgeted Proposals** | 1.5 hours | ⏳ |
| 12:30 - 13:30 | _Lunch Break_ | 1 hour | - |
| 13:30 - 14:30 | **Unbudgeted Proposals** | 1 hour | ⏳ |
| 14:30 - 15:30 | **Cross-Util (Same Dept)** | 1 hour | ⏳ |
| 15:30 - 17:00 | **Cross-Util (Across Dept)** | 1.5 hours | ⏳ |
| 17:00 - 17:30 | **Validation & Documentation** | 30 min | ⏳ |

---

## 🎯 PHASE 1: SETUP (1 hour)

### 1.1 Business Roles Configuration ⏱️ 10 min

**Goal:** Define organizational hierarchy for approvals

**Steps:**
1. Navigate to: Settings → Business Roles
2. Verify/Create roles in order:
   - **HOD** (Head of Department)
   - **VP** (Vice President)
   - **EVP** (Executive Vice President)
   - **CFO** (Chief Financial Officer)
   - **CEO** (Chief Executive Officer)

**Expected Result:**
- ✅ All 5 business roles visible
- ✅ Each role has clear description
- ✅ Hierarchy: HOD → VP → EVP → CFO → CEO

**Screenshot:** `01_business_roles.png`

---

### 1.2 Users Setup ⏱️ 15 min

**Goal:** Create test users across different levels

**Test Users Required:**

| Name | Email | Business Role | Department | Purpose |
|------|-------|---------------|------------|---------|
| Rajesh Kumar | rajesh@test.com | HOD | Engineering | Dept approver |
| Priya Sharma | priya@test.com | VP | Engineering | VP approver |
| Amit Patel | amit@test.com | HOD | Finance | Donor dept HOD |
| Sanjay Gupta | sanjay@test.com | CFO | Finance | CFO approver |
| Ravi Reddy | ravi@test.com | HOD | IT | Another dept HOD |

**Steps:**
1. Navigate to: Settings → Users
2. For each user:
   - Click "Add User"
   - Enter: Name, Email, Business Role
   - Assign to Department
   - Activate user

**Expected Result:**
- ✅ 5 users created successfully
- ✅ Each user assigned to correct business role
- ✅ Each user mapped to department
- ✅ All users show "Active" status

**Screenshot:** `02_users_list.png`

---

### 1.3 Departments Setup ⏱️ 10 min

**Goal:** Create organizational structure

**Departments Required:**

| Department | Parent | Budget Holder | Purpose |
|------------|--------|---------------|---------|
| Engineering | - | Yes | Main requester |
| Finance | - | Yes | Budget donor |
| IT | - | Yes | Another requester |

**Steps:**
1. Navigate to: Settings → Departments
2. For each department:
   - Click "Add Department"
   - Enter: Name, Code
   - Assign HOD (from users created)
   - Mark as "Budget Holder"

**Expected Result:**
- ✅ 3 departments created
- ✅ Each has HOD assigned
- ✅ All marked as budget holders
- ✅ Departments visible in dropdown

**Screenshot:** `03_departments.png`

---

### 1.4 Approval Matrix Configuration ⏱️ 25 min

**Goal:** Define approval rules for different amount ranges

**Matrices Required:**

#### Matrix 1: Small (₹0 - ₹5 Lacs)
- **Conditions:**
  - Amount Min: ₹0
  - Amount Max: ₹5,00,000
  - Category: Budgeted
  - Priority: 100
- **Approval Levels:**
  - Level 1: HOD (SLA: 24h)

#### Matrix 2: Medium (₹5 - ₹25 Lacs)
- **Conditions:**
  - Amount Min: ₹5,00,001
  - Amount Max: ₹25,00,000
  - Category: Budgeted
  - Priority: 90
- **Approval Levels:**
  - Level 1: HOD (SLA: 24h)
  - Level 2: VP (SLA: 48h)

#### Matrix 3: Large (₹25 Lacs - ₹1 Cr)
- **Conditions:**
  - Amount Min: ₹25,00,001
  - Amount Max: ₹1,00,00,000
  - Category: Budgeted
  - Priority: 80
- **Approval Levels:**
  - Level 1: HOD (SLA: 24h)
  - Level 2: VP (SLA: 48h)
  - Level 3: CFO (SLA: 72h)

#### Matrix 4: Very Large (> ₹1 Cr)
- **Conditions:**
  - Amount Min: ₹1,00,00,001
  - Category: Budgeted
  - Priority: 70
- **Approval Levels:**
  - Level 1: HOD (SLA: 24h)
  - Level 2: VP (SLA: 48h)
  - Level 3: CFO (SLA: 72h)
  - Level 4: CEO (SLA: 96h)

#### Matrix 5: Unbudgeted (All Amounts)
- **Conditions:**
  - Category: Unbudgeted
  - Priority: 60
- **Approval Levels:**
  - Level 1: HOD (SLA: 24h)
  - Level 2: VP (SLA: 48h)
  - Level 3: CFO (SLA: 72h)
  - Level 4: CEO (SLA: 96h)

**Steps:**
1. Navigate to: CapEx → Approval Matrix
2. For each matrix:
   - Click "Create Matrix"
   - Enter: Name, Description
   - Set Conditions (amount range, category)
   - Set Priority
   - Add Approval Levels:
     - Click "Add Level"
     - Select Business Role
     - Set SLA Hours
   - Save

**Expected Result:**
- ✅ 5 approval matrices created
- ✅ No overlapping ranges for same category
- ✅ Each level has correct business role
- ✅ Priority order correct (higher = checked first)
- ✅ All matrices show "Active" status

**Screenshot:** `04_approval_matrices.png`

**Validation:**
- View each matrix detail
- Confirm levels are in correct order
- Check SLA hours are set

---

## 🎯 PHASE 2: AOP UPLOAD (1 hour)

### 2.1 Prepare AOP Excel File ⏱️ 15 min

**Goal:** Create realistic AOP data for FY2025

**Excel Template:** `AOP_FY2025_Test.xlsx`

**Data to Include:**

| Department | Project Name | Total Budget | Allocated | Description |
|------------|--------------|--------------|-----------|-------------|
| Engineering | Infrastructure Upgrade | ₹50,00,000 | ₹50,00,000 | Server & network upgrade |
| Engineering | Dev Tools License | ₹10,00,000 | ₹10,00,000 | Annual licenses |
| Finance | ERP Enhancement | ₹30,00,000 | ₹30,00,000 | SAP modules |
| IT | Security Tools | ₹20,00,000 | ₹20,00,000 | Firewall & monitoring |
| IT | Cloud Migration | ₹40,00,000 | ₹40,00,000 | AWS infrastructure |

**Total Budget:** ₹1,50,00,000 (₹1.5 Cr)

**Steps:**
1. Open Excel template
2. Fill in data for 5 projects
3. Ensure columns match:
   - Department
   - Project Code
   - Project Name
   - Category
   - Total Budget
   - Q1, Q2, Q3, Q4 allocation
4. Save as: `AOP_FY2025_Test.xlsx`

**Expected Result:**
- ✅ File has 5 projects
- ✅ All required columns present
- ✅ No blank required fields
- ✅ Budget numbers are realistic

---

### 2.2 Upload AOP File ⏱️ 20 min

**Goal:** Import AOP data into system

**Steps:**
1. Navigate to: CapEx → AOP Projects
2. Click "Upload AOP"
3. Select fiscal year: **2025**
4. Upload file: `AOP_FY2025_Test.xlsx`
5. Wait for validation
6. Review validation results
7. Confirm upload

**Expected Result:**
- ✅ File validates successfully
- ✅ 5 projects imported
- ✅ No validation errors
- ✅ Upload status: "Completed"

**Screenshot:** `05_aop_upload_success.png`

---

### 2.3 Verify AOP Projects ⏱️ 25 min

**Goal:** Confirm all projects imported correctly

**Verification Checklist:**

For **each project** (5 total):

1. **Basic Info:**
   - ✅ Project name correct
   - ✅ Department assigned
   - ✅ Budget amount correct
   - ✅ Fiscal year = 2025

2. **Budget Allocation:**
   - ✅ Total budget = sum of quarters
   - ✅ Available budget = total
   - ✅ Reserved budget = 0
   - ✅ Utilized budget = 0

3. **Project Details:**
   - ✅ Description populated
   - ✅ Category set
   - ✅ Status = "Active"

**Steps:**
1. Navigate to: CapEx → AOP Projects
2. Click on each project
3. Verify fields against checklist
4. Take screenshot of each project detail page

**Expected Result:**
- ✅ All 5 projects show correct data
- ✅ Total system budget = ₹1.5 Cr
- ✅ All available for proposal linking
- ✅ No data corruption

**Screenshots:**
- `06_aop_project_engineering_1.png`
- `07_aop_project_engineering_2.png`
- `08_aop_project_finance.png`
- `09_aop_project_it_1.png`
- `10_aop_project_it_2.png`

---

## 🎯 PHASE 3: BUDGETED PROPOSALS (1.5 hours)

### 3.1 Small Amount Proposal (₹3 Lacs) ⏱️ 20 min

**Test Case:** HOD approval only

**Scenario:**
- Department: Engineering
- Amount: ₹3,00,000
- AOP Project: Infrastructure Upgrade
- Expected Approvers: 1 (HOD only)

**Steps:**

1. **Create Proposal:**
   - Navigate to: CapEx → Proposals
   - Click "Create Proposal"
   - Fill form:
     - **Title:** "New Workstations for Team"
     - **Department:** Engineering
     - **Category:** Budgeted
     - **Amount:** ₹3,00,000
     - **Currency:** INR (Lacs)
     - **Priority:** Medium
     - **AOP Project:** Infrastructure Upgrade
     - **Description:** "Purchase 10 new workstations for development team"
     - **Justification:** "Current workstations are 5 years old"
   - Save as Draft

2. **Add Attachments:**
   - Click "Add Attachment"
   - Upload: Quotation PDF
   - Upload: Technical specs
   - Verify 2 attachments added

3. **Review & Submit:**
   - Click "Submit for Approval"
   - Verify proposal locked
   - Verify workflow triggered

4. **Check Workflow:**
   - Navigate to: Workflow → My Tasks
   - Verify workflow created
   - Check approval levels generated
   - Expected: 1 level (HOD)

5. **Login as Rajesh (HOD):**
   - Navigate to: Workflow → Pending Approvals
   - Find proposal in list
   - Click on proposal
   - Review details
   - Click "Approve"
   - Add comment: "Approved - budget available"

6. **Verify Approval:**
   - Login back as submitter
   - Check proposal status = "Approved"
   - Check workflow status = "Completed"
   - Verify AOP project budget:
     - Reserved: ₹3,00,000
     - Available: ₹47,00,000

**Expected Result:**
- ✅ Proposal created in draft
- ✅ Attachments uploaded
- ✅ Submit triggers workflow
- ✅ Only 1 approval level (HOD)
- ✅ HOD can see in pending list
- ✅ Approval completes workflow
- ✅ Budget reserved correctly
- ✅ Status changes: Draft → Pending → Approved

**Screenshots:**
- `11_proposal_create_small.png`
- `12_proposal_workflow_1_level.png`
- `13_hod_approval_screen.png`
- `14_proposal_approved.png`
- `15_budget_reserved.png`

---

### 3.2 Medium Amount Proposal (₹15 Lacs) ⏱️ 25 min

**Test Case:** HOD + VP approval

**Scenario:**
- Department: Engineering
- Amount: ₹15,00,000
- AOP Project: Dev Tools License
- Expected Approvers: 2 (HOD → VP)

**Steps:**

1. **Create Proposal:**
   - Title: "Annual Software Licenses"
   - Department: Engineering
   - Category: Budgeted
   - Amount: ₹15,00,000
   - AOP Project: Dev Tools License
   - Description: "JetBrains, GitHub, AWS licenses for 50 developers"

2. **Submit for Approval:**
   - Save and Submit
   - Verify workflow has 2 levels

3. **Level 1 - HOD Approval:**
   - Login as: Rajesh (HOD)
   - Find proposal in pending
   - Review: Budget, Justification
   - Action: **Approve**
   - Comment: "Essential tools - Approved"
   - Verify workflow moves to Level 2

4. **Level 2 - VP Approval:**
   - Login as: Priya (VP)
   - Find proposal in pending
   - Review: All details, HOD comments
   - Action: **Approve**
   - Comment: "Standard annual expense - Approved"

5. **Verify Completion:**
   - Proposal status = "Approved"
   - Workflow status = "Completed"
   - Both approval steps show "Completed"
   - Budget reserved from Dev Tools License project

**Expected Result:**
- ✅ 2 approval levels generated
- ✅ Sequential approval (HOD first, then VP)
- ✅ VP cannot approve until HOD approves
- ✅ Each approver sees only their step
- ✅ Comments captured at each level
- ✅ Final status: Approved
- ✅ Budget updated correctly

**Screenshots:**
- `16_proposal_medium_2_levels.png`
- `17_hod_approved_vp_pending.png`
- `18_vp_approval_screen.png`
- `19_workflow_completed_2_levels.png`

---

### 3.3 Large Amount Proposal (₹40 Lacs) ⏱️ 30 min

**Test Case:** HOD + VP + CFO approval

**Scenario:**
- Department: IT
- Amount: ₹40,00,000
- AOP Project: Cloud Migration
- Expected Approvers: 3 (HOD → VP → CFO)

**Steps:**

1. **Create Proposal:**
   - Title: "AWS Cloud Migration - Phase 1"
   - Department: IT
   - Amount: ₹40,00,000
   - AOP Project: Cloud Migration
   - Description: "Migrate 20 applications to AWS"

2. **Submit & Track:**
   - Submit for approval
   - Verify 3 approval levels
   - Note proposal number for tracking

3. **Level 1 - HOD (Ravi):**
   - Login as IT HOD
   - Approve with comment

4. **Level 2 - VP (Priya):**
   - Login as VP
   - Approve with comment
   - Verify CFO step now active

5. **Level 3 - CFO (Sanjay):**
   - Login as CFO
   - Review complete approval chain
   - See all previous approvers' comments
   - Approve final level

6. **Verify Completion:**
   - All 3 levels completed
   - TAT (Turnaround Time) calculated
   - Budget movements recorded
   - Audit trail complete

**Expected Result:**
- ✅ 3 approval levels enforced
- ✅ Strict sequential flow
- ✅ Each approver sees previous approvals
- ✅ TAT calculated correctly
- ✅ Complete audit trail
- ✅ Email notifications at each step
- ✅ Budget reserved: ₹40L from Cloud Migration

**Screenshots:**
- `20_proposal_large_3_levels.png`
- `21_approval_chain_progress.png`
- `22_cfo_final_approval.png`
- `23_completed_3_level_workflow.png`

---

### 3.4 Rejection Scenario ⏱️ 15 min

**Test Case:** VP rejects, proposal returns to creator

**Scenario:**
- Department: Engineering
- Amount: ₹8,00,000
- Action: VP Rejects

**Steps:**

1. **Create Proposal:**
   - Title: "Unnecessary Expense Test"
   - Amount: ₹8,00,000
   - Submit for approval

2. **HOD Approves:**
   - Login as HOD
   - Approve (moves to VP)

3. **VP Rejects:**
   - Login as VP
   - Action: **Reject**
   - Reason: "Not aligned with Q4 priorities"
   - Confirm rejection

4. **Verify:**
   - Proposal status = "Rejected"
   - Workflow status = "Cancelled"
   - Creator receives notification
   - Budget NOT reserved
   - Proposal unlocked for editing

5. **Resubmit (Optional):**
   - Login as creator
   - Edit proposal (update justification)
   - Resubmit
   - New workflow created
   - Starts from Level 1 again

**Expected Result:**
- ✅ VP can reject at any level
- ✅ Rejection stops workflow immediately
- ✅ Creator notified with reason
- ✅ No budget impact
- ✅ Proposal can be edited and resubmitted
- ✅ Audit trail shows rejection

**Screenshots:**
- `24_vp_rejection_screen.png`
- `25_rejected_proposal_status.png`
- `26_resubmit_workflow.png`

---

## 🎯 PHASE 4: UNBUDGETED PROPOSALS (1 hour)

### 4.1 Unbudgeted Proposal (₹12 Lacs) ⏱️ 30 min

**Test Case:** Emergency/unplanned expense

**Scenario:**
- Department: Engineering
- Amount: ₹12,00,000
- Category: **Unbudgeted**
- No AOP project linked
- Expected: HOD → VP → CFO → CEO (full chain)

**Steps:**

1. **Create Proposal:**
   - Title: "Emergency Server Replacement"
   - Department: Engineering
   - Category: **Unbudgeted**
   - Amount: ₹12,00,000
   - **AOP Project:** None (leave blank)
   - Description: "Critical production server failed"
   - Justification: "Cannot wait for next AOP cycle - business impact"
   - Attach: Failure report, quotes

2. **Submit:**
   - Save and Submit
   - Verify workflow has 4 levels (all roles)
   - No AOP project linkage

3. **Level 1 - HOD:**
   - Approve with urgency note

4. **Level 2 - VP:**
   - Approve - acknowledges emergency

5. **Level 3 - CFO:**
   - Approve - confirms budget availability

6. **Level 4 - CEO:**
   - Final approval - strategic decision
   - Approve

7. **Verify:**
   - Status: Approved
   - 4-level approval completed
   - No AOP budget impact
   - Marked as "unbudgeted" expense
   - Separate tracking for finance

**Expected Result:**
- ✅ Can create without AOP project
- ✅ All 4 levels enforced (stricter for unbudgeted)
- ✅ No AOP budget reservation
- ✅ Separate tracking for finance team
- ✅ Complete audit trail for compliance
- ✅ CEO approval mandatory

**Screenshots:**
- `27_unbudgeted_proposal.png`
- `28_unbudgeted_4_levels.png`
- `29_ceo_approval_final.png`
- `30_unbudgeted_approved.png`

---

### 4.2 Unbudgeted Rejection by CFO ⏱️ 20 min

**Test Case:** CFO rejects due to no budget provision

**Scenario:**
- Department: IT
- Amount: ₹25,00,000
- Unbudgeted
- CFO rejects

**Steps:**

1. Create unbudgeted proposal for ₹25L
2. HOD approves
3. VP approves
4. **CFO Rejects:**
   - Reason: "No budget provision available this quarter"
   - "Please include in next AOP cycle"
5. Verify rejection stops workflow
6. CEO never sees the proposal
7. Creator notified

**Expected Result:**
- ✅ CFO can block unbudgeted expenses
- ✅ Workflow stops at rejection point
- ✅ CEO step never triggered
- ✅ Clear communication to creator

**Screenshots:**
- `31_cfo_rejects_unbudgeted.png`
- `32_workflow_stopped_at_cfo.png`

---

### 4.3 Budget Comparison Report ⏱️ 10 min

**Test Case:** View budgeted vs unbudgeted spend

**Steps:**
1. Navigate to: CapEx → Reports
2. Select: Budget Utilization Report
3. Filter: FY 2025
4. View breakdown:
   - Budgeted proposals: Total, count
   - Unbudgeted proposals: Total, count
   - Budget reserved from AOP
   - Unbudgeted spend (separate)

**Expected Result:**
- ✅ Clear separation of budgeted/unbudgeted
- ✅ AOP budget tracking accurate
- ✅ Unbudgeted total visible
- ✅ Finance can track both types

**Screenshot:** `33_budget_report.png`

---

## 🎯 PHASE 5: CROSS-UTIL (SAME DEPT) (1 hour)

### 5.1 Setup: Create Budget Shortfall ⏱️ 15 min

**Goal:** Exhaust one project's budget to force cross-util

**Scenario:**
- Engineering has two projects:
  - Project A: Infrastructure Upgrade (₹50L) - will exhaust
  - Project B: Dev Tools License (₹10L) - will donate

**Steps:**

1. **Create Large Proposal:**
   - Title: "Data Center Expansion"
   - Department: Engineering
   - Amount: ₹48,00,000
   - AOP Project: Infrastructure Upgrade
   - Submit and get approved
   - This reserves ₹48L from ₹50L budget

2. **Verify Budget Status:**
   - Infrastructure Upgrade:
     - Total: ₹50,00,000
     - Reserved: ₹48,00,000
     - **Available: ₹2,00,000** (insufficient for next proposal)
   - Dev Tools License:
     - Total: ₹10,00,000
     - Available: ₹10,00,000 (after software licenses)

**Expected Result:**
- ✅ Infrastructure project nearly exhausted
- ✅ Only ₹2L available
- ✅ Next proposal >₹2L will need cross-util

**Screenshot:** `34_budget_exhausted.png`

---

### 5.2 Cross-Util Proposal (Same Dept) ⏱️ 30 min

**Test Case:** Insufficient budget, need to borrow from another project

**Scenario:**
- Need: ₹5,00,000
- Primary Project (Infrastructure): ₹2,00,000 available
- Shortfall: ₹3,00,000
- Donor Project (Dev Tools): ₹10,00,000 available
- Both projects in **same department** (Engineering)

**Steps:**

1. **Create Proposal:**
   - Title: "Network Equipment Upgrade"
   - Department: Engineering
   - Amount: ₹5,00,000
   - AOP Project: Infrastructure Upgrade
   - Submit

2. **System Detects Shortfall:**
   - Budget check runs
   - Finds only ₹2L available
   - Shortfall: ₹3L
   - **Auto-triggers cross-utilization**

3. **Cross-Util Request Created:**
   - System creates cross-util request
   - Request Type: **Internal** (same department)
   - Requester Dept: Engineering
   - Donor Dept: Engineering (same)
   - Amount needed: ₹3,00,000

4. **Select Donor Project:**
   - UI shows available projects in Engineering
   - Select: Dev Tools License (₹10L available)
   - Confirm allocation: ₹3L from Dev Tools

5. **Approval Workflow:**
   - **Step 1:** Proposal approval (HOD)
     - Normal proposal approval
     - HOD approves ₹5L expense
   - **Step 2:** Cross-util approval (HOD)
     - Same HOD approves budget transfer
     - From Dev Tools → Infrastructure (within dept)
     - HOD approves both (same person)

6. **Budget Transfer:**
   - After all approvals
   - System transfers ₹3L:
     - Dev Tools: ₹10L → ₹7L available
     - Infrastructure: ₹2L → ₹5L reserved (for this proposal)
   - Audit trail:
     - Budget movement from Dev Tools
     - Budget allocation to proposal
     - Cross-util request marked complete

7. **Verify Final State:**
   - Proposal: Approved
   - Amount: ₹5L reserved
   - Sources:
     - ₹2L from Infrastructure (original)
     - ₹3L from Dev Tools (cross-util)
   - Cross-util request: Completed
   - Both projects show movements

**Expected Result:**
- ✅ System auto-detects shortfall
- ✅ Cross-util request created automatically
- ✅ Same HOD approves both (simplified for same dept)
- ✅ Budget transfer happens post-approval
- ✅ Both projects show correct balances
- ✅ Audit trail complete

**Screenshots:**
- `35_budget_shortfall_detected.png`
- `36_cross_util_request_same_dept.png`
- `37_donor_project_selection.png`
- `38_hod_approves_cross_util.png`
- `39_budget_transfer_complete.png`
- `40_final_budget_state.png`

---

### 5.3 Verify Budget Movements ⏱️ 15 min

**Test Case:** Audit trail for cross-util

**Steps:**

1. Navigate to: CapEx → Budget Movements
2. Filter by: Engineering department
3. Verify entries:
   - **Movement 1:** Debit Dev Tools (₹3L)
   - **Movement 2:** Credit Infrastructure (₹3L)
   - **Movement 3:** Reserve to Proposal (₹5L)
4. Each movement shows:
   - Timestamp
   - User who triggered
   - Source/dest project
   - Amount
   - Reason (cross-utilization)
   - Linked proposal

**Expected Result:**
- ✅ All movements tracked
- ✅ Clear source and destination
- ✅ Amounts balance out
- ✅ Linked to proposal and cross-util request
- ✅ Finance can audit

**Screenshot:** `41_budget_movements_audit.png`

---

## 🎯 PHASE 6: CROSS-UTIL (ACROSS DEPT) (1.5 hours)

### 6.1 Setup: Create Cross-Dept Scenario ⏱️ 20 min

**Goal:** IT needs budget, Finance can donate

**Setup:**

1. **Exhaust IT Budget:**
   - Create proposal: "Security Tools Purchase"
   - Department: IT
   - Amount: ₹18,00,000
   - AOP Project: Security Tools (₹20L)
   - Approve
   - Remaining: ₹2L

2. **Verify Finance Has Budget:**
   - Finance - ERP Enhancement: ₹30L available
   - Ready to donate

**Expected Result:**
- ✅ IT has only ₹2L left
- ✅ Finance has ₹30L available
- ✅ Stage set for cross-dept transfer

**Screenshot:** `42_cross_dept_setup.png`

---

### 6.2 Cross-Dept Proposal Creation ⏱️ 40 min

**Test Case:** IT borrows from Finance department

**Scenario:**
- Requester Dept: IT
- Need: ₹10,00,000
- Primary Project (Security Tools): ₹2,00,000 available
- Shortfall: ₹8,00,000
- Donor Dept: **Finance** (different department)
- Donor Project: ERP Enhancement (₹30L available)

**Steps:**

1. **Create Proposal:**
   - Title: "Firewall Upgrade - Critical"
   - Department: IT
   - Amount: ₹10,00,000
   - AOP Project: Security Tools
   - Submit

2. **System Detects Shortfall:**
   - Only ₹2L available in IT
   - Shortfall: ₹8L
   - Cross-util request: **External** (different dept)

3. **Select Donor Department:**
   - UI shows departments with available budget
   - Select: **Finance** department
   - Shows projects: ERP Enhancement (₹30L)

4. **Donor Project Selection:**
   - Select: ERP Enhancement
   - Allocate: ₹8,00,000
   - Confirm

5. **Complex Approval Workflow:**

   **Phase 1: Proposal Approval (IT Chain)**
   - Level 1: IT HOD (Ravi) - Approve proposal
   - Level 2: IT VP - Approve (if amount >₹5L)

   **Phase 2: Cross-Util Approval**
   - Level 3: **Finance HOD (Amit)** - Donor dept HOD approval
     - Must approve budget donation
     - Reviews: Why IT needs budget, impact on Finance
     - Can approve/reject donation
   - Level 4: **CFO (Sanjay)** - Cross-dept budget transfers need CFO
     - Strategic decision on budget reallocation
     - Approves ₹8L transfer: Finance → IT

6. **Approval Process Detail:**

   **Login as Ravi (IT HOD):**
   - See proposal in pending
   - Approve: "Critical security upgrade"
   - Workflow moves to next level

   **Login as IT VP (if needed):**
   - Approve proposal
   - Workflow now waits for donor dept

   **Login as Amit (Finance HOD):**
   - **Sees in "Cross-Util Requests - Donor"**
   - Reviews:
     - Requester: IT Department
     - Amount: ₹8L from ERP Enhancement
     - Our available budget: ₹30L
     - Impact: Finance still has ₹22L
   - Decision: **Approve** donation
   - Comment: "Approved - Finance has surplus"
   - Or: **Reject** if cannot spare budget

   **Login as Sanjay (CFO):**
   - Sees cross-dept transfer request
   - Reviews complete chain:
     - IT approval: Done
     - Finance HOD approval: Done
     - Amount: ₹8L
     - Business justification
   - **Final Approval:** CFO authorizes transfer
   - Comment: "Approved - critical security need"

7. **Budget Transfer Execution:**
   - After CFO approval
   - System executes transfer:
     - Finance - ERP Enhancement: ₹30L → ₹22L
     - IT - Security Tools: ₹2L → ₹10L reserved
   - Audit trail:
     - Finance: Budget transfer out (₹8L)
     - IT: Budget transfer in (₹8L)
     - Proposal: Budget reserved (₹10L)
     - Cross-util: Completed

8. **Verify Final State:**
   - **IT Department:**
     - Proposal: Approved (₹10L)
     - Security Tools: ₹2L used, ₹8L from Finance
   - **Finance Department:**
     - ERP Enhancement: ₹30L → ₹22L
     - Budget movement: -₹8L to IT
   - **Cross-Util Request:**
     - Status: Completed
     - Approvals: IT HOD, Finance HOD, CFO
     - Transfer: Executed

**Expected Result:**
- ✅ System detects cross-dept need
- ✅ Donor department HOD must approve
- ✅ CFO approval required for cross-dept
- ✅ 4-level approval (IT HOD → IT VP → Finance HOD → CFO)
- ✅ Finance HOD can reject donation
- ✅ Budget transfer only after all approvals
- ✅ Both departments show movements
- ✅ Complete audit trail
- ✅ Finance team can track donations given

**Screenshots:**
- `43_cross_dept_shortfall.png`
- `44_donor_dept_selection.png`
- `45_finance_hod_donor_approval.png`
- `46_cfo_cross_dept_approval.png`
- `47_budget_transfer_cross_dept.png`
- `48_it_finance_budget_final.png`

---

### 6.3 Donor HOD Rejection ⏱️ 20 min

**Test Case:** Finance HOD rejects donation

**Scenario:**
- IT requests ₹15L from Finance
- Finance HOD rejects (cannot spare)

**Steps:**

1. Create IT proposal needing ₹15L from Finance
2. IT HOD approves
3. **Finance HOD (Amit) Rejects:**
   - Login as Finance HOD
   - Review donation request
   - Action: **Reject**
   - Reason: "ERP project needs full budget - cannot donate"
   - Confirm rejection

4. **Verify:**
   - Cross-util request: Rejected
   - Proposal workflow: Stopped
   - Proposal status: "Pending Budget"
   - IT notified: "Budget not available"
   - No budget transfer

5. **IT's Options:**
   - Cancel proposal
   - Reduce amount
   - Find another donor project
   - Wait for next quarter

**Expected Result:**
- ✅ Donor dept has veto power
- ✅ Can protect their budget
- ✅ Clear communication of rejection
- ✅ No forced budget transfers
- ✅ Requester has options to proceed

**Screenshots:**
- `49_donor_hod_rejects.png`
- `50_cross_util_rejected_status.png`
- `51_proposal_pending_budget.png`

---

### 6.4 Multiple Donor Projects ⏱️ 30 min

**Test Case:** Large amount needs multiple donors

**Scenario:**
- IT needs: ₹25,00,000
- IT available: ₹2,00,000
- Shortfall: ₹23,00,000
- Donor 1: Finance - ERP (₹15L available)
- Donor 2: Engineering - Dev Tools (₹10L available)

**Steps:**

1. **Create Large Proposal:**
   - Title: "Complete IT Infrastructure Overhaul"
   - Department: IT
   - Amount: ₹25,00,000
   - Submit

2. **System Calculates:**
   - Need: ₹23L from other projects
   - Shows available donors

3. **Allocate from Multiple Donors:**
   - Donor 1: Finance - ERP Enhancement (₹15L)
   - Donor 2: Engineering - Dev Tools (₹8L)
   - Total donor budget: ₹23L ✓

4. **Approval Chain:**
   - IT HOD → Approve
   - IT VP → Approve
   - Finance HOD → Approve ₹15L donation
   - Engineering HOD → Approve ₹8L donation
   - CFO → Approve both transfers (₹23L total)

5. **Budget Execution:**
   - Finance ERP: -₹15L
   - Engineering Dev Tools: -₹8L
   - IT Security: +₹23L
   - Proposal reserved: ₹25L

6. **Verify:**
   - All transfers tracked separately
   - Each donor shows movement
   - IT shows two sources
   - Audit trail: 3 movements (2 debits, 1 credit)

**Expected Result:**
- ✅ System can handle multiple donors
- ✅ Each donor approves separately
- ✅ CFO sees total reallocation
- ✅ All movements tracked individually
- ✅ Complete transparency

**Screenshots:**
- `52_multiple_donors_selection.png`
- `53_multiple_approvals.png`
- `54_cfo_sees_total_transfer.png`
- `55_budget_movements_multiple.png`

---

## 🎯 PHASE 7: VALIDATION & DOCUMENTATION (30 min)

### 7.1 Final System Checks ⏱️ 15 min

**Checklist:**

**Proposals:**
- ✅ Total proposals created: _____
- ✅ Approved: _____
- ✅ Rejected: _____
- ✅ Pending: _____

**Budget:**
- ✅ Total AOP budget: ₹1,50,00,000
- ✅ Budget reserved: _____ Lacs
- ✅ Budget available: _____ Lacs
- ✅ Cross-util transfers: _____ Lacs

**Workflows:**
- ✅ Total workflows: _____
- ✅ Completed: _____
- ✅ Active: _____
- ✅ Cancelled: _____

**Approvals:**
- ✅ Total approvals given: _____
- ✅ Average TAT: _____ hours
- ✅ SLA breaches: _____

**Cross-Utilization:**
- ✅ Same-dept transfers: _____
- ✅ Cross-dept transfers: _____
- ✅ Rejected requests: _____
- ✅ Total amount transferred: _____ Lacs

---

### 7.2 Generate Reports ⏱️ 10 min

**Reports to Generate:**

1. **Budget Utilization Report**
   - By department
   - By project
   - Screenshot

2. **Approval Summary Report**
   - By approver
   - By status
   - TAT analysis
   - Screenshot

3. **Cross-Utilization Report**
   - All transfers
   - Donor/requester matrix
   - Screenshot

4. **Audit Trail Report**
   - Budget movements
   - Workflow history
   - Screenshot

**Save all reports as PDF**

---

### 7.3 Document Issues Found ⏱️ 5 min

**Issue Log:**

| # | Issue | Severity | Status | Notes |
|---|-------|----------|--------|-------|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |

**Severity:**
- P0: Critical - System broken
- P1: High - Workflow blocked
- P2: Medium - Workaround exists
- P3: Low - UI/UX improvement

---

## ✅ SUCCESS CRITERIA

### Must Pass (P0):
- ✅ All 5 test users can login
- ✅ AOP upload works (5 projects)
- ✅ Budgeted proposals create workflows
- ✅ Approval levels match matrix
- ✅ Approvers can approve/reject
- ✅ Budget reserved on approval
- ✅ Cross-util same dept works
- ✅ Cross-util across dept works
- ✅ Budget transfers execute correctly
- ✅ Audit trail complete

### Should Pass (P1):
- ✅ Email notifications sent
- ✅ SLA tracking working
- ✅ Reports generate correctly
- ✅ Attachments upload/download
- ✅ Search and filters work
- ✅ Dashboard shows correct numbers

### Nice to Have (P2):
- ✅ Mobile responsive
- ✅ Performance <2s for operations
- ✅ Export to Excel works
- ✅ UI polish and consistency

---

## 📊 TEST RESULTS SUMMARY

**Date:** November 3, 2025
**Tester:** _______________
**Duration:** _____ hours

### Overall Status: 🟢 🟡 🔴

**Pass Rate:** _____ %
**Total Test Cases:** 20
**Passed:** _____
**Failed:** _____
**Blocked:** _____

### Critical Paths:
- ✅ / ❌ Setup Phase
- ✅ / ❌ AOP Upload
- ✅ / ❌ Budgeted Proposals
- ✅ / ❌ Unbudgeted Proposals
- ✅ / ❌ Cross-Util Same Dept
- ✅ / ❌ Cross-Util Cross Dept

### Notes:
[Add any additional observations, recommendations, or follow-up actions]

---

## 📁 Test Artifacts

**Location:** `/test_results/e2e_nov_3_2025/`

**Files:**
- Screenshots: `01_business_roles.png` to `55_budget_movements_multiple.png`
- Reports: All PDF exports
- Test data: `AOP_FY2025_Test.xlsx`
- Issue log: `issues_found.xlsx`
- This checklist: `E2E_TESTING_CHECKLIST.md` (completed)

---

**END OF TESTING CHECKLIST**

