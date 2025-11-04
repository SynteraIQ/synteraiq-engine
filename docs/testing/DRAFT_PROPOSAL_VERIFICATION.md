# Draft Proposal Verification Guide

> **Purpose:** Verify what happens when a proposal is saved as draft
> **Date:** November 3, 2025
> **Status:** Critical for E2E testing

---

## ⚠️ Key Insight: Budget IS Reserved on Draft Creation

**IMPORTANT:** When you save a proposal as draft, **budget is immediately reserved in TWO places**, even though no workflow has started yet.

**TWO Tables Updated:**
1. **`budget_allocations`** → For cross-utilization and department visibility
2. **`aop_project_years`** → For AOP project budget display

---

## What Happens When You Save as Draft?

### System Behavior

| Action | Happens? | Details |
|--------|----------|---------|
| Proposal created in DB | ✅ YES | `status = "draft"` |
| Proposal number generated | ✅ YES | Format: `CAPEX-YYYYMMDDHHMMSS` or `DEPT-YYYY-XXX` |
| Budget allocated/reserved | ✅ YES | **`allocated_amount` increases immediately** |
| Available budget decreases | ✅ YES | **Budget is locked for this proposal** |
| Workflow created | ❌ NO | Only created on submit |
| Approvals pending | ❌ NO | No approvers assigned yet |
| Proposal locked | ❌ NO | Draft is still editable |
| Audit trail created | ✅ YES | `capex_budget_movements` record created |

### Code Reference

```python
# core_platform/services/finance/capex/proposal/proposal_service.py

async def create_proposal(...):
    # 1. Create proposal entity
    proposal = CapExProposal(
        status="draft",  # Initial status
        amount=requested_amount,
        ...
    )
    session.add(proposal)
    await session.flush()

    # 2. Update budget allocation - THIS HAPPENS IMMEDIATELY!
    await self._update_budget_allocation_on_proposal_creation(
        account_id=account_id,
        workspace_id=workspace_id,
        department_id=resolved_department_id,
        amount=requested_amount,  # Budget reserved now
        fiscal_year=datetime.now().year,
        category=category,
        aop_project_id=aop_project_id
    )
```

---

## Verification Steps

### 1. Check Proposal Created ✅

**UI Verification:**

1. Navigate to: **CapEx → Proposals**
2. Filter by: **Status = "Draft"**
3. Verify:
   - ✅ Proposal appears in list
   - ✅ Status badge shows "Draft"
   - ✅ Amount displayed correctly
   - ✅ Proposal number generated
   - ✅ Created by your user
   - ✅ Created timestamp recent

**Screenshot:** `draft_proposal_list.png`

---

### 2. Check Proposal Details ✅

**UI Verification:**

1. Click on the draft proposal
2. Verify fields:
   - ✅ **Proposal No:** Generated (e.g., `CAPEX-202511031430`)
   - ✅ **Name:** As entered
   - ✅ **Description:** As entered
   - ✅ **Department:** Assigned correctly
   - ✅ **Category:** Budgeted/Unbudgeted
   - ✅ **Amount:** Exact value entered
   - ✅ **Currency:** Displayed (e.g., "Lacs")
   - ✅ **Status:** "Draft"
   - ✅ **Priority:** As selected
   - ✅ **Justification:** As entered

3. Verify buttons visible:
   - ✅ **"Submit for Approval"** button enabled
   - ✅ **"Edit"** button enabled (drafts are editable)
   - ✅ **"Delete"** button enabled (only drafts can be deleted)

4. Verify workflow section:
   - ✅ **No workflow information shown**
   - ❌ **No approvers listed**
   - ❌ **No workflow status**

**Screenshot:** `draft_proposal_detail.png`

---

### 3. Check Budget Allocation (CRITICAL!) ⚠️

**Why This Matters:** This proves budget is reserved even for drafts.

#### For Budgeted Proposals (Linked to AOP Project):

**UI Verification:**

1. Navigate to: **CapEx → AOP Projects**
2. Find and click the linked project (e.g., "Infrastructure Upgrade")
3. **Verify Budget Changes:**

| Budget Field | Before Draft | After Draft (₹3L proposal) | Expected Change |
|--------------|--------------|----------------------------|-----------------|
| **Total Budget** | ₹50,00,000 | ₹50,00,000 | No change (✅) |
| **Allocated/Requested** | ₹0 | **₹3,00,000** | **+₹3L** (✅) |
| **Available** | ₹50,00,000 | **₹47,00,000** | **-₹3L** (✅) |
| **Reserved** | ₹0 | ₹0 | No change (workflow not started) |
| **Utilized** | ₹0 | ₹0 | No change (not approved yet) |

**Screenshot:** `aop_budget_after_draft.png`

**⚠️ Common Confusion:**

People often think budget is only reserved when submitted for approval. **This is wrong!** Budget is reserved **immediately on draft creation** to prevent over-allocation.

---

### 4. Check Budget Movements Table (DB Verification) 🔍

**Why Check This:** Provides database-level proof of budget reservation.

#### Query to Run:

```sql
SELECT
    id,
    proposal_id,
    movement_type,
    amount,
    currency,
    fiscal_year,
    reason,
    performed_at,
    performed_by,
    context->>'status' as proposal_status,
    context->>'category' as proposal_category,
    context->>'proposal_no' as proposal_no,
    created_at
FROM capex_budget_movements
WHERE proposal_id = '<paste-proposal-id-here>'
ORDER BY performed_at DESC;
```

#### Expected Results:

| Field | Expected Value | Notes |
|-------|----------------|-------|
| `movement_type` | `'create'` | Indicates draft creation |
| `amount` | `3.00` or `300000.00` | Depends on currency storage |
| `currency` | `'Lacs'` or `'INR'` | Display vs storage unit |
| `fiscal_year` | `2025` | Current fiscal year |
| `reason` | `'Proposal created as draft'` | Audit message |
| `proposal_status` | `'draft'` | From context JSON |
| `proposal_category` | `'budgeted'` | From context JSON |
| `proposal_no` | `'CAPEX-...'` | Generated number |

**Screenshot:** `db_budget_movement_record.png`

---

### 5. Check Multiple Drafts Accumulate ✅

**Test Scenario:** Create 2-3 draft proposals linked to same AOP project

**Example:**
- AOP Project: "Infrastructure Upgrade" (₹50L total)
- Draft 1: ₹3L (WhatsApp Chatbot)
- Draft 2: ₹5L (Server Migration)
- Draft 3: ₹2L (Monitoring Tools)

**Expected Budget:**
- Total Budget: ₹50,00,000 (unchanged)
- **Allocated:** ₹10,00,000 (₹3L + ₹5L + ₹2L)
- **Available:** ₹40,00,000 (₹50L - ₹10L)

**Verification:**
1. Navigate to AOP project
2. ✅ Allocated shows sum of all drafts
3. ✅ Available decreases by total allocated
4. ✅ Cannot create proposal if available < requested amount

---

### 6. Check Draft Deletion Releases Budget ✅

**Test Scenario:** Delete a draft proposal

**Steps:**
1. Create draft proposal (₹3L)
2. Note available budget (e.g., ₹47L remaining)
3. Delete the draft
4. Check available budget again

**Expected:**
- ✅ Proposal deleted from proposals list
- ✅ **Available budget increases by ₹3L** (back to ₹50L)
- ✅ Allocated amount decreases by ₹3L
- ✅ Budget movement record created with `movement_type = 'delete'`

**DB Verification:**
```sql
SELECT movement_type, amount, reason, performed_at
FROM capex_budget_movements
WHERE proposal_id = '<deleted-proposal-id>'
ORDER BY performed_at DESC;
```

**Expected Records:**
1. Latest: `movement_type = 'delete'`, reason = "Proposal deleted"
2. Original: `movement_type = 'create'`, reason = "Proposal created as draft"

---

## Budget Allocation Flow Summary

```
┌─────────────────────────────────────────────────────────────┐
│ AOP Project Budget: ₹50,00,000                              │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ 1️⃣ DRAFT CREATED (₹3L)                                      │
│    ├─ Allocated: 0 → ₹3,00,000                             │
│    └─ Available: ₹50L → ₹47L                               │
│                                                             │
│ 2️⃣ SUBMITTED FOR APPROVAL                                   │
│    ├─ Workflow created                                     │
│    ├─ Allocated: ₹3L (no change)                           │
│    ├─ Reserved: 0 → ₹3L (moved from allocated)             │
│    └─ Available: ₹47L (no change)                          │
│                                                             │
│ 3️⃣ APPROVED                                                 │
│    ├─ Reserved: ₹3L → 0                                     │
│    ├─ Utilized: 0 → ₹3L (moved from reserved)              │
│    └─ Available: ₹47L (no change)                          │
│                                                             │
│ 4️⃣ REJECTED/CANCELLED                                       │
│    ├─ Reserved: ₹3L → 0                                     │
│    ├─ Allocated: ₹3L → 0                                    │
│    └─ Available: ₹47L → ₹50L (budget released)             │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## Common Issues & Troubleshooting

### Issue 1: Budget Not Decreasing

**Symptom:** Draft created but available budget doesn't decrease

**Possible Causes:**
1. ❌ Budget allocation doesn't exist for that department/fiscal year
2. ❌ AOP project not properly linked
3. ❌ Database transaction not committed
4. ❌ Error in `_update_budget_allocation_on_proposal_creation` (logged but swallowed)

**Debug Steps:**
```sql
-- Check if budget allocation exists
SELECT * FROM budget_allocations
WHERE department_id = '<dept-id>'
AND fiscal_year = 2025
AND is_active = true;

-- Check proposal created correctly
SELECT id, proposal_no, amount, category, aop_project_id, department_id, status
FROM capex_proposals
WHERE proposal_no = '<proposal-no>';

-- Check budget movements
SELECT * FROM capex_budget_movements
WHERE proposal_id = '<proposal-id>';
```

---

### Issue 2: Budget Double-Counted

**Symptom:** Budget reserved twice (once in draft, once in submit)

**Expected Behavior:**
- Draft creation: Increases `allocated_amount`
- Submission: Moves from `allocated` to `reserved` (no double-count)
- Approval: Moves from `reserved` to `utilized` (no double-count)

**If seeing double-count:** Bug in submission service

---

### Issue 3: Draft Editable After Submit

**Symptom:** Can still edit proposal after submission

**Expected Behavior:**
- Draft: Editable (not locked)
- Submitted: Locked (cannot edit)
- Approved: Locked permanently

**Check:**
```sql
SELECT is_locked, locked_at, locked_by, status
FROM capex_proposals
WHERE id = '<proposal-id>';
```

---

## Integration with E2E Testing

### Add to Each Proposal Test Case:

**After "Save as Draft" step, insert:**

```markdown
#### Verify Draft Saved

**Budget Verification:**
1. Check AOP project budget
   - ✅ Allocated increased by proposal amount
   - ✅ Available decreased by proposal amount
2. Take screenshot: `<test-name>_budget_after_draft.png`

**Proposal Verification:**
1. Check proposal list
   - ✅ Draft appears with correct status
2. Check proposal details
   - ✅ All fields saved correctly
   - ✅ Submit button visible
```

---

## Summary Checklist

Use this for every draft creation test:

- [ ] Proposal created with status = "draft"
- [ ] Proposal number generated
- [ ] Proposal appears in list (filtered by Draft status)
- [ ] Proposal details page shows all fields correctly
- [ ] Edit/Submit/Delete buttons visible
- [ ] **Budget allocated/requested increased** ⚠️
- [ ] **Available budget decreased** ⚠️
- [ ] Reserved budget = 0 (no workflow yet)
- [ ] Utilized budget = 0 (not approved yet)
- [ ] Budget movement record created in DB
- [ ] No workflow created yet
- [ ] No approvers assigned yet
- [ ] Proposal is editable (not locked)

---

**Last Updated:** November 3, 2025
**Applies To:** E2E Testing Phase 3 (Budgeted Proposals), Phase 4 (Unbudgeted Proposals)

