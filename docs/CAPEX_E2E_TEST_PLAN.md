# CapEx Proposal End-to-End Testing Plan

**Date:** October 29, 2024  
**Purpose:** Validate complete CapEx proposal workflow before Monday GO/NO-GO  
**Tester:** ___________  
**Environment:** Development

---

## 🎯 Test Objectives

1. ✅ Verify proposal creation with sufficient budget
2. ✅ Verify proposal creation with budget shortfall (Internal cross-util)
3. ✅ Verify proposal creation with budget shortfall (External cross-util)
4. ✅ Verify complete approval workflow
5. ✅ Verify data integrity throughout
6. ✅ Verify error handling

---

## 🔧 Prerequisites

### 1. Backend Running
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
source venv/bin/activate
python run_api_gateway.py
```

**Check:** Backend logs show no errors, migrations completed

### 2. Frontend Running
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-ui
npm run dev
```

**Check:** Frontend accessible at http://localhost:3000

### 3. Test Data Setup
- [ ] At least 1 Department exists
- [ ] At least 3 AOP Projects exist with budget
- [ ] At least 2 users exist (Initiator, HOD/Approver)
- [ ] Approval matrix configured

### 4. Database Check
```sql
-- Verify AOP projects exist
SELECT id, name, department_id FROM aop_projects LIMIT 5;

-- Verify budget allocations exist
SELECT id, aop_project_id, total_budget, allocated, available 
FROM budget_allocations LIMIT 5;
```

---

## 📝 Test Scenarios

---

## SCENARIO 1: Standard Proposal (Sufficient Budget) ✅

**Goal:** Create and approve a proposal within available budget

### Steps:

#### 1.1 Login as Initiator
- [ ] Navigate to login page
- [ ] Login with initiator credentials
- [ ] Verify dashboard loads

#### 1.2 Navigate to Create Proposal
- [ ] Click "Finance" → "CapEx" → "Proposals"
- [ ] Click "New Proposal" button
- [ ] Verify form loads

#### 1.3 Fill Basic Details
- [ ] **Name:** "Test Proposal - Standard Flow"
- [ ] **Description:** "End-to-end test for standard approval"
- [ ] **Department:** Select a department with AOP budget
- [ ] **Category:** Select any category
- [ ] **Priority:** "High"
- [ ] **Strategic Alignment:** Select any
- [ ] **Amount:** Enter **50L** (should be within budget)
- [ ] **Start Date:** Today
- [ ] **End Date:** 6 months from today

#### 1.4 Budget Check
- [ ] After entering amount, verify NO shortfall alert appears
- [ ] Verify green checkmark or "Sufficient budget" message
- [ ] Verify no cross-utilization options show

**Expected Result:** ✅ No budget shortfall, standard workflow

#### 1.5 Submit Proposal
- [ ] Click "Save & Submit for Approval"
- [ ] Verify success message appears
- [ ] Note Proposal ID: ___________

#### 1.6 Verify Backend Logs
Check backend console for:
```
═══════════════════════════════════════════════════════════
🔍 CROSS-UTIL CHECK
═══════════════════════════════════════════════════════════
Proposal ID: [UUID]
Cross-Util Type: None
```

**Expected:** No cross-util creation logs

#### 1.7 Verify Workflow Created
- [ ] Navigate to proposal detail page
- [ ] Verify workflow steps panel appears
- [ ] Verify approval steps are shown (no cross-util steps)
- [ ] Verify first step is "Pending" status

**Test Result:** ☐ PASS  ☐ FAIL  
**Notes:** _________________________________

---

## SCENARIO 2: Internal Cross-Utilization 🔄

**Goal:** Create proposal with budget shortfall, use internal cross-util

### Steps:

#### 2.1 Setup - Check Department Budget
- [ ] Login as admin/finance user
- [ ] Navigate to AOP Projects
- [ ] Note down:
  - Department: ___________
  - Available Budget: ___________L
  - Select 2-3 projects with budget for internal selection

#### 2.2 Create Proposal with Shortfall
- [ ] Login as Initiator
- [ ] Click "New Proposal"
- [ ] Fill basic details:
  - **Name:** "Test Proposal - Internal Cross-Util"
  - **Description:** "Testing internal cross-utilization flow"
  - **Department:** [Same department from 2.1]
  - **Amount:** Enter amount LARGER than available budget
    - Example: If available = 100L, enter 150L
- [ ] Verify shortfall alert appears

**Expected Alert:**
```
⚠️ Budget Shortfall Detected
Available: [X]L
Requested: [Y]L
Shortfall: [Z]L

Select Cross-Utilization Type:
○ Internal (from your department)
○ External (from other departments)
```

#### 2.3 Select Internal Cross-Utilization
- [ ] Click "Internal" radio button
- [ ] Verify "Select Projects" button appears
- [ ] Click "Select Projects" button
- [ ] Verify Internal Cross-Util Dialog opens

**Expected Dialog:**
```
Internal Cross-Utilization
Shortfall: [Z]L

[List of AOP projects from same department]
- Project 1 | Available: [X]L | [Input box]
- Project 2 | Available: [Y]L | [Input box]
```

#### 2.4 Select Source Projects
- [ ] Select 2-3 projects
- [ ] Enter amounts that COVER the shortfall
- [ ] Verify running total updates
- [ ] Verify "Confirm Selection" button enables when total ≥ shortfall
- [ ] Click "Confirm Selection"
- [ ] Verify dialog closes

#### 2.5 Verify Selections Display
- [ ] Verify blue box appears showing:
  ```
  Internal Cross-Utilization
  ✓ [N] project(s) selected
  
  Selected Projects:
  • [Project 1]: [Amount]L
  • [Project 2]: [Amount]L
  Total Allocated: [Total]L
  ```

#### 2.6 Submit Proposal
- [ ] Click "Save & Submit for Approval"
- [ ] Verify success message

#### 2.7 Verify Backend Logs
Check console for:
```
═══════════════════════════════════════════════════════════
🔍 CROSS-UTIL CHECK
Cross-Util Type: internal
═══════════════════════════════════════════════════════════

┌─────────────────────────────────────────────────────────┐
│ 🔄 INTERNAL CROSS-UTILIZATION REQUEST CREATION          │
└─────────────────────────────────────────────────────────┘

Step 1: Calculating budget shortfall...
  ✓ Budget Check Complete:
    - Required: ₹[X]
    - Available: ₹[Y]
    - Shortfall: ₹[Z]

Step 2: Processing initiator selections
    - Selections count: [N]
    - Selections data: [...]

Step 3: Creating CrossUtilizationRequest entity...
  ✓ CrossUtilizationRequest Created:
    - Request ID: [UUID]
    - Type: internal
    - Requested Amount: ₹[Z]
    - Status: draft

Step 4: Creating allocations from initiator selections...
═══════════════════════════════════════════════════════════
📦 ALLOCATE FROM PROJECTS
═══════════════════════════════════════════════════════════

[1/N] Processing allocation: {...}
    - Fetching AOP project: [UUID]
    - AOP Project: [Name] (Dept: [UUID])
    ✓ Allocation created:
      ID: [UUID]
      From: [Project Name]
      Amount: ₹[Amount]
      Running Total: ₹[Total]

┌─────────────────────────────────────────────────────────┐
│ ✅ INTERNAL CROSS-UTIL REQUEST CREATED SUCCESSFULLY     │
├─────────────────────────────────────────────────────────┤
│ Request ID: [UUID]                                       │
│ Shortfall: ₹[Z]                                          │
│ Selections: [N]                                          │
│ Status: submitted                                        │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│ 🔄 ADDING CROSS-UTIL WORKFLOW STEPS                     │
├─────────────────────────────────────────────────────────┤
│ Type: INTERNAL                                           │
│ Request ID: [UUID]                                       │
│ Shortfall: ₹[Z]                                          │
└─────────────────────────────────────────────────────────┘

  Creating INTERNAL cross-util workflow steps:
    1. HOD Review Step (review_internal_allocations)
    2. SPG Step (allocate_remaining_sources) [CONDITIONAL]
```

#### 2.8 Verify Workflow Steps
- [ ] Navigate to proposal detail page
- [ ] Verify workflow panel shows cross-util steps:

**Expected Steps:**
```
1. HOD: Review Budget Allocation ⏳ Pending
   [Amber box with cross-util details]
   - Required: [X]L
   - Shortfall: [Z]L
   - Action: review_internal_allocations
   - Description: HOD reviews and can edit...

2. SPG: Allocate Remaining Budget (Conditional)
   - Status: Not Started
   - Will only execute if HOD allocates < required

[Then standard approval steps...]
```

#### 2.9 Verify Cross-Util Request Detail
- [ ] Click on cross-util request link (if visible)
- [ ] Or navigate to: `/finance/capex/cross-utilization/[request-id]`
- [ ] Verify request details show:
  - Type: Internal
  - Status: Submitted
  - Requested: [Amount]L
  - Shortfall: [Shortfall]L
  - Allocated: [Total from selections]L

- [ ] Verify "Allocations" section shows table:
  ```
  Source Project       | Amount  | Status
  -------------------- | ------- | --------
  [Project 1]          | [X]L    | Active
  [Project 2]          | [Y]L    | Active
  ```

**Test Result:** ☐ PASS  ☐ FAIL  
**Notes:** _________________________________

---

## SCENARIO 3: External Cross-Utilization 🌐

**Goal:** Create proposal with budget shortfall, use external cross-util

### Steps:

#### 3.1 Create Proposal with Shortfall
- [ ] Login as Initiator
- [ ] Click "New Proposal"
- [ ] Fill basic details:
  - **Name:** "Test Proposal - External Cross-Util"
  - **Description:** "Testing external cross-utilization flow"
  - **Department:** Select department with LOW budget
  - **Amount:** Enter amount LARGER than dept budget

#### 3.2 Select External Cross-Utilization
- [ ] Verify shortfall alert appears
- [ ] Click "External" radio button
- [ ] Verify message: "HOD and SPG will allocate budget sources"
- [ ] Note: No project selector (SPG will do this)

#### 3.3 Submit Proposal
- [ ] Click "Save & Submit for Approval"
- [ ] Verify success message

#### 3.4 Verify Backend Logs
Check console for:
```
Cross-Util Type: external

Creating EXTERNAL cross-util workflow steps:
  1. HOD Approval Step (concept approval only)
  2. SPG Allocation Step (allocate_budget_sources)
```

#### 3.5 Verify Workflow Steps
- [ ] Verify workflow shows:
  ```
  1. HOD: Approve Cross-Utilization Request ⏳
     - No allocation action, just approval
  
  2. SPG: Allocate Budget Sources ⏳
     - Action: allocate_budget_sources
     - SPG will select from ALL departments
  ```

**Test Result:** ☐ PASS  ☐ FAIL  
**Notes:** _________________________________

---

## SCENARIO 4: HOD Reviews Internal Cross-Util (Future Test)

**Note:** This requires HOD user login and UI implementation

### Steps:
- [ ] Login as HOD
- [ ] Navigate to pending approvals
- [ ] Find internal cross-util proposal
- [ ] Review initiator's project selections
- [ ] Edit/approve allocations
- [ ] Submit decision

**Status:** ⏸️ Pending UI implementation

---

## SCENARIO 5: SPG Allocates Budget (External)

**Goal:** SPG selects projects from multiple departments

### Steps:

#### 5.1 Login as SPG User
- [ ] Login with SPG role
- [ ] Navigate to pending approvals
- [ ] Find external cross-util proposal

#### 5.2 Navigate to Allocation Screen
- [ ] Click on SPG workflow step
- [ ] Verify redirected to: `/finance/capex/cross-utilization/[id]?stepAction=allocate_budget_sources`

#### 5.3 Allocate Budget
- [ ] Verify form shows ALL departments' AOP projects
- [ ] Verify indicator: "📊 Selecting from all departments' AOP projects"
- [ ] Select projects to cover shortfall
- [ ] Enter amounts
- [ ] Verify running total
- [ ] Click "Submit Allocation"

#### 5.4 Verify Backend Logs
Check for:
```
═══════════════════════════════════════════════════════════
📦 ALLOCATE FROM PROJECTS
═══════════════════════════════════════════════════════════

[Allocation details...]

┌─────────────────────────────────────────────────────────┐
│ ✅ FULL ALLOCATION ACHIEVED!                            │
│ Auto-completing SPG workflow step...                    │
└─────────────────────────────────────────────────────────┘
```

#### 5.5 Verify Workflow Progresses
- [ ] SPG step status changes to "Completed"
- [ ] Next approval step becomes active
- [ ] Cross-util request status = "allocated"

**Test Result:** ☐ PASS  ☐ FAIL  
**Notes:** _________________________________

---

## 🐛 Error Scenarios to Test

### E1: No Department Selected
- [ ] Try to create proposal without selecting department
- [ ] Try internal cross-util without department
- [ ] **Expected:** Validation error / disable internal option

### E2: Zero Amount
- [ ] Try to enter 0 or negative amount
- [ ] **Expected:** Validation error

### E3: No Project Selections (Internal)
- [ ] Select internal cross-util
- [ ] Don't select any projects
- [ ] Try to submit
- [ ] **Expected:** Validation error or warning

### E4: Insufficient Allocation (Internal)
- [ ] Select projects but total < shortfall
- [ ] Submit
- [ ] **Expected:** Warning or allow (SPG will handle remaining)

### E5: Network Error
- [ ] Stop backend
- [ ] Try to submit proposal
- [ ] **Expected:** User-friendly error message

---

## 📊 Test Results Summary

| Scenario | Status | Time | Notes |
|----------|--------|------|-------|
| 1. Standard Proposal | ☐ Pass ☐ Fail | ___ min | _____________ |
| 2. Internal Cross-Util | ☐ Pass ☐ Fail | ___ min | _____________ |
| 3. External Cross-Util | ☐ Pass ☐ Fail | ___ min | _____________ |
| 4. HOD Review | ☐ Pass ☐ Fail ☐ Skip | ___ min | _____________ |
| 5. SPG Allocation | ☐ Pass ☐ Fail | ___ min | _____________ |
| E1-E5. Error Cases | ☐ Pass ☐ Fail | ___ min | _____________ |

**Overall Result:** ☐ READY FOR GO  ☐ ISSUES FOUND  

---

## 🔍 Things to Watch For

### In Backend Logs:
- ✅ All verbose logging boxes appear
- ✅ No errors or exceptions
- ✅ Cross-util request IDs are consistent
- ✅ Allocation amounts match selections
- ✅ Workflow steps created correctly

### In Frontend:
- ✅ Loading states work properly
- ✅ Success/error messages clear
- ✅ Data persists after page refresh
- ✅ Workflow updates in real-time
- ✅ No console errors

### In Database:
- ✅ Proposals created correctly
- ✅ Cross-util requests created
- ✅ Allocations linked properly
- ✅ Workflow steps have correct metadata
- ✅ No orphaned records

---

## 🚨 Blocker Issues (Stop Testing)

If you encounter these, STOP and fix before continuing:

1. **Cannot create proposal at all**
2. **Migration errors on startup**
3. **Data corruption (wrong amounts, missing records)**
4. **Security issues (wrong user sees data)**
5. **Complete workflow failure**

---

## ✅ Minor Issues (Continue Testing)

These can be fixed after:

1. UI polish issues
2. Unclear error messages
3. Minor console warnings
4. Logging format issues
5. Documentation gaps

---

## 📝 Notes Section

**Issues Found:**
1. _________________________________
2. _________________________________
3. _________________________________

**Observations:**
1. _________________________________
2. _________________________________
3. _________________________________

**Questions for Customer:**
1. _________________________________
2. _________________________________
3. _________________________________

---

**Test Started:** ___________ (Time)  
**Test Completed:** ___________ (Time)  
**Tested By:** ___________  
**Overall Assessment:** ☐ GO  ☐ NO-GO  ☐ GO WITH CONDITIONS

---

Good luck! 🚀

