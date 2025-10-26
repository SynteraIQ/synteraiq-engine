# Temporal Workflows Design - CapEx System

**Date:** October 26, 2025
**Context:** Define all Temporal workflows needed for CapEx approval + cross-utilization

---

## 🎯 **Core Question**

How many workflows do we need and how do they interact?

**Options:**
1. **Single Workflow:** CapEx Proposal Workflow (handles everything)
2. **Two Workflows:** Proposal Workflow + Cross-Util Workflow (separate)
3. **Three Workflows:** Proposal + Cross-Util + Approval Chain (modular)

---

## 📊 **Option 1: Single Monolithic Workflow** (Not Recommended)

### **Workflow: `CapExProposalWorkflow`**

**Steps:**
```
1. Start
2. Validate Proposal
3. Check Budget
   ↓
   ├─ Sufficient → Skip to Step 6
   │
   └─ Insufficient → Cross-Utilization Sub-Flow
       ├─ 4a. Wait for Cross-Util Request Creation
       ├─ 4b. Wait for HOD Approval
       ├─ 4c. Wait for SPG (if needed)
       ├─ 4d. Wait for Source HODs (if external)
       ├─ 4e. Wait for SPG Final
       └─ 4f. Transfer Budgets
   ↓
6. Match Approval Matrix
7. Resolve Approval Chain
8. For each approval level:
   ├─ Send notification
   ├─ Wait for approval/rejection
   └─ Next level
9. Final Approval
10. Complete
```

**Problems:**
- ❌ Very complex single workflow
- ❌ Hard to maintain
- ❌ Cannot reuse cross-util for other entities (e.g., hiring requests)
- ❌ Difficult to test individual flows

---

## 📊 **Option 2: Two Workflows** (Recommended)

### **Workflow 1: `CapExProposalWorkflow`**

**Purpose:** Main orchestration for CapEx proposal lifecycle

**Steps:**
```python
@workflow.defn
class CapExProposalWorkflow:

    @workflow.run
    async def run(self, proposal_id: UUID):
        # 1. Validate
        proposal = await activities.validate_proposal(proposal_id)

        # 2. Check Budget
        budget_status = await activities.check_budget(proposal_id)

        # 3. Cross-Util (if needed)
        if budget_status.shortfall > 0:
            # Start child workflow for cross-util
            cross_util_result = await workflow.execute_child_workflow(
                CrossUtilizationWorkflow.run,
                args=[proposal_id, budget_status.shortfall]
            )

            if cross_util_result.status != "approved":
                # Cross-util rejected → Reject proposal
                return await activities.reject_proposal(
                    proposal_id,
                    reason="Cross-utilization request rejected"
                )

        # 4. Match Approval Matrix
        approval_config = await activities.match_approval_matrix(proposal_id)

        # 5. Execute Approval Chain
        for level in approval_config.levels:
            # Resolve approver
            approver = await activities.resolve_approver(
                business_role_id=level.business_role_id,
                department_id=proposal.department_id,
                workspace_id=proposal.workspace_id
            )

            # Wait for approval
            approval_result = await workflow.wait_condition(
                lambda: self.approval_received,
                timeout=timedelta(hours=level.sla_hours or 48)
            )

            if not approval_result.approved:
                return await activities.reject_proposal(proposal_id)

        # 6. Final Approval
        return await activities.approve_proposal(proposal_id)
```

**Responsibilities:**
- ✅ Orchestrate entire proposal flow
- ✅ Call cross-util as child workflow
- ✅ Handle approval chain
- ✅ Final decision

---

### **Workflow 2: `CrossUtilizationWorkflow`**

**Purpose:** Handle cross-utilization request independently

**Steps:**
```python
@workflow.defn
class CrossUtilizationWorkflow:

    @workflow.run
    async def run(self, proposal_id: UUID, shortfall_amount: Decimal):
        # 1. Wait for user to create request (UI action)
        request = await workflow.wait_condition(
            lambda: self.cross_util_request_created,
            timeout=timedelta(hours=24)  # User has 24h to create request
        )

        if not request:
            # User didn't create request → Reject
            return {"status": "timeout", "message": "No cross-util request created"}

        # 2. Wait for HOD Approval
        hod_result = await workflow.wait_condition(
            lambda: self.hod_decision_received,
            timeout=timedelta(hours=48)
        )

        if not hod_result.approved:
            return {"status": "rejected_by_hod"}

        # 3. Check if SPG needed
        if request.type == "external" or hod_result.total < request.requested_amount:
            # 3a. Wait for SPG Allocation (external only)
            if request.type == "external":
                spg_allocation = await workflow.wait_condition(
                    lambda: self.spg_allocated,
                    timeout=timedelta(hours=72)
                )

                # 3b. Wait for Source HOD Approvals
                source_hod_results = await workflow.wait_condition(
                    lambda: self.all_source_hods_responded,
                    timeout=timedelta(hours=96)
                )

            # 3c. Wait for SPG Final Approval
            spg_final = await workflow.wait_condition(
                lambda: self.spg_final_decision,
                timeout=timedelta(hours=48)
            )

            if not spg_final.approved:
                return {"status": "rejected_by_spg"}

        # 4. Transfer Budgets
        transfer_result = await activities.transfer_budgets(request.id)

        # 5. Complete
        return {
            "status": "approved",
            "transferred_amount": transfer_result.total_transferred
        }
```

**Responsibilities:**
- ✅ Manage cross-util lifecycle
- ✅ Wait for user/admin actions
- ✅ Handle HOD → SPG → Source HOD flow
- ✅ Transfer budgets
- ✅ Return result to parent workflow

---

## 🔄 **Workflow Interaction**

```
┌─────────────────────────────────────────────────────────┐
│ CapExProposalWorkflow                                   │
│                                                         │
│ 1. Validate Proposal                                    │
│ 2. Check Budget                                         │
│    ↓                                                    │
│    IF shortfall > 0:                                    │
│    ┌───────────────────────────────────────────┐       │
│    │ START CHILD: CrossUtilizationWorkflow     │       │
│    │                                           │       │
│    │ 1. Wait for request creation             │       │
│    │ 2. Wait for HOD approval                 │       │
│    │ 3. [If needed] SPG flow                  │       │
│    │ 4. Transfer budgets                      │       │
│    │ 5. Return: approved/rejected             │       │
│    └───────────────────┬───────────────────────┘       │
│    ↓                   │                                │
│    IF approved: Continue                                │
│    IF rejected: Reject proposal                         │
│    ↓                                                    │
│ 3. Match Approval Matrix                                │
│ 4. Execute Approval Chain                               │
│ 5. Final Approval                                       │
│ 6. Complete                                             │
└─────────────────────────────────────────────────────────┘
```

**Key Points:**
- Parent workflow waits for child to complete
- Child workflow is self-contained (can be reused for other entities)
- If child fails, parent handles the failure

---

## 🏗️ **Workflow Activities**

### **CapExProposal Activities**

```python
# 1. Validation
@activity.defn
async def validate_proposal(proposal_id: UUID) -> Proposal:
    """Validate proposal data."""

# 2. Budget Check
@activity.defn
async def check_budget_availability(proposal_id: UUID) -> BudgetStatus:
    """
    Check if department has sufficient budget.

    Returns: {
        available: Decimal,
        required: Decimal,
        shortfall: Decimal,
        has_sufficient: bool
    }
    """

# 3. Approval Matrix Matching
@activity.defn
async def match_approval_matrix(proposal_id: UUID) -> ApprovalConfig:
    """
    Match proposal to approval matrix based on amount, budget status.

    Returns: {
        matrix_id: UUID,
        chain_id: UUID,
        levels: [{business_role_id, level_order}, ...]
    }
    """

# 4. Approver Resolution
@activity.defn
async def resolve_approver(
    business_role_id: UUID,
    department_id: UUID,
    workspace_id: UUID,
    account_id: UUID
) -> User:
    """
    Resolve actual user for a business role in given context.

    Uses RoleMap to find user based on scope:
    - department scope → match department_id
    - workspace scope → match workspace_id
    - account scope → match account_id
    """

# 5. Send Notification
@activity.defn
async def send_approval_notification(
    proposal_id: UUID,
    approver_user_id: UUID,
    level_info: dict
):
    """Send notification to approver."""

# 6. Final Actions
@activity.defn
async def approve_proposal(proposal_id: UUID):
    """Mark proposal as approved."""

@activity.defn
async def reject_proposal(proposal_id: UUID, reason: str):
    """Mark proposal as rejected."""
```

---

### **CrossUtilization Activities**

```python
# 1. Request Creation (triggered by user)
@activity.defn
async def validate_cross_util_request(request_id: UUID) -> CrossUtilRequest:
    """Validate cross-util request was created by user."""

# 2. HOD Approval
@activity.defn
async def notify_hod_for_cross_util(request_id: UUID):
    """Notify requesting dept HOD."""

# 3. SPG Allocation
@activity.defn
async def notify_spg_for_allocation(request_id: UUID):
    """Notify SPG to allocate sources."""

# 4. Source HOD Notifications
@activity.defn
async def notify_source_hods(allocation_ids: List[UUID]):
    """Notify source department HODs."""

# 5. Budget Transfer
@activity.defn
async def transfer_budgets(request_id: UUID) -> TransferResult:
    """
    Execute budget transfers.

    For each allocation:
    1. Deduct from source project
    2. Add to requesting department
    3. Create audit trail
    """
```

---

## 🎭 **Signals (User/Admin Actions)**

### **CapExProposalWorkflow Signals**

```python
@workflow.signal
def approval_received(self, level: int, approved: bool, approver_id: UUID):
    """Signal when approver makes decision."""
    self.approval_decisions[level] = {
        "approved": approved,
        "approver_id": approver_id,
        "timestamp": datetime.utcnow()
    }
```

---

### **CrossUtilizationWorkflow Signals**

```python
@workflow.signal
def cross_util_request_created(self, request_id: UUID):
    """Signal when user creates cross-util request in UI."""
    self.request_id = request_id
    self.cross_util_request_created = True

@workflow.signal
def hod_decision_received(self, approved: bool, edited_allocations: list):
    """Signal when HOD approves/rejects."""
    self.hod_decision = {
        "approved": approved,
        "allocations": edited_allocations,
        "total": sum(a.amount for a in edited_allocations)
    }

@workflow.signal
def spg_allocated(self, allocations: list):
    """Signal when SPG allocates sources (external)."""
    self.spg_allocations = allocations

@workflow.signal
def source_hod_responded(self, allocation_id: UUID, approved: bool, edits: dict):
    """Signal when source HOD responds."""
    self.source_hod_responses[allocation_id] = {
        "approved": approved,
        "edits": edits
    }

@workflow.signal
def spg_final_decision(self, approved: bool):
    """Signal when SPG makes final decision."""
    self.spg_final_approved = approved
```

---

## 🔄 **Complete Workflow Sequences**

### **Scenario 1: Budget Sufficient (No Cross-Util)**

```
CapExProposalWorkflow:
  1. validate_proposal() ✅
  2. check_budget() → sufficient ✅
  3. match_approval_matrix() → CEO (> ₹20L)
  4. resolve_approver(CEO, account_scope) → Alex
  5. send_notification(Alex)
  6. wait_for_signal(approval_received)
     ← [USER: Alex approves in UI]
  7. approve_proposal() ✅
  8. Complete

Duration: 1-3 days (depending on CEO response)
```

---

### **Scenario 2: Internal Cross-Util (HOD Sufficient)**

```
CapExProposalWorkflow:
  1. validate_proposal() ✅
  2. check_budget() → shortfall: ₹20L ⚠️
  3. START CHILD WORKFLOW: CrossUtilizationWorkflow(₹20L)
     │
     ┌────────────────────────────────────────────────┐
     │ CrossUtilizationWorkflow (Child)               │
     │                                                │
     │ 1. wait_for_signal(cross_util_request_created) │
     │    ← [USER: Creates request, selects projects] │
     │    ✅ Internal, Total: ₹20L                    │
     │                                                │
     │ 2. notify_hod_for_cross_util()                │
     │                                                │
     │ 3. wait_for_signal(hod_decision_received)     │
     │    ← [HOD: Edits amounts, approves]           │
     │    ✅ Edited Total: ₹20L (equals requested)   │
     │                                                │
     │ 4. Check: total == requested? YES             │
     │    → Skip SPG (direct approval)               │
     │                                                │
     │ 5. transfer_budgets()                         │
     │    ✅ Budget transferred                       │
     │                                                │
     │ 6. Return: {status: "approved", amount: ₹20L} │
     └────────────────────────────────────────────────┘
     │
     ↓ (Child complete, parent resumes)
  4. match_approval_matrix() → CEO (₹50L)
  5. resolve_approver(CEO) → Alex
  6. wait_for_signal(approval_received)
     ← [Alex approves]
  7. approve_proposal() ✅
  8. Complete

Duration: 3-7 days (cross-util: 1-3 days, approval: 1-2 days)
```

---

### **Scenario 3: Internal Cross-Util (HOD Insufficient → SPG)**

```
CapExProposalWorkflow:
  1. validate_proposal() ✅
  2. check_budget() → shortfall: ₹20L
  3. START CHILD: CrossUtilizationWorkflow(₹20L)
     │
     ┌────────────────────────────────────────────────┐
     │ CrossUtilizationWorkflow                       │
     │                                                │
     │ 1. wait_for_signal(cross_util_request_created) │
     │    ← [USER: Internal, ₹20L]                   │
     │                                                │
     │ 2. wait_for_signal(hod_decision_received)     │
     │    ← [HOD: Edits, Total: ₹18L]                │
     │    ⚠️ Total < Requested (₹18L < ₹20L)         │
     │                                                │
     │ 3. Trigger SPG for remaining ₹2L              │
     │                                                │
     │ 4. wait_for_signal(spg_allocated)             │
     │    ← [SPG: Allocates ₹2L from Marketing]      │
     │                                                │
     │ 5. wait_for_signal(spg_final_decision)        │
     │    ← [SPG: Final approve]                     │
     │                                                │
     │ 6. transfer_budgets() ✅                       │
     │                                                │
     │ 7. Return: {status: "approved"}               │
     └────────────────────────────────────────────────┘
     │
  4. Continue to approval chain...
```

---

### **Scenario 4: External Cross-Util (Full SPG Flow)**

```
CapExProposalWorkflow:
  1. validate_proposal() ✅
  2. check_budget() → shortfall: ₹20L
  3. START CHILD: CrossUtilizationWorkflow(₹20L)
     │
     ┌────────────────────────────────────────────────┐
     │ CrossUtilizationWorkflow                       │
     │                                                │
     │ 1. wait_for_signal(cross_util_request_created) │
     │    ← [USER: External, justification]          │
     │                                                │
     │ 2. wait_for_signal(hod_decision_received)     │
     │    ← [Requesting HOD: Approves justification] │
     │    Status: pending_spg_allocation             │
     │                                                │
     │ 3. notify_spg_for_allocation()                │
     │                                                │
     │ 4. wait_for_signal(spg_allocated)             │
     │    ← [SPG: Allocates sources]                 │
     │    - ₹10L from Marketing Project A            │
     │    - ₹7L from HR Project B                    │
     │    - ₹3L from Finance Project C               │
     │    Status: pending_source_hod_approval        │
     │                                                │
     │ 5. notify_source_hods([Marketing, HR, Finance])│
     │                                                │
     │ 6. wait_for_signal(all_source_hods_responded) │
     │    ← [Marketing HOD: Approves, edits to ₹8L]  │
     │    ← [HR HOD: Approves ₹7L]                   │
     │    ← [Finance HOD: Rejects ₹3L]               │
     │    New Total: ₹15L (< ₹20L) ⚠️                │
     │                                                │
     │ 7. notify_spg_of_changes()                    │
     │                                                │
     │ 8. wait_for_signal(spg_final_decision)        │
     │    ← [SPG: Adds ₹5L from Admin, approves]     │
     │    Final Total: ₹20L ✅                        │
     │                                                │
     │ 9. transfer_budgets() ✅                       │
     │                                                │
     │ 10. Return: {status: "approved"}              │
     └────────────────────────────────────────────────┘
     │
  4. Continue to approval chain...
```

---

## 🎯 **Workflow Design Decision**

### **Recommended: Option 2 (Two Workflows)**

**Why?**

1. **Separation of Concerns:**
   - Proposal workflow = orchestration
   - Cross-util workflow = budget reallocation (reusable!)

2. **Reusability:**
   - CrossUtilizationWorkflow can be used for:
     - CapEx proposals
     - Hiring requests (future)
     - Any entity needing budget reallocation

3. **Testability:**
   - Test cross-util flow independently
   - Test proposal flow independently
   - Test integration separately

4. **Maintainability:**
   - Each workflow has clear responsibility
   - Easier to debug
   - Easier to enhance

5. **Temporal Best Practices:**
   - Child workflows for sub-processes
   - Parent orchestrates
   - Clean separation

---

## 📁 **File Structure**

```
core_platform/workflows/
├── capex/
│   ├── capex_proposal_workflow.py      ← Main orchestration
│   └── capex_activities.py             ← Proposal activities
├── finance/
│   ├── cross_utilization_workflow.py   ← Budget reallocation
│   └── cross_util_activities.py        ← Cross-util activities
└── shared/
    └── approval_activities.py          ← Shared approval logic
```

---

## 🔧 **Workflow State Management**

### **Workflow State (In-Memory)**

```python
class CapExProposalWorkflow:
    def __init__(self):
        # Workflow state
        self.proposal_id: UUID = None
        self.current_step: str = "validating"

        # Cross-util state
        self.cross_util_needed: bool = False
        self.cross_util_completed: bool = False

        # Approval state
        self.approval_levels: List[dict] = []
        self.current_approval_level: int = 0
        self.approval_decisions: dict = {}

        # Result
        self.final_status: str = "pending"


class CrossUtilizationWorkflow:
    def __init__(self):
        # Request state
        self.request_id: UUID = None
        self.cross_util_request_created: bool = False

        # HOD state
        self.hod_decision_received: bool = False
        self.hod_approved: bool = False
        self.hod_edited_total: Decimal = 0

        # SPG state
        self.spg_allocated: bool = False
        self.source_hod_responses: dict = {}
        self.all_source_hods_responded: bool = False
        self.spg_final_decision: bool = False

        # Result
        self.final_status: str = "pending"
```

---

### **Database State (Persistent)**

**Tables:**
- `workflow_runs` - Overall workflow tracking
- `workflow_step_runs` - Individual step tracking
- `approval_requests` - Approval decisions
- `cross_utilization_requests` - Cross-util status
- `cross_utilization_allocations` - Budget allocations

**Status Tracking:**
```python
# Proposal
proposal.status = "draft" | "waiting_for_cross_util" | "pending_approval" | "approved" | "rejected"
proposal.workflow_run_id = workflow_run_id

# Cross-Util Request
request.status = "pending_hod" | "pending_spg" | "pending_source_hods" | "approved" | "rejected"
```

---

## 🎬 **Workflow Execution Examples**

### **Example 1: Start Proposal Workflow**

```python
# When user clicks "Submit for Approval"
workflow_id = await start_capex_proposal_workflow(
    proposal_id=proposal.id,
    task_queue="capex-approval"
)

# Update proposal
proposal.workflow_run_id = workflow_id
proposal.status = "pending_approval"
```

---

### **Example 2: User Creates Cross-Util Request**

```python
# When user completes cross-util request form
request = await create_cross_util_request({
    "proposal_id": proposal.id,
    "type": "internal",
    "allocations": [
        {"source_project_id": project1.id, "amount": 1500000},
        {"source_project_id": project2.id, "amount": 500000}
    ]
})

# Signal workflow
await signal_workflow(
    workflow_run_id=proposal.workflow_run_id,
    signal_name="cross_util_request_created",
    signal_args={"request_id": request.id}
)

# Workflow resumes from wait
```

---

### **Example 3: HOD Approves**

```python
# When HOD clicks "Approve" with edits
await hod_approve_cross_util(
    request_id=request.id,
    edited_allocations=[
        {"allocation_id": alloc1.id, "amount": 1200000},  # Edited from 1500000
        {"allocation_id": alloc2.id, "amount": 500000}    # Unchanged
    ],
    hod_user_id=current_user.id
)

# Signal workflow
await signal_workflow(
    workflow_run_id=request.workflow_run_id,
    signal_name="hod_decision_received",
    signal_args={
        "approved": True,
        "total": 1700000,  # < 2000000 requested
        "allocations": edited_allocations
    }
)

# Workflow checks: total < requested → Route to SPG
```

---

### **Example 4: Approver Approves Proposal**

```python
# When CEO clicks "Approve" on proposal
await approve_proposal_at_level(
    proposal_id=proposal.id,
    level=1,
    approver_user_id=current_user.id
)

# Signal workflow
await signal_workflow(
    workflow_run_id=proposal.workflow_run_id,
    signal_name="approval_received",
    signal_args={
        "level": 1,
        "approved": True,
        "approver_id": current_user.id
    }
)

# Workflow resumes → Final approval
```

---

## 🎯 **Workflow Queries**

### **Get Workflow Status**

```python
# For proposal detail page
workflow_status = await get_workflow_status(proposal.workflow_run_id)

# Returns:
{
    "workflow_id": "...",
    "status": "running" | "completed" | "failed",
    "current_step": "waiting_for_cross_util" | "waiting_for_approval_level_2",
    "progress": {
        "completed_steps": 5,
        "total_steps": 8,
        "percentage": 62
    },
    "timeline": [
        {"step": "validation", "status": "completed", "duration": "2s"},
        {"step": "budget_check", "status": "completed", "duration": "1s"},
        {"step": "cross_util", "status": "in_progress", "started_at": "..."},
        {"step": "approval_chain", "status": "pending"}
    ]
}
```

---

## 📋 **Implementation Checklist**

### **Workflows (Backend):**

- [ ] Create `CapExProposalWorkflow` class
  - [ ] Define workflow steps
  - [ ] Define signals (approval_received)
  - [ ] Handle child workflow (cross-util)
  - [ ] Error handling

- [ ] Create `CrossUtilizationWorkflow` class
  - [ ] Define workflow steps
  - [ ] Define signals (request_created, hod_decision, spg_allocated, etc.)
  - [ ] Handle internal vs external logic
  - [ ] Timeout handling

- [ ] Create Activities (capex_activities.py)
  - [ ] validate_proposal
  - [ ] check_budget_availability
  - [ ] match_approval_matrix
  - [ ] resolve_approver
  - [ ] send_approval_notification
  - [ ] approve_proposal
  - [ ] reject_proposal

- [ ] Create Activities (cross_util_activities.py)
  - [ ] validate_cross_util_request
  - [ ] notify_hod_for_cross_util
  - [ ] notify_spg_for_allocation
  - [ ] notify_source_hods
  - [ ] transfer_budgets
  - [ ] update_department_budget

- [ ] Register Workflows with Temporal
  - [ ] Worker configuration
  - [ ] Task queue setup

---

### **API Endpoints:**

- [ ] `POST /proposals/{id}/submit` - Start workflow
- [ ] `POST /proposals/{id}/approve` - Signal approval
- [ ] `POST /proposals/{id}/reject` - Signal rejection
- [ ] `POST /cross-utilization` - Create request + signal workflow
- [ ] `POST /cross-utilization/{id}/hod-approve` - Signal HOD decision
- [ ] `POST /cross-utilization/{id}/spg-allocate` - Signal SPG allocation
- [ ] `POST /cross-utilization/allocations/{id}/source-hod-approve` - Signal source HOD
- [ ] `POST /cross-utilization/{id}/spg-final-approve` - Signal SPG final
- [ ] `GET /workflows/{id}/status` - Get workflow status

---

### **Frontend:**

- [ ] Proposal Detail - Budget status display
- [ ] Proposal Detail - Workflow status timeline
- [ ] "Submit for Approval" button → Start workflow
- [ ] "Request Cross-Util" button → Pause workflow, open dialog
- [ ] Cross-util dialogs (all 5 types)
- [ ] Approval action buttons (Approve/Reject)
- [ ] Real-time status updates (polling or WebSocket)

---

## ❓ **Key Decisions Needed**

### **1. Workflow Timeout Handling**

**Question:** What happens if someone doesn't respond?

**Options:**
- Auto-reject after X days
- Escalate to next level
- Send reminders

**Example:**
```python
# In workflow
approval_result = await workflow.wait_condition(
    lambda: self.approval_received,
    timeout=timedelta(hours=48)  # 2 days
)

if approval_result is None:  # Timeout
    # Option A: Auto-reject
    return await activities.reject_proposal(proposal_id, "Timeout")

    # Option B: Escalate
    return await activities.escalate_approval(proposal_id, next_level)
```

**Your preference?**

---

### **2. Cross-Util Creation Timeout**

**Question:** What if user triggers cross-util but never creates the request?

**Scenario:**
```
1. Proposal shows "Budget shortfall - Request reallocation"
2. Workflow waits for cross_util_request_created signal
3. User closes dialog and never creates request
4. Workflow stuck forever?
```

**Options:**
- Timeout after 24h → Auto-reject proposal
- Allow user to cancel → Reject proposal
- Keep waiting indefinitely

**Your preference?**

---

### **3. Partial Source HOD Rejections**

**Question:** What if some source HODs reject their allocation?

**Scenario:**
```
SPG allocates:
  - ₹10L from Marketing (HOD approves ✅)
  - ₹7L from HR (HOD approves ✅)
  - ₹3L from Finance (HOD REJECTS ❌)

Total approved: ₹17L
Still short: ₹3L
```

**Options:**
- SPG must add more sources (loop back)
- SPG can reject entire request
- Auto-reject if any portion rejected

**Your preference?**

---

### **4. Concurrent Approvals (Parallel Levels)**

**Question:** Should we support multiple approvers at same level?

**Example:**
```
Level 1: GM role has 2 people mapped (John, Jane)

Options:
- Any-of: Either John OR Jane can approve
- All-of: Both John AND Jane must approve
```

**Current design supports this via `level.is_parallel` flag.**

**Your preference for GMR?**

---

## 🚀 **Recommended Next Steps**

**Phase 1: Core Workflows (Today - 6h)**
1. Create `CapExProposalWorkflow` skeleton
2. Create `CrossUtilizationWorkflow` skeleton
3. Define all signals
4. Test basic orchestration

**Phase 2: Activities (Tomorrow - 4h)**
1. Implement budget check activity
2. Implement matrix matching activity
3. Implement approver resolution activity
4. Test activities independently

**Phase 3: Integration (Day 3 - 6h)**
1. Wire up API endpoints
2. Connect UI to workflows
3. Test complete flows
4. Handle edge cases

---

## ❓ **Your Decision**

Before we start implementing, please clarify:

1. **Timeout handling** - Auto-reject, escalate, or wait?
2. **Partial rejections** - SPG loops back or auto-reject?
3. **Parallel approvals** - Any-of or all-of for GMR?
4. **Should we start building now?**

Let me know your preferences! 🎯

