# UI Testing Guide - CapEx Cross-Utilization

**Date:** October 29, 2024  
**Status:** Ready for UI Testing  
**What We're Testing:** PRs #1-6 (Entity layer + Services)

---

## 🚀 Prerequisites

### 1. Start Backend
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
source venv/bin/activate
python run_api_gateway.py
```

**Check:** Server running on port 8000, no errors

### 2. Start Frontend
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-ui
npm run dev
```

**Check:** App running on localhost:3000

---

## 🧪 Test Scenario: External Cross-Utilization

### Step 1: Create Proposal with Shortfall

1. **Navigate to:** Create New Proposal
2. **Fill in:**
   - Name: "Test - External Cross-Util"
   - Description: "Testing new cross-util flow"
   - Department: Select any department
   - Amount: Enter amount **larger than available budget** (e.g., 200L if budget is 150L)
   - Category: Budgeted
   - Priority: High

3. **Expected:** Shortfall alert appears showing:
   ```
   ⚠️ Budget Shortfall Detected
   Available: 150L
   Requested: 200L
   Shortfall: 50L
   ```

4. **Action:** Select "External" cross-utilization

5. **Expected:** Message shows "HOD and SPG will allocate budget sources"

6. **Submit proposal**

---

### Step 2: Check Workflow Display

**Navigate to:** Proposal detail page

**Expected Workflow Steps:**

```
✅ Step 1: Initiator Submit
   Status: Completed
   By: [Your name]
   At: [Timestamp]
   
⏳ Step 2: Initiator HOD: Approve Cross-Utilization Request
   Status: In Progress
   Assigned to: [HOD name]
   Description: Initiator's HOD approves requesting budget from other departments
   
⏸️ Step 3: SPG: Allocate Budget Sources
   Status: Pending
   Assigned to: SPG SPOC
   Description: SPG selects AOP projects from donor departments
   
⏸️ Step 4: [Placeholder: Pending Donor Department Approvals]
   Status: Not Started
   Note: "After SPG allocates budget, donor department HODs must approve..."
   Estimated: 2-8 steps
   
⏸️ Step 5-9: Main Approval Chain
   - Department HOD
   - VP
   - EVP
   - Deputy CEO
   - CEO
```

---

### Step 3: Check Backend Logs

**Look for in backend console:**

```
═══════════════════════════════════════════════════════════
🔍 CROSS-UTIL CHECK
═══════════════════════════════════════════════════════════
Proposal ID: [uuid]
Cross-Util Type: external
Shortfall: ₹50.00
═══════════════════════════════════════════════════════════

┌─────────────────────────────────────────────────────────┐
│ 🔄 ADDING CROSS-UTIL WORKFLOW STEPS                     │
├─────────────────────────────────────────────────────────┤
│ Type: EXTERNAL                                           │
│ Request ID: [uuid]                                       │
│ Shortfall: ₹50.00                                        │
└─────────────────────────────────────────────────────────┘

Creating EXTERNAL cross-util workflow steps:
  1. Initiator HOD Approval (approve cross-util request)
  2. SPG Allocation Step (allocate_budget_sources)
  3. Placeholder for dynamic approvals (donor HODs + seniors)
```

---

### Step 4: Check Database

**Run these queries:**

```sql
-- 1. Check proposal was created
SELECT id, name, amount, cross_util_type, status 
FROM capex_proposals 
WHERE name LIKE 'Test - External%'
ORDER BY created_at DESC LIMIT 1;

-- 2. Check cross-util request was created
SELECT id, type, requested_amount, total_allocated, status,
       approved_by_initiator_hod, approved_by_initiator_hod_role
FROM cross_utilization_requests 
WHERE triggering_entity_type = 'CapExProposal'
ORDER BY created_at DESC LIMIT 1;

-- 3. Check workflow steps were created
SELECT step_id, step_name, step_type, sequence, status, is_placeholder
FROM workflow_steps
WHERE workflow_id = (
    SELECT id FROM workflows 
    WHERE proposal_id = [proposal_id_from_step_1]
)
ORDER BY sequence;

-- Expected steps:
-- 1. initiator_submit (system, completed)
-- 2. cross_util_initiator_hod (approval, in_progress)
-- 3. cross_util_spg (approval, pending)
-- 4. cross_util_dynamic_placeholder (placeholder, pending)
-- 5-9. approval_level_X (approval, pending)
```

---

### Step 5: Test Initiator HOD Approval (If Implemented)

1. **Login as HOD**
2. **Navigate to:** Pending Approvals
3. **Find:** "Initiator HOD: Approve Cross-Utilization Request"
4. **Review:**
   - Proposal details
   - Shortfall amount
   - Justification
5. **Approve**

**Expected:**
- Step 2 status → completed
- Step 3 (SPG) status → in_progress
- Backend logs show approval

---

### Step 6: Test SPG Allocation (Current Implementation)

1. **Login as SPG user**
2. **Navigate to:** Cross-util request or SPG workflow step
3. **Select projects** from multiple departments:
   - Engineering: Project X - 20L
   - IT: Project Y - 30L
4. **Submit allocation**

**Expected Backend Logs:**
```
═══════════════════════════════════════════════════════════
📦 ALLOCATE FROM PROJECTS
═══════════════════════════════════════════════════════════

[1/2] Processing allocation: {...}
  - AOP Project: Project X (Dept: engineering-uuid)
  ✓ Allocation created
  
[2/2] Processing allocation: {...}
  - AOP Project: Project Y (Dept: it-uuid)
  ✓ Allocation created

┌─────────────────────────────────────────────────────────┐
│ 🔄 PREPARING DYNAMIC WORKFLOW INJECTION                 │
└─────────────────────────────────────────────────────────┘

📊 Donor Department Analysis:
  - Unique Departments: 2
  - Total Allocations: 2
  
  [1] Department engineering-uuid:
      - Allocations: 1
      - Total Amount: ₹20.00
      - Will Create: Donor HOD approval step
      
  [2] Department it-uuid:
      - Allocations: 1
      - Total Amount: ₹30.00
      - Will Create: Donor HOD approval step

📋 Injection Plan:
  - Donor HOD Steps: 2
  - Senior Approval Steps: ~1-4
  - Total Steps to Inject: ~4

⚠️  NOTE: Phase 1 - Dynamic injection logged but not executed
```

---

### Step 7: Verify Database After SPG Allocation

```sql
-- 1. Check allocations were created
SELECT id, donor_department_id, donor_project_id, donor_name, 
       allocated_amount, version, is_current, allocated_by_role
FROM cross_utilization_allocations
WHERE request_id = [cross_util_request_id]
ORDER BY created_at;

-- Expected:
-- 2 allocations with donor_department_id populated
-- version = 1
-- is_current = true
-- allocated_by_role = 'spg'

-- 2. Check budget movements were created (if integrated)
SELECT movement_type, amount, from_entity_name, to_entity_name,
       before_available, after_available
FROM capex_budget_movements
WHERE proposal_id = [proposal_id]
ORDER BY performed_at;

-- 3. Check budget reservations (if integrated)
SELECT entity_type, entity_id, amount, status
FROM budget_reservations
WHERE entity_type = 'CapExProposal'
  AND entity_id = [proposal_id];
```

---

## ✅ What Should Work

### Backend:
- ✅ Proposal creation
- ✅ Cross-util request creation
- ✅ Workflow generation with new steps
- ✅ Initiator submit step (auto-complete)
- ✅ Initiator HOD step
- ✅ SPG step
- ✅ Placeholder step
- ✅ Allocation saving
- ✅ Donor department identification
- ✅ Verbose logging

### Frontend:
- ✅ Cross-util type selection
- ✅ Workflow step display
- ✅ Placeholder rendering (if implemented)
- ✅ Step status indicators

---

## ⚠️ What Won't Work Yet (Expected)

### Not Implemented:
- ❌ Placeholder replacement (Phase 2)
- ❌ Dynamic donor HOD steps
- ❌ Donor HOD approval UI
- ❌ Senior approval steps
- ❌ Budget reservation integration

**These are EXPECTED gaps** - we'll implement in Phase 2!

---

## 🎯 Success Criteria for This Test

### Must Work:
- [x] Create proposal with external cross-util
- [x] Workflow generated with initiator submit
- [x] Initiator HOD step appears
- [x] SPG step appears
- [x] Placeholder appears (if frontend supports)
- [x] SPG can allocate
- [x] Allocations save with donor_department_id
- [x] Backend logs show injection plan

### Can Fail (Not Yet Implemented):
- [ ] Placeholder replacement
- [ ] Donor HOD steps appearing
- [ ] Budget reservation

---

## 📝 What to Document During Test

**Note down:**
1. Any errors in browser console
2. Any backend errors
3. Missing UI components
4. Unexpected behavior
5. Performance issues

**This will guide Phase 2 implementation!**

---

**Ready to start testing?** 

1. Start backend ✅
2. Start frontend ✅
3. Create test proposal ✅
4. Report what you see! ✅

**I'll be here to help debug anything you find!** 🧪🚀

