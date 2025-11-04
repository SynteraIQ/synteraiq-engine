# Proposal Status Lifecycle: Design Discussion

**Current Date:** 2025-11-04
**Context:** Discussing when `submitted` status transitions to other statuses

---

## Current Statuses (8 Total)

```python
PROPOSAL_STATUS_DRAFT = "draft"                    # User editing
PROPOSAL_STATUS_SUBMITTED = "submitted"            # NEW: Workflow starting
PROPOSAL_STATUS_PENDING_APPROVAL = "pending_approval"  # Awaiting approver action
PROPOSAL_STATUS_APPROVED = "approved"              # Fully approved
PROPOSAL_STATUS_REJECTED = "rejected"              # Rejected at any level
PROPOSAL_STATUS_ON_HOLD = "on_hold"                # Paused by approver
PROPOSAL_STATUS_CANCELLED = "cancelled"            # System/admin cancelled
PROPOSAL_STATUS_WITHDRAWN = "withdrawn"            # User withdrew
```

---

## Key Questions

### 1. **When does `submitted` → `pending_approval`?**

**Option A: Immediately when first step starts (Current)**
```python
# workflow_persistence.py - record_step_started()
if step_run.sequence == 0:  # First step
    proposal.status = 'pending_approval'  # ✅ First approver can act
    proposal.is_locked = True
```

**Option B: After trigger step completes**
```python
# workflow_persistence.py - record_step_completed()
if step_run.step_type == 'trigger':
    proposal.status = 'pending_approval'  # After initiation completes
```

**Option C: Keep `submitted` until human action needed**
```python
# Only change when APPROVAL step starts (not trigger/automation)
if step_run.step_type == 'approval' and step_run.sequence == 1:
    proposal.status = 'pending_approval'
```

**Recommendation:** **Option A** (Current) - Most intuitive for users

---

### 2. **What about cross-utilization workflows?**

Cross-util proposals have **2 phases:**
1. **Budget Allocation Phase** (HOD/SPG allocate sources)
2. **Main Approval Phase** (Standard approval chain)

**Question:** Should we have intermediate statuses?

**Option A: Single `pending_approval` for both phases**
```python
# Simple - one status for all approvals
'submitted' → 'pending_approval' → 'approved'/'rejected'
```

**Option B: Separate statuses for phases**
```python
# More granular
'submitted' → 'pending_budget_allocation' → 'pending_approval' → 'approved'/'rejected'
```

**Recommendation:** **Option A** (Simple) - Use workflow step metadata to show phase

---

### 3. **What if Temporal workflow fails to start?**

**Current Behavior (Fixed):**
```python
# workflow_submission_service.py
try:
    temporal_workflow_id = await self._start_temporal_workflow(...)
except Exception:
    # Rollback transaction - proposal stays 'draft' ✅
    raise BusinessException("Failed to start workflow")
```

**Status:** `draft` (unchanged - correct!)

---

### 4. **What if proposal is locked but workflow never progresses?**

**Auto-Recovery Mechanism (Implemented):**
```python
# workflow_recovery_service.py
stuck_proposals = await repo.find_stuck_proposals(
    status='submitted',
    lock_timeout_expired=True  # 30 minutes
)

for proposal in stuck_proposals:
    proposal.status = 'draft'  # Reset to editable
    proposal.is_locked = False
    proposal.workflow_run_id = None
    # Log for admin investigation
```

**Status:** `submitted` → `draft` (auto-recovery)

---

## Proposed Status Lifecycle (Complete)

### **State Machine**

```
                    ┌─────────────────┐
                    │      DRAFT      │ ← User editing
                    │   (unlocked)    │
                    └────────┬────────┘
                             │
                   User clicks "Submit"
                             │
                             ▼
                    ┌─────────────────┐
                    │   SUBMITTED     │ ← Workflow starting (30s timeout)
                    │   (locked)      │
                    └────────┬────────┘
                             │
              ┌──────────────┴──────────────┐
              │                             │
    Workflow starts ✅            Timeout after 30s ❌
              │                             │
              ▼                             ▼
     ┌─────────────────┐            ┌─────────────────┐
     │ PENDING_APPROVAL│            │  AUTO-RECOVERY  │
     │   (locked)      │            │  → DRAFT        │
     └────────┬────────┘            └─────────────────┘
              │
      Approvers review
              │
     ┌────────┼────────┐
     │        │        │
     ▼        ▼        ▼
┌────────┐ ┌─────┐ ┌─────────┐
│APPROVED│ │ON_  │ │REJECTED │
│        │ │HOLD │ │         │
└────────┘ └──┬──┘ └─────────┘
              │
         Admin/Approver
         releases hold
              │
              ▼
     ┌─────────────────┐
     │ PENDING_APPROVAL│
     │   (unlocked)    │
     └─────────────────┘
```

### **User Actions (Any Time)**

```
From: draft, submitted, pending_approval
Action: User withdraws proposal
Result: → WITHDRAWN (terminal state)

From: any status (before approved)
Action: Admin cancels
Result: → CANCELLED (terminal state)
```

---

## Status Transition Rules

### **1. DRAFT → SUBMITTED**
**Trigger:** User clicks "Submit for Approval"
**Conditions:**
- ✅ All required fields filled
- ✅ Proposal validation passes
- ✅ No workflow currently running

**What Happens:**
```python
1. proposal.status = 'submitted'
2. proposal.is_locked = True
3. proposal.lock_timeout = now() + 30 seconds
4. Start Temporal workflow (async)
5. If Temporal fails → rollback → stays 'draft'
```

---

### **2. SUBMITTED → PENDING_APPROVAL**
**Trigger:** First workflow step starts executing
**Conditions:**
- ✅ Temporal workflow started successfully
- ✅ First step (trigger step) starts

**What Happens:**
```python
# workflow_persistence.py - record_step_started()
if step_run.sequence == 0:  # First step
    proposal.status = 'pending_approval'
    proposal.lock_timeout = None  # Clear timeout (healthy workflow)
    # Notification: "Your proposal is now pending approval"
```

**Timeline:** Usually < 1 second after submission

---

### **3. SUBMITTED → DRAFT (Auto-Recovery)**
**Trigger:** `lock_timeout` expires (no workflow progress)
**Conditions:**
- ❌ Workflow failed to start or crashed
- ⏰ 30 seconds elapsed since submission

**What Happens:**
```python
# workflow_recovery_service.py (scheduled job - runs every minute)
if proposal.status == 'submitted' and now() > proposal.lock_timeout:
    proposal.status = 'draft'
    proposal.is_locked = False
    proposal.workflow_run_id = None
    # Notification: "Submission failed, please try again"
```

---

### **4. PENDING_APPROVAL → APPROVED**
**Trigger:** All approval steps completed with "approve" decision
**Conditions:**
- ✅ Every approver approved
- ✅ No rejections
- ✅ Cross-util allocations completed (if applicable)

**What Happens:**
```python
# workflow_persistence.py - record_workflow_completed()
if workflow_status == 'completed' and all_approved:
    proposal.status = 'approved'
    proposal.is_locked = False  # Allow post-approval actions
    # Notification: "Proposal approved! Budget allocated."
```

---

### **5. PENDING_APPROVAL → REJECTED**
**Trigger:** Any approver rejects
**Conditions:**
- ❌ At least one rejection

**What Happens:**
```python
# workflow_persistence.py - record_step_completed()
if decision == 'reject':
    proposal.status = 'rejected'
    proposal.is_locked = False  # Allow viewing/learning
    # Notification: "Proposal rejected by [Approver Name]"
    # Include rejection reason/comments
```

---

### **6. PENDING_APPROVAL → ON_HOLD**
**Trigger:** Approver clicks "Put On Hold"
**Conditions:**
- ⚠️ More information needed
- ⚠️ External dependency (vendor quote, compliance review)

**What Happens:**
```python
# approval_service.py - hold_workflow()
proposal.status = 'on_hold'
proposal.is_locked = True  # Still locked (not editable)
# Temporal workflow paused
# Notification: "Proposal on hold: [Reason]"
```

---

### **7. ON_HOLD → PENDING_APPROVAL**
**Trigger:** Approver/Admin clicks "Resume"
**Conditions:**
- ✅ Hold reason resolved

**What Happens:**
```python
# approval_service.py - release_workflow()
proposal.status = 'pending_approval'
proposal.is_locked = True  # Still in approval
# Temporal workflow resumes
# Notification: "Proposal resumed by [Name]"
```

---

### **8. ANY → WITHDRAWN (User Action)**
**Trigger:** Submitter clicks "Withdraw Proposal"
**Conditions:**
- ✅ User is original submitter
- ✅ Proposal not yet approved

**Allowed From:** `draft`, `submitted`, `pending_approval`, `on_hold`
**Not Allowed From:** `approved`, `rejected`, `cancelled`, `withdrawn`

**What Happens:**
```python
# proposal_service.py - withdraw_proposal()
proposal.status = 'withdrawn'
proposal.is_locked = False
# Cancel Temporal workflow
# Release budget reservations
# Notification: "[User] withdrew their proposal"
```

---

### **9. ANY → CANCELLED (Admin Action)**
**Trigger:** Admin clicks "Cancel Proposal"
**Conditions:**
- ✅ User has admin privileges
- ✅ Proposal not yet approved

**Allowed From:** Any status except `approved`

**What Happens:**
```python
# proposal_service.py - cancel_proposal()
proposal.status = 'cancelled'
proposal.is_locked = False
# Cancel Temporal workflow
# Release budget reservations
# Notification: "Proposal cancelled by admin: [Reason]"
```

---

## Status Properties

### **Terminal Statuses** (No further transitions)
```python
TERMINAL_STATUSES = [
    'approved',     # Success - proposal executed
    'rejected',     # Denied - cannot resubmit
    'withdrawn',    # User cancelled
    'cancelled'     # Admin cancelled
]
```

### **Active Statuses** (Workflow in progress)
```python
ACTIVE_STATUSES = [
    'submitted',          # Starting workflow
    'pending_approval',   # Awaiting approver
    'on_hold'            # Paused (waiting for info)
]
```

### **Editable Status**
```python
EDITABLE_STATUS = 'draft'  # Only this status allows editing
```

---

## Budget Impact by Status

| Status | Budget Reserved? | Budget Allocated? | Can Edit? |
|--------|------------------|-------------------|-----------|
| `draft` | ✅ Yes (tentative) | ❌ No | ✅ Yes |
| `submitted` | ✅ Yes | ❌ No | ❌ No |
| `pending_approval` | ✅ Yes | ❌ No | ❌ No |
| `on_hold` | ✅ Yes | ❌ No | ❌ No |
| `approved` | ✅ Yes | ✅ Yes | ❌ No |
| `rejected` | ❌ Released | ❌ No | ❌ No |
| `withdrawn` | ❌ Released | ❌ No | ❌ No |
| `cancelled` | ❌ Released | ❌ No | ❌ No |

**Budget Tables Impact:**
```python
# draft, submitted, pending_approval, on_hold:
aop_project_year.reserved_amount += proposal.amount

# approved:
aop_project_year.reserved_amount -= proposal.amount
aop_project_year.allocated_amount += proposal.amount

# rejected, withdrawn, cancelled:
aop_project_year.reserved_amount -= proposal.amount
```

---

## UI Display (Status Badges)

### **Color Coding**
```typescript
const STATUS_COLORS = {
  draft: 'gray',              // 🟤 Neutral
  submitted: 'blue',          // 🔵 Info - in progress
  pending_approval: 'yellow', // 🟡 Warning - action needed
  on_hold: 'orange',          // 🟠 Alert - paused
  approved: 'green',          // 🟢 Success
  rejected: 'red',            // 🔴 Error
  withdrawn: 'gray',          // ⚫ Neutral/Final
  cancelled: 'red'            // 🔴 Error/Final
}
```

### **Status Messages**
```typescript
const STATUS_MESSAGES = {
  draft: "Draft - Not submitted",
  submitted: "Submitting...",
  pending_approval: "Pending Approval",
  on_hold: "On Hold - Awaiting Information",
  approved: "Approved ✓",
  rejected: "Rejected",
  withdrawn: "Withdrawn by Submitter",
  cancelled: "Cancelled by Admin"
}
```

---

## Key Design Decisions

### ✅ **Decision 1: Keep `submitted` as intermediate state**

**Why:**
- User gets immediate feedback ("Submitting...")
- System can recover if Temporal fails
- Clear distinction between "clicked submit" and "workflow started"

**Alternative Rejected:** Go directly `draft` → `pending_approval`
- **Problem:** If Temporal fails, proposal stuck in `pending_approval` forever

---

### ✅ **Decision 2: Auto-recovery after 30 seconds**

**Why:**
- User can retry if submission fails
- No orphaned proposals in `submitted` state
- Clear timeout period (visible to user)

**Alternative Rejected:** Manual admin intervention
- **Problem:** Poor UX, support burden

---

### ✅ **Decision 3: Single `pending_approval` for all approval types**

**Why:**
- Simple mental model for users
- Workflow steps show granular detail (HOD, SPG, CFO, etc.)
- Proposal status focuses on "user action" not "workflow phase"

**Alternative Rejected:** `pending_budget_allocation`, `pending_hod`, `pending_cfo`
- **Problem:** Too many statuses, confusing for users

---

### ✅ **Decision 4: `on_hold` is resumable**

**Why:**
- Approver needs more info (vendor quote, compliance doc)
- Workflow can continue once info received
- Not a rejection (proposal still valid)

**Alternative Rejected:** `on_hold` is terminal
- **Problem:** Forces user to create new proposal for same request

---

### ✅ **Decision 5: Terminal statuses unlock proposal**

**Why:**
- Users can view details, download attachments
- System can archive/report on completed proposals
- No need to keep locked after decision made

**Exception:** `approved` proposals remain locked if they enter "execution" phase

---

## Open Questions

### **Q1: Should `approved` proposals be editable for execution updates?**

**Scenario:** Proposal approved for ₹10L, but actual spend is ₹9.5L

**Option A:** Create separate "Execution" entity
```python
# Proposal stays locked
proposal.status = 'approved'  # Immutable

# Track actual spend separately
execution = ProposalExecution(
    proposal_id=proposal.id,
    approved_amount=1000000,
    actual_amount=950000,
    status='completed'
)
```

**Option B:** Update proposal after approval
```python
# Proposal becomes editable for execution fields only
proposal.status = 'approved'
proposal.actual_amount = 950000  # Editable
proposal.execution_status = 'completed'
```

**Recommendation:** **Option A** - Separate execution tracking

---

### **Q2: Should we track "resubmission" for rejected proposals?**

**Scenario:** Proposal rejected due to incomplete info, user fixes and resubmits

**Option A:** New proposal (current behavior)
```python
# User creates new proposal
new_proposal.status = 'draft'
# No link to old rejected proposal
```

**Option B:** Resubmission tracking
```python
# Link to previous attempt
new_proposal.resubmission_of_id = old_proposal.id
old_proposal.status = 'rejected'
# History shows attempts: Rejected → Resubmitted → Approved
```

**Recommendation:** **Option B** - Track resubmissions for audit trail

---

### **Q3: What about "Expired" status for old drafts?**

**Scenario:** User creates draft, never submits, sits for 6 months

**Option A:** Leave as `draft` forever
```python
# No cleanup
SELECT * FROM proposals WHERE status = 'draft'
-- Returns drafts from 2 years ago 😬
```

**Option B:** Auto-expire after N days
```python
# Scheduled job
if proposal.status == 'draft' and age > 90_days:
    proposal.status = 'expired'
    # Release budget reservation
```

**Recommendation:** **Option B** - Auto-expire after 90 days with notification

---

## Implementation Checklist

### Backend Changes
- [x] Add `PROPOSAL_STATUS_SUBMITTED` constant
- [x] Update `ProposalStatus` Literal type
- [x] Update check constraint in migration
- [ ] Add status transition validation in entity
- [ ] Update status change events/audit trail
- [ ] Add auto-recovery scheduled job
- [ ] Add status transition history table (optional)

### Service Layer
- [x] `workflow_submission_service.py` - Set `submitted` on submit
- [x] `workflow_persistence.py` - Change to `pending_approval` on first step
- [x] `workflow_recovery_service.py` - Auto-recover stuck proposals
- [ ] `proposal_service.py` - Add status transition methods
  - [ ] `withdraw_proposal()`
  - [ ] `cancel_proposal()`

### API Layer
- [ ] Add `POST /proposals/{id}/withdraw` endpoint
- [ ] Add `POST /proposals/{id}/cancel` endpoint (admin only)
- [ ] Update status filter in list endpoint
- [ ] Add status transition history endpoint

### Frontend
- [ ] Update status badge colors
- [ ] Add "Withdraw" button (for submitter)
- [ ] Add "Cancel" button (for admins)
- [ ] Show status transition history
- [ ] Add loading state for "Submitting..." (30s)

### Testing
- [ ] Unit test: Status transition validation
- [ ] Integration test: Submission → workflow start → approval
- [ ] Integration test: Auto-recovery (mock Temporal failure)
- [ ] E2E test: Full lifecycle (draft → approved)
- [ ] E2E test: Withdrawal flow
- [ ] E2E test: Hold/resume flow

---

## Summary

**8 Statuses, 3 Categories:**

### **Active Workflow** (3)
1. `submitted` - Workflow starting (< 30s)
2. `pending_approval` - Awaiting approver action
3. `on_hold` - Paused (awaiting information)

### **Terminal Success** (1)
4. `approved` - Proposal approved and budget allocated

### **Terminal Failure** (3)
5. `rejected` - Denied by approver
6. `withdrawn` - Cancelled by submitter
7. `cancelled` - Cancelled by admin

### **Pre-Submit** (1)
8. `draft` - User editing (not submitted)

**Key Insight:** Keep proposal status **simple** (user-facing), use workflow step details for **granular** progress.

