# External Cross-Utilization - CORRECT Flow

**Date:** October 29, 2024
**Status:** 🔴 CRITICAL - Current implementation is incomplete
**Priority:** Must fix before Monday GO/NO-GO

---

## 🎯 Customer Requirement (As Described)

> "Request to be routed along with the particulars to SPG SPOC to handle the request. SPG to choose single/multiple departments, projects and amount they wish to grant for cross-utilization on the platform and submit for approval from concerned HODs. HODs to approve/reject the request. Notification about approval/rejection to be sent to initiator and SPG. Budget available for the granting department to get updated."

---

## ✅ Complete External Cross-Util Flow

```
┌─────────────────────────────────────────────────────────────────┐
│ STEP 1: Initiator Creates Proposal with Shortfall              │
├─────────────────────────────────────────────────────────────────┤
│ Actor: Department A Initiator                                   │
│ Action:                                                          │
│ - Creates proposal: Amount = 200L                               │
│ - Department A Budget: 150L                                     │
│ - Shortfall: 50L                                                │
│ - Selects: External Cross-Utilization                           │
│                                                                  │
│ Result: Proposal created, status = "pending_cross_util"         │
└─────────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 2: Request Routed to SPG SPOC                              │
├─────────────────────────────────────────────────────────────────┤
│ Actor: System                                                    │
│ Action:                                                          │
│ - Create CrossUtilizationRequest record                         │
│ - Status = "pending_spg_allocation"                             │
│ - Notify SPG SPOC                                               │
│                                                                  │
│ Notification:                                                    │
│ "Department A needs 50L budget for [Proposal Name].             │
│  Please allocate from available AOP projects."                  │
└─────────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 3: SPG Reviews & Selects Source Projects                   │
├─────────────────────────────────────────────────────────────────┤
│ Actor: SPG SPOC                                                  │
│ Action:                                                          │
│ - Views cross-util request                                      │
│ - Sees ALL departments' AOP projects                            │
│ - Selects projects from multiple departments:                   │
│                                                                  │
│   Department B - Project X: 20L                                 │
│   Department C - Project Y: 15L                                 │
│   Department D - Project Z: 15L                                 │
│   ─────────────────────────                                     │
│   Total Allocated: 50L ✓                                        │
│                                                                  │
│ - Clicks "Submit for HOD Approval"                              │
│                                                                  │
│ Result:                                                          │
│ - Allocations saved as "pending_hod_approval"                   │
│ - Status = "pending_donor_hod_approval"                         │
└─────────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 4: System Creates HOD Approval Tasks                       │
├─────────────────────────────────────────────────────────────────┤
│ Actor: System                                                    │
│ Action:                                                          │
│ - Identify unique departments from SPG's selections:            │
│   → Department B (HOD-B)                                        │
│   → Department C (HOD-C)                                        │
│   → Department D (HOD-D)                                        │
│                                                                  │
│ - Create approval task for each HOD:                            │
│                                                                  │
│   Task for HOD-B:                                               │
│   "Approve giving 20L from Project X to Department A?"          │
│                                                                  │
│   Task for HOD-C:                                               │
│   "Approve giving 15L from Project Y to Department A?"          │
│                                                                  │
│   Task for HOD-D:                                               │
│   "Approve giving 15L from Project Z to Department A?"          │
│                                                                  │
│ - Send notifications to all donor HODs                          │
└─────────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 5: Donor HODs Approve/Reject (PARALLEL)                    │
├─────────────────────────────────────────────────────────────────┤
│ Actor: HOD-B, HOD-C, HOD-D (in parallel)                        │
│ Action:                                                          │
│                                                                  │
│ HOD-B Reviews:                                                   │
│ - "Give 20L from Project X to Dept A?"                          │
│ - Sees: Project X has 100L available                            │
│ - Decides: ✅ APPROVE or ❌ REJECT                               │
│                                                                  │
│ HOD-C Reviews:                                                   │
│ - "Give 15L from Project Y to Dept A?"                          │
│ - Decides: ✅ APPROVE                                            │
│                                                                  │
│ HOD-D Reviews:                                                   │
│ - "Give 15L from Project Z to Dept A?"                          │
│ - Decides: ✅ APPROVE                                            │
│                                                                  │
│ Result:                                                          │
│ - Each allocation has status: "approved" or "rejected"          │
└─────────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 6: System Evaluates All HOD Decisions                      │
├─────────────────────────────────────────────────────────────────┤
│ Actor: System                                                    │
│ Logic:                                                           │
│                                                                  │
│ CASE A - All HODs Approved:                                     │
│   → Total Allocated = 50L ✓                                     │
│   → Status = "allocated"                                        │
│   → Transfer budgets                                            │
│   → Continue workflow                                           │
│                                                                  │
│ CASE B - Some HODs Rejected:                                    │
│   → Approved: 35L (HOD-C + HOD-D)                               │
│   → Rejected: 20L (HOD-B)                                       │
│   → Shortfall remaining: 15L                                    │
│   → Status = "partially_allocated"                              │
│   → Notify SPG: "HOD-B rejected. Please reallocate 15L"         │
│   → Loop back to STEP 3 (SPG allocates remaining)               │
│                                                                  │
│ CASE C - All HODs Rejected:                                     │
│   → Total Allocated = 0L                                        │
│   → Status = "allocation_failed"                                │
│   → Notify Initiator & SPG                                      │
│   → Proposal rejected (no budget available)                     │
└─────────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 7: Budget Transfer (If Approved)                           │
├─────────────────────────────────────────────────────────────────┤
│ Actor: System                                                    │
│ Action:                                                          │
│                                                                  │
│ For each approved allocation:                                   │
│                                                                  │
│ 1. Department B - Project X:                                    │
│    - Deduct 20L from Project X available budget                 │
│    - Update: available = 100L - 20L = 80L                       │
│                                                                  │
│ 2. Department C - Project Y:                                    │
│    - Deduct 15L from Project Y available budget                 │
│                                                                  │
│ 3. Department D - Project Z:                                    │
│    - Deduct 15L from Project Z available budget                 │
│                                                                  │
│ 4. Department A (Recipient):                                    │
│    - Create budget allocation for proposal                      │
│    - Add 50L to Department A's proposal budget                  │
│    - Link to cross-util request                                 │
│                                                                  │
│ Result:                                                          │
│ - Donor budgets reduced                                         │
│ - Recipient budget increased                                    │
│ - Audit trail created                                           │
└─────────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 8: Notifications Sent                                      │
├─────────────────────────────────────────────────────────────────┤
│ Actor: System                                                    │
│ Notifications:                                                   │
│                                                                  │
│ To Initiator (Dept A):                                          │
│ "✅ Your cross-utilization request has been approved!           │
│  Budget allocated: 50L from 3 departments.                      │
│  Your proposal can now proceed."                                │
│                                                                  │
│ To SPG SPOC:                                                     │
│ "✅ Cross-util allocation complete.                             │
│  All donor HODs approved. Budgets transferred."                 │
│                                                                  │
│ To Donor HODs (B, C, D):                                        │
│ "✅ Your approval processed.                                    │
│  [Amount] transferred from [Project] to Department A."          │
│                                                                  │
│ To Requesting HOD (Dept A HOD):                                 │
│ "✅ Cross-util approved. Proposal [Name] can proceed."          │
└─────────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 9: Proposal Workflow Continues                             │
├─────────────────────────────────────────────────────────────────┤
│ Actor: System                                                    │
│ Action:                                                          │
│ - Cross-util step marked "completed"                            │
│ - Proposal status = "in_approval"                               │
│ - Standard approval workflow begins:                            │
│   → Department A HOD approval                                   │
│   → Finance approval                                            │
│   → CEO approval (if threshold)                                 │
│   → etc.                                                        │
└─────────────────────────────────────────────────────────────────┘
```

---

## 🔴 What We're Missing (Critical Gap)

### Current Implementation:
```python
# We have this:
1. SPG allocates ✅
2. Auto-complete SPG step ✅
3. Continue workflow ✅

# We DON'T have this:
4. Create HOD approval tasks ❌
5. Wait for donor HOD approvals ❌
6. Handle rejections ❌
7. Transfer budgets ❌
8. Send notifications ❌
```

---

## 🛠️ Implementation Required

### Database Schema Additions:

```sql
-- New table: Donor HOD approval tracking
CREATE TABLE cross_util_donor_approvals (
    id UUID PRIMARY KEY,
    cross_util_request_id UUID REFERENCES cross_utilization_requests(id),
    allocation_id UUID REFERENCES cross_utilization_allocations(id),
    donor_department_id UUID REFERENCES departments(id),
    donor_hod_id UUID REFERENCES users(id),
    amount DECIMAL(15,2),
    status VARCHAR(50), -- 'pending', 'approved', 'rejected'
    decision_notes TEXT,
    decided_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);
```

### Workflow Changes:

```python
# After SPG allocates:
def handle_spg_allocation_complete(request_id):
    """
    After SPG selects projects, create HOD approval tasks
    """
    # 1. Get all allocations from SPG
    allocations = get_allocations(request_id)

    # 2. Group by donor department
    dept_allocations = group_by_department(allocations)

    # 3. Create approval task for each donor HOD
    for dept_id, dept_allocs in dept_allocations.items():
        create_donor_hod_approval_task(
            request_id=request_id,
            department_id=dept_id,
            allocations=dept_allocs,
            total_amount=sum(a.amount for a in dept_allocs)
        )

    # 4. Update status
    update_status(request_id, "pending_donor_hod_approval")

    # 5. Send notifications to all donor HODs
    notify_donor_hods(dept_allocations)
```

### API Endpoints Needed:

```python
# 1. Donor HOD views their pending approval
GET /api/v1/finance/cross-utilization/donor-approvals/pending

# 2. Donor HOD approves/rejects
POST /api/v1/finance/cross-utilization/donor-approvals/{approval_id}/decide
{
    "decision": "approved" | "rejected",
    "notes": "Reason for decision"
}

# 3. Check if all donor HODs have decided
GET /api/v1/finance/cross-utilization/{request_id}/donor-approval-status
```

### UI Components Needed:

```typescript
// 1. Donor HOD Approval Screen
<DonorHODApprovalCard
  request={crossUtilRequest}
  myDepartmentAllocations={allocations}
  totalAmount={50}
  onApprove={() => approveDonorAllocation()}
  onReject={() => rejectDonorAllocation()}
/>

// 2. SPG Waiting Screen
<SPGAllocationStatus
  status="pending_donor_hod_approval"
  approvals={donorApprovals}
  // Shows which HODs have approved/pending
/>

// 3. Initiator Status Screen
<CrossUtilStatus
  stage="donor_hod_approval"
  message="Waiting for donor department HODs to approve budget transfer"
  approvals={donorApprovals}
/>
```

---

## 📊 State Machine

```
External Cross-Util States:

1. draft                    → SPG allocating
2. pending_donor_hod_approval → Waiting for donor HODs
3. partially_allocated      → Some HODs approved, some rejected
4. allocation_failed        → All HODs rejected
5. allocated                → All HODs approved, budget transferred
6. completed                → Workflow finished
```

---

## 🚨 Impact Assessment

### For Monday GO/NO-GO:

**Option A: Implement Full Flow** ❌
- Time Required: 2-3 days
- Risk: High (new feature, limited testing time)
- **Recommendation:** NO - too risky

**Option B: Document as Phase 2** ⚠️
- Time Required: 2 hours (documentation)
- Risk: Medium (customer might say NO-GO)
- **Recommendation:** MAYBE

**Option C: Simplified Approval** ✅
- Time Required: 4-6 hours
- Risk: Low-Medium
- **Recommendation:** YES - Best compromise

---

## ✅ Recommended Approach for Monday

### Simplified Multi-HOD Approval (Quick Implementation):

```
1. SPG allocates from projects ✅ (Already works)

2. System identifies donor departments:
   - Department B
   - Department C
   - Department D

3. Create SEQUENTIAL approval steps (simpler than parallel):
   - Step 1: HOD-B approves Project X allocation
   - Step 2: HOD-C approves Project Y allocation
   - Step 3: HOD-D approves Project Z allocation

4. If any HOD rejects → Notify SPG → Loop back

5. If all approve → Transfer budgets → Continue
```

### Why This Works:
- ✅ Meets customer requirement (HOD approval)
- ✅ Can implement quickly (reuse existing workflow engine)
- ✅ Lower risk (sequential is simpler than parallel)
- ⚠️  Slight inefficiency (sequential not parallel) - but OK for demo

---

## 📝 Questions for Customer (Monday)

Before committing to full implementation:

1. **Parallel vs Sequential:**
   "Should donor HODs approve in parallel or can it be sequential?"

2. **Rejection Handling:**
   "If one HOD rejects, should SPG reallocate or should the entire request fail?"

3. **Partial Approval:**
   "Can a proposal proceed with partial budget if some HODs reject?"

4. **Notification Preferences:**
   "What notifications do you need at each step?"

5. **Budget Transfer Timing:**
   "Should budget transfer immediately on approval or after proposal is fully approved?"

---

## 🎯 Action Plan for Today

### Immediate (Next 2 Hours):
1. ✅ Document this gap clearly
2. ⏭️ Test current external flow (WITHOUT donor HOD approval)
3. ⏭️ Prepare demo showing: "SPG allocates → [Manual HOD approval step] → Continue"

### Before Monday:
4. ⏭️ Create UI mockup for donor HOD approval screen
5. ⏭️ Estimate effort for full implementation
6. ⏭️ Prepare Phase 2 story/proposal

### If Customer Says "Must Have for GO":
7. Implement simplified sequential approval (4-6 hours)
8. Test thoroughly
9. Deploy for demo

---

## 💡 Recommendation

**For Monday GO/NO-GO Demo:**

Show what we have + clearly explain the gap:

```
"Here's the flow we've implemented:
1. Initiator creates proposal ✅
2. SPG selects projects from multiple departments ✅
3. [GAP] Donor HODs need to approve their budget transfer
4. Budget is transferred ✅ (logic ready)
5. Workflow continues ✅

The donor HOD approval step requires 1-2 days additional development.
We can deliver this in Phase 1.1 (Week 1 post-launch)."
```

**Be transparent:** Better to be honest about the gap than to have customer discover it in production.

---

**Next Steps:**
1. Confirm understanding with customer
2. Decide: Ship without it + add in Phase 1.1 OR delay GO for 2 days
3. If proceed without: Document thoroughly for Phase 1.1

What do you think? Should we implement the simplified version today or document for Phase 2?

