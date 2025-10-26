# Cross-Utilization - GMR Exact Flow

**Date:** October 26, 2025  
**Source:** Direct user specification (GMR actual process)

---

## 🎯 **Complete Step-by-Step Flow**

### **STEP 1: Initiator Raises Request**

**Trigger:**
```
User creates budgeted proposal
  ↓
System checks: proposal.amount > department.budget_available
  ↓
IF TRUE: Trigger cross-utilization
```

**UI:**
```
┌─────────────────────────────────────────────────┐
│ ⚠️ Budget Shortfall Detected                   │
├─────────────────────────────────────────────────┤
│ Requested:  ₹50,00,000                         │
│ Available:  ₹30,00,000                         │
│ Shortfall:  ₹20,00,000                         │
│                                                 │
│ Cross-utilization required to proceed.          │
│                                                 │
│ [Request Budget Reallocation]                  │
└─────────────────────────────────────────────────┘
```

**User Action:** Click "Request Budget Reallocation"

---

### **STEP 2: Initiator Selects Type & Projects**

#### **2.1 Type Selection**

```
┌─────────────────────────────────────────────────┐
│ Cross-Utilization Type                          │
├─────────────────────────────────────────────────┤
│ Shortfall: ₹20,00,000                          │
│                                                 │
│ ○ Internal Cross-Utilization                   │
│   From projects within IT Department            │
│                                                 │
│ ○ External Cross-Utilization                   │
│   From other departments                        │
│                                                 │
│             [Cancel]  [Next]                    │
└─────────────────────────────────────────────────┘
```

#### **2.2A: Internal - Project Selection**

**System Action:**
```python
# Get projects in SAME department with budget > 0
projects = await get_projects_with_budget(
    department_id=proposal.department_id,
    min_budget=1
)
```

**UI:**
```
┌─────────────────────────────────────────────────────────┐
│ Select Budget Sources (Internal - IT Dept)              │
├─────────────────────────────────────────────────────────┤
│ Required: ₹20,00,000  |  Selected: ₹0                  │
├─────────────────────────────────────────────────────────┤
│                                                         │
│ ☑ Server Upgrade Project                               │
│   Available: ₹15,00,000                                 │
│   Amount: [₹15,00,000____]                             │
│                                                         │
│ ☑ Network Infrastructure                               │
│   Available: ₹10,00,000                                 │
│   Amount: [₹5,00,000_____]                             │
│                                                         │
│ ☐ Cloud Migration                                      │
│   Available: ₹8,00,000                                  │
│   Amount: [₹___________]                               │
│                                                         │
├─────────────────────────────────────────────────────────┤
│ Total Selected: ₹20,00,000 / ₹20,00,000 ✅             │
│                                                         │
│              [Back]  [Submit to HOD]                    │
└─────────────────────────────────────────────────────────┘
```

**Initiator submits to HOD with pre-selected projects and amounts.**

#### **2.2B: External - Justification Only**

```
┌─────────────────────────────────────────────────┐
│ External Cross-Utilization Request              │
├─────────────────────────────────────────────────┤
│ Required: ₹20,00,000                           │
│                                                 │
│ Justification: *                                │
│ ┌─────────────────────────────────────────────┐│
│ │ This budget is required for critical company││
│ │ wide infrastructure upgrade that will benefit││
│ │ all departments...                          ││
│ └─────────────────────────────────────────────┘│
│                                                 │
│              [Back]  [Submit to HOD]            │
└─────────────────────────────────────────────────┘
```

**No project selection - SPG will handle that later.**

**Status:** `pending_hod_approval`

---

### **STEP 3: HOD Reviews and Edits**

**HOD receives notification:**
```
"Cross-utilization request from {initiator} for ₹20L"
```

**HOD UI:**
```
┌─────────────────────────────────────────────────────────┐
│ Review Cross-Utilization Request                        │
├─────────────────────────────────────────────────────────┤
│ From: John Doe (IT Manager)                            │
│ Type: Internal                                          │
│ Amount: ₹20,00,000                                     │
├─────────────────────────────────────────────────────────┤
│ Initiator's Selection:                                  │
│                                                         │
│ Server Upgrade Project                                  │
│   Available: ₹15,00,000                                 │
│   Requested: [₹15,00,000____] ← HOD can edit           │
│                                                         │
│ Network Infrastructure                                  │
│   Available: ₹10,00,000                                 │
│   Requested: [₹5,00,000_____] ← HOD can edit           │
│                                                         │
├─────────────────────────────────────────────────────────┤
│ Total: ₹20,00,000 / ₹20,00,000 ✅                      │
│                                                         │
│ Department Total Budget: ₹30,00,000                    │
│ After Transfer: ₹10,00,000 (sufficient)                │
│                                                         │
│         [Reject]  [Approve]                             │
└─────────────────────────────────────────────────────────┘
```

**HOD can:**
1. **Edit amounts** (e.g., change ₹15L to ₹10L from Server Upgrade)
2. **Change projects** (e.g., use Cloud Migration instead of Network)
3. **Approve as-is**
4. **Reject**

**System Validation:**
```python
total_selected = sum(allocation.amount for allocation in allocations)

if total_selected == request.requested_amount:
    # Equal → Go to Step 4 (Approval Chain)
    proceed_to_approval = True
elif total_selected < request.requested_amount:
    # Less → Go to Step 3 (SPG)
    require_spg_approval = True
else:
    # More → Error (cannot exceed requested amount)
    show_error = True
```

---

### **STEP 3: SPG Handles Shortfall (If total < requested)**

**Scenario:**
```
Requested: ₹20,00,000
HOD selected: ₹18,00,000 (edited from ₹20L)
Remaining: ₹2,00,000 → SPG must handle
```

**OR (External from Step 2):**
```
External request → Always goes to SPG
```

**SPG Receives:**
```
┌─────────────────────────────────────────────────────────┐
│ SPG - Cross-Utilization Request                         │
├─────────────────────────────────────────────────────────┤
│ Requesting Dept: IT Department                          │
│ Initiator: John Doe                                     │
│ Amount Required: ₹20,00,000                            │
│                                                         │
│ [Internal] HOD Approved: ₹18,00,000                    │
│            Remaining:     ₹2,00,000 ← SPG must handle  │
│                                                         │
│ OR                                                      │
│                                                         │
│ [External] Justification:                              │
│   "Critical company-wide infrastructure..."            │
│   Full ₹20L must be allocated by SPG                   │
└─────────────────────────────────────────────────────────┘
```

**SPG Action:**
```
┌─────────────────────────────────────────────────────────┐
│ SPG - Allocate Budget Sources                           │
├─────────────────────────────────────────────────────────┤
│ Remaining to Allocate: ₹2,00,000                       │
│                                                         │
│ Select Departments & Projects:                          │
│                                                         │
│ Department: [Marketing ▼]                              │
│ Project:    [Brand Campaign ▼] (₹5L available)        │
│ Amount:     [₹2,00,000_____]                           │
│ [+ Add Source]                                          │
│                                                         │
│ OR (for external, full amount):                         │
│                                                         │
│ Department: [Marketing ▼]                              │
│ Project:    [Brand Campaign ▼]                         │
│ Amount:     [₹10,00,000____]                           │
│ [+ Add Source]                                          │
│                                                         │
│ Department: [HR ▼]                                     │
│ Project:    [Training Budget ▼]                        │
│ Amount:     [₹7,00,000_____]                           │
│ [+ Add Source]                                          │
│                                                         │
│ Department: [Finance ▼]                                │
│ Project:    [Contingency Fund ▼]                       │
│ Amount:     [₹3,00,000_____]                           │
│                                                         │
├─────────────────────────────────────────────────────────┤
│ Total Allocated: ₹20,00,000 / ₹20,00,000 ✅            │
│                                                         │
│       [Cancel]  [Submit for HOD Approvals]              │
└─────────────────────────────────────────────────────────┘
```

**Status:** `pending_source_hod_approval`

**Notifications sent to:**
- Marketing HOD
- HR HOD
- Finance HOD

---

**Each Source HOD Receives:**
```
┌─────────────────────────────────────────────────────────┐
│ Cross-Utilization Request - Your Approval Needed        │
├─────────────────────────────────────────────────────────┤
│ From Department: IT Department                          │
│ Initiator: John Doe                                     │
│ Purpose: Server Infrastructure                          │
│                                                         │
│ Requested from your department:                         │
│   Project: Brand Campaign                               │
│   Amount: ₹10,00,000                                    │
│   Available: ₹15,00,000                                 │
│                                                         │
│ You can edit the project or amount:                     │
│   Project: [Brand Campaign ▼] ← Can change             │
│   Amount:  [₹10,00,000____] ← Can edit                 │
│                                                         │
│         [Reject]  [Approve]                             │
└─────────────────────────────────────────────────────────┘
```

**Source HOD can:**
- Approve as-is
- Edit amount (e.g., ₹10L → ₹8L)
- Change project (e.g., Brand Campaign → Social Media Budget)
- Reject (their portion only)

**After all Source HODs respond:**
```
Status: pending_spg_final_approval
```

---

### **STEP 3B: SPG Final Approval (After Source HOD Edits)**

**SPG Reviews:**
```
┌─────────────────────────────────────────────────────────┐
│ SPG - Final Approval (After HOD Edits)                  │
├─────────────────────────────────────────────────────────┤
│ Original Request: ₹20,00,000                           │
│                                                         │
│ Allocations:                                            │
│ ✅ Marketing HOD (Approved)                            │
│    Original: ₹10L from Brand Campaign                  │
│    Edited:   ₹8L from Social Media Budget              │
│                                                         │
│ ✅ HR HOD (Approved)                                   │
│    ₹7L from Training Budget (no changes)               │
│                                                         │
│ ❌ Finance HOD (Rejected)                              │
│    ₹3L from Contingency Fund (rejected)                │
│                                                         │
│ Total Approved: ₹15,00,000                             │
│ Still Short:    ₹5,00,000 ⚠️                           │
│                                                         │
│ [+ Add More Sources] [Reject Request] [Final Approve]  │
└─────────────────────────────────────────────────────────┘
```

**SPG Options:**
1. **Add more sources** (if some HODs rejected)
2. **Reject entire request** (if cannot fulfill)
3. **Final Approve** (if total matches requested)

**Status after SPG final approval:** `approved_by_spg`

---

### **STEP 4: Approval Chain (Amount-Based)**

**IMPORTANT:** This is the **FINAL approval** for the **original proposal**, NOT the cross-util request!

**After cross-util is approved and budgets are transferred:**
```
Status: cross_util_completed
Budget Updated:
  - IT Dept budget: ₹30L + ₹20L = ₹50L ✅
  - Proposal amount: ₹50L
  - Budget now sufficient!
```

**Now route to approval chain based on PROPOSAL AMOUNT:**

```python
if proposal.amount > 2000000:  # > ₹20L
    approver = "CEO"
elif proposal.amount > 1500000:  # > ₹15L, <= ₹20L
    approver = "Dy. CEO"
elif proposal.amount > 1000000:  # > ₹10L, <= ₹15L
    approver = "EVP"
elif proposal.amount > 500000:   # > ₹5L, <= ₹10L
    approver = "VP"
else:  # <= ₹5L
    approver = "GM"
```

**Example (₹50L proposal):**
```
Amount: ₹50,00,000 (> ₹20L)
Approver: CEO

Notification: "Proposal 'Server Infrastructure' (₹50L) requires your approval"
CEO reviews → Approves → ✅ Proposal APPROVED
```

---

## 🔄 **Complete Flow Diagram**

```
┌─────────────────────────────────────────────────────────┐
│ STEP 1: Initiator Creates Proposal                      │
│         Amount: ₹50L                                    │
│         Dept Budget: ₹30L                               │
│         Shortfall: ₹20L ⚠️                              │
└─────────────────┬───────────────────────────────────────┘
                  ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 2: Initiator Requests Cross-Util                   │
│                                                         │
│ IF Internal:                                            │
│   - Selects projects from IT dept                       │
│   - Specifies amounts (₹15L + ₹5L = ₹20L)              │
│                                                         │
│ IF External:                                            │
│   - Provides justification only                         │
│   - No project selection                                │
│                                                         │
│ Status: pending_hod_approval                            │
└─────────────────┬───────────────────────────────────────┘
                  ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 3: HOD Reviews                                     │
│                                                         │
│ HOD can:                                                │
│   - Edit amounts from projects                          │
│   - Change projects                                     │
│   - Approve/Reject                                      │
│                                                         │
│ System checks:                                          │
│   IF total_selected == requested_amount:                │
│       → Go to STEP 4 (Approval Chain)                  │
│   ELIF total_selected < requested_amount:               │
│       → Go to STEP 3B (SPG)                            │
│   ELSE:                                                 │
│       → Error (cannot exceed)                           │
└─────────────────┬───────────────────────────────────────┘
                  ↓
        ┌─────────┴─────────┐
        │                   │
        ↓                   ↓
┌───────────────┐  ┌────────────────────────────────────┐
│ Total = Req   │  │ Total < Req OR External            │
│ ✅ Complete   │  │ → SPG Must Handle                  │
│               │  │                                    │
│ Skip to       │  │ STEP 3B: SPG Allocates Sources     │
│ STEP 4        │  │                                    │
│               │  │ SPG:                               │
│               │  │  - Selects dept/projects           │
│               │  │  - Allocates amounts               │
│               │  │  - Submits for Source HOD approval │
│               │  │                                    │
│               │  │ Status: pending_source_hod_approval│
└───────────────┘  └────────┬───────────────────────────┘
                            ↓
                   ┌────────────────────────────────────┐
                   │ Source HODs Review                 │
                   │                                    │
                   │ Each HOD can:                      │
                   │  - Approve as-is                   │
                   │  - Edit amount                     │
                   │  - Change project                  │
                   │  - Reject (their portion)          │
                   │                                    │
                   │ Status: pending_spg_final_approval │
                   └────────┬───────────────────────────┘
                            ↓
                   ┌────────────────────────────────────┐
                   │ SPG Final Approval                 │
                   │                                    │
                   │ IF all approved & total matches:   │
                   │    → Approve & Transfer            │
                   │ ELSE:                              │
                   │    → Add more sources OR Reject    │
                   │                                    │
                   │ Status: approved                   │
                   └────────┬───────────────────────────┘
                            ↓
        ┌───────────────────┴───────────────────┐
        │                                       │
        ↓                                       ↓
┌────────────────────────────────────────────────────────┐
│ STEP 4: Budget Transfer                                │
│                                                        │
│ System transfers budgets:                              │
│  - Deduct ₹15L from Server Upgrade                    │
│  - Deduct ₹5L from Network Infra                      │
│  (OR for external: from other dept projects)           │
│  - Add ₹20L to IT Dept budget                         │
│                                                        │
│ IT Dept Budget: ₹30L + ₹20L = ₹50L ✅                 │
│                                                        │
│ Status: completed                                      │
└────────────────┬───────────────────────────────────────┘
                 ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 4: Proposal Approval Chain (Amount-Based)          │
│                                                         │
│ Budget now sufficient → Proceed to approval             │
│                                                         │
│ Amount: ₹50L                                           │
│ Approval Chain: > ₹20L → CEO                           │
│                                                         │
│ CEO reviews proposal → Approves                         │
│                                                         │
│ Final Status: APPROVED ✅                               │
└─────────────────────────────────────────────────────────┘
```

---

## 🎯 **Approval Chain (Step 4) - Amount Thresholds**

**GMR Matrix:**

| Amount Range | Approver | Type |
|--------------|----------|------|
| > ₹20L | CEO | Final approval |
| > ₹15L, ≤ ₹20L | Dy. CEO | Final approval |
| > ₹10L, ≤ ₹15L | EVP | Final approval |
| > ₹5L, ≤ ₹10L | VP | Final approval |
| ≤ ₹5L | GM | Final approval |

**Key Point:** This is **single-level approval** based on amount, NOT multi-level chain!

**Translation to Our System:**
```
Create 5 Approval Matrices:

Matrix 1: "₹0-5L"
  - Conditions: { amount_min: 0, amount_max: 500000 }
  - Chain: "GM Only" (1 level)

Matrix 2: "₹5-10L"
  - Conditions: { amount_min: 500000, amount_max: 1000000 }
  - Chain: "VP Only" (1 level)

Matrix 3: "₹10-15L"
  - Conditions: { amount_min: 1000000, amount_max: 1500000 }
  - Chain: "EVP Only" (1 level)

Matrix 4: "₹15-20L"
  - Conditions: { amount_min: 1500000, amount_max: 2000000 }
  - Chain: "Dy.CEO Only" (1 level)

Matrix 5: "₹20L+"
  - Conditions: { amount_min: 2000000 }
  - Chain: "CEO Only" (1 level)
```

---

## 📊 **State Machine**

```
draft (proposal created)
  ↓
[Submit] → Check budget
  ↓
  ├─ Budget Sufficient → pending_approval (Step 4 directly)
  │
  └─ Budget Insufficient → waiting_for_cross_util
       ↓
       [User creates cross-util request]
       ↓
       pending_hod_approval
       ↓
       [HOD reviews & edits]
       ↓
       ├─ Total = Requested → approved_by_hod → Transfer → Step 4
       │
       └─ Total < Requested OR External → pending_spg_allocation
            ↓
            [SPG allocates sources]
            ↓
            pending_source_hod_approval
            ↓
            [Source HODs approve/edit]
            ↓
            pending_spg_final_approval
            ↓
            [SPG final approve]
            ↓
            approved → Transfer → Step 4
  ↓
pending_approval (CEO/Dy.CEO/EVP/VP/GM based on amount)
  ↓
[Approver reviews]
  ↓
approved ✅
```

---

## 🏗️ **Implementation Tasks**

### **Backend (Priority Order):**

1. **Update CrossUtilizationRequest Entity** (30 min)
   - Add `type` field ("internal" | "external")
   - Add `justification` field (for external)
   - Add `hod_approved_by`, `hod_approved_at`
   - Add `spg_approved_by`, `spg_approved_at`
   - Migration

2. **Update CrossUtilizationAllocation Entity** (30 min)
   - Add `allocated_by` ("initiator" | "spg")
   - Add `original_amount` (before HOD edit)
   - Add `edited_by`, `edited_at`, `edit_reason`
   - Migration

3. **Budget Check Service** (1h)
   - `check_proposal_budget(proposal_id)` → Returns shortfall
   - Used in proposal detail page

4. **Cross-Util Creation** (2h)
   - `create_internal_request(proposal_id, allocations[])`
   - `create_external_request(proposal_id, justification)`
   - Validates total = shortfall (internal)

5. **HOD Approval** (2h)
   - `hod_review_request(request_id, edited_allocations[], approve/reject)`
   - Check: total == requested → approve
   - Check: total < requested → forward to SPG
   - Update status accordingly

6. **SPG Allocation** (2h)
   - `spg_allocate_sources(request_id, allocations[])`
   - Notifies source HODs
   - Status: pending_source_hod_approval

7. **Source HOD Review** (2h)
   - `source_hod_review(allocation_id, edited_amount, edited_project_id, approve/reject)`
   - Track edits
   - Once all respond → pending_spg_final_approval

8. **SPG Final Approval** (1h)
   - `spg_final_approve(request_id)`
   - Validates total still matches
   - Status: approved

9. **Budget Transfer** (2h)
   - `transfer_budgets(request_id)`
   - Deduct from source projects
   - Add to requesting dept
   - Audit trail
   - Resume proposal workflow

10. **Proposal Approval (Step 4)** (2h)
    - `submit_for_approval(proposal_id)`
    - Match approval matrix (amount-based)
    - Route to CEO/Dy.CEO/EVP/VP/GM
    - Single-level approval

---

### **Frontend (Priority Order):**

1. **Proposal Detail - Budget Status** (1h)
   - Check budget availability
   - Show shortfall
   - "Request Reallocation" button

2. **Type Selection Dialog** (1h)
   - Internal vs External choice
   - Navigate to appropriate flow

3. **Internal - Project Selection** (2h)
   - List projects with budget > 0
   - Checkbox + amount input per project
   - Total validation
   - Submit to HOD

4. **External - Justification** (1h)
   - Textarea for justification
   - Submit to HOD

5. **HOD Review (Internal)** (2h)
   - Show initiator's selections
   - Editable amounts
   - Change projects
   - Approve/Reject
   - Check if SPG needed

6. **HOD Review (External)** (1h)
   - Show justification
   - Approve (forward to SPG)
   - Reject

7. **SPG Allocation UI** (3h)
   - Select departments/projects
   - Specify amounts
   - Total validation
   - Submit to source HODs

8. **Source HOD Review** (2h)
   - Show allocation for their dept
   - Edit amount/project
   - Approve/Reject

9. **SPG Final Approval** (1h)
   - Review all edits
   - Handle rejections
   - Final approve

10. **Status Tracking** (2h)
    - Timeline view
    - Current step indicator
    - Notifications

---

## ✅ **Key Insights**

### **1. Two Separate Approval Flows**

**Cross-Util Approval:**
- HOD → (SPG if needed) → (Source HODs if external) → SPG Final
- Purpose: Get budget

**Proposal Approval:**
- CEO/Dy.CEO/EVP/VP/GM (single approver based on amount)
- Purpose: Approve the actual proposal
- Happens AFTER cross-util completes

### **2. Initiator Involvement**

**Internal:** Initiator selects projects ✅  
**External:** SPG selects projects (initiator only justifies)

### **3. HOD Edit Rights**

**Requesting HOD:** Can edit allocations from their own dept  
**Source HODs:** Can edit allocations from their dept (external only)

### **4. SPG Role**

**Internal (budget insufficient):** Handles remaining shortfall  
**External (always):** Full allocation + final approval after source HOD edits

---

## 🎯 **Next Steps**

**Should we:**

**A) Start with entities and migration** (1h)
- Add all new fields
- Create migration
- Foundation for everything

**B) Build budget check first** (1h)
- Quick win
- See shortfall in UI
- Test the trigger

**C) Build internal flow only** (6-8h)
- Simpler (no SPG source allocation)
- Test end-to-end
- Then add external

**D) Build everything together** (Full day)
- Complete implementation
- All flows

**My recommendation: A → B → C** (entities → budget check → internal flow)

What do you prefer? 🚀

