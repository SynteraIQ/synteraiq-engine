# Cross-Utilization Actual Workflow Design

**Date**: 2025-11-07
**Source**: Direct requirements from user
**Purpose**: Simple, clear workflow design without complex role resolution

---

## Complete Workflow Flow

### Step 1: Initiator Selects Projects
**Actor**: Initiator (User creating proposal)

**Actions**:
1. System detects: `requested_amount > budget_available`
2. System shows: List of projects with `budget > INR 0`
3. Initiator selects projects + amounts
4. Initiator submits to HOD

**Output**: CrossUtilizationRequest created with allocations

---

### Step 2: Initiator HOD Reviews & Approves
**Actor**: Initiator's HOD

**Actions**:
1. HOD receives request
2. HOD can EDIT the amounts from selected projects
3. HOD approves
4. System validates: `total_allocated == requested_amount`?
   - If **EQUAL** → Go to Step 4 (donor HOD approvals)
   - If **LESS** → Go to Step 3 (SPG handles gap)

**Output**:
- Initiator HOD approval recorded
- Route to next step based on validation

---

### Step 3: SPG Handles Shortfall (Conditional)
**Actor**: SPG SPOC (Strategic Planning Group Single Point of Contact)

**Trigger**: Only if `total_allocated < requested_amount`

**Actions**:
1. Request routed to SPG with details of shortfall
2. SPG chooses:
   - Single/multiple departments
   - Projects from those departments
   - Amounts to grant
3. SPG submits allocations for approval

**Output**: Additional allocations created by SPG

**Then**: Go to Step 4 (all donor HODs approve)

---

### Step 4: Donor HODs Approve (Parallel)
**Actor**: Each Donor Project's HOD

**Actions**:
1. Each Donor HOD receives approval request for their project(s)
2. Donor HOD can APPROVE or REJECT
3. System waits for ALL Donor HODs to respond

**Parallel Execution**:
- If 3 different HODs → All 3 approve in parallel
- If same HOD for multiple projects → Single approval covers all

**Output**:
- If ALL approve → Go to Step 5
- If ANY reject → Entire request rejected, notify initiator & SPG

**Notifications**:
- On approval/rejection → Notify initiator AND SPG
- Budget available for granting departments updated

---

### Step 5: Remaining Approval Levels (Standard CapEx Flow)
**Actor**: As per Approval Matrix

**Actions**:
1. Continue with standard proposal approval levels
2. Follow approval matrix for the proposal amount
3. Standard approval chain (CFO, CEO, etc.)

**Output**: Final proposal approval/rejection

---

## Dynamic Workflow Generation Requirements

### What Makes It Dynamic?

**Variable Factors**:
1. **Number of donor projects** → Varies per request
2. **Number of unique donor HODs** → Depends on project ownership
3. **SPG step** → Conditional (only if shortfall exists)

### Workflow Step Structure

**Fixed Steps**:
1. Trigger (Initiator submits)
2. Initiator HOD approval
3. [CONDITIONAL] SPG allocation (only if shortfall)
4. [DYNAMIC] Donor HOD approvals (1 to N steps)
5. Standard approval levels (from matrix)

**Dynamic Steps Generated After Step 2**:

```python
# After Initiator HOD approves, system generates:

allocations = get_allocations_for_request(request_id)

# Group allocations by donor department/HOD
donor_groups = group_by_donor_hod(allocations)

# Generate one approval step per unique donor HOD
for donor_hod, hod_allocations in donor_groups.items():
    workflow_steps.append({
        "id": f"donor_hod_{donor_hod.id}",
        "name": f"Donor HOD Approval: {donor_hod.name}",
        "type": "approval",
        "approver_user_id": donor_hod.user_id,
        "allocations": hod_allocations,  # Which projects this HOD needs to approve
        "parallel_group": "donor_hods",  # All execute in parallel
    })
```

---

## Workflow Preview Requirements

### What User Sees After Step 1 (Initiator Submits)

```
Preview: Approval Workflow

Step 1: Your Submission ✅ Complete
Step 2: Initiator HOD Approval → Pending
        Approver: [HOD Name]

Step 3: Donor HOD Approvals (After Step 2) → Pending
        [Will be determined after HOD reviews]
        Estimated: 2-5 approval steps (parallel)

Step 4: Standard Approval Chain → Pending
        As per approval matrix for ₹[amount]
```

### What User Sees After Step 2 (HOD Approves)

**Scenario A: Total matches requested**
```
Preview: Approval Workflow

Step 1: Your Submission ✅ Complete
Step 2: Initiator HOD Approval ✅ Complete
        Approved: [HOD Name] on [Date]

Step 3: Donor HOD Approvals → In Progress
        ├─ HR HOD (Project A: ₹30L) → Pending
        ├─ Finance HOD (Project B: ₹20L) → Pending
        └─ IT HOD (Projects C,D: ₹50L) → Pending

        All 3 approvals can happen in parallel

Step 4: Standard Approval Chain → Pending
        CFO → CEO → Board (as per matrix)
```

**Scenario B: Total less than requested**
```
Preview: Approval Workflow

Step 1: Your Submission ✅ Complete
Step 2: Initiator HOD Approval ✅ Complete
        Approved: [HOD Name] on [Date]
        Total allocated: ₹80L (Shortfall: ₹20L)

Step 3: SPG Allocation → Pending
        SPG will allocate remaining ₹20L

Step 4: Donor HOD Approvals → Pending
        [Will be determined after SPG allocates]

Step 5: Standard Approval Chain → Pending
```

---

## Key Design Decisions

### 1. When to Generate Dynamic Steps?

**Option A: Generate at request creation** ❌
- Problem: Don't know final allocations until HOD reviews

**Option B: Generate after Initiator HOD approves** ✅
- At this point, allocations are finalized (or SPG triggered)
- Know exact list of donor HODs needed
- Can inject steps into running workflow

**Decision**: Generate after Step 2 completes

### 2. How to Handle SPG Conditional Step?

**Approach**: Placeholder step with condition

```python
{
    "id": "spg_allocation",
    "name": "SPG: Allocate Remaining Budget",
    "type": "approval",
    "conditional": True,
    "condition": "hod_allocated_partial",  # total < requested
    "skip_if": "hod_allocated_full"  # total == requested
}
```

**At runtime**:
- Workflow executor checks condition
- If `total == requested` → Skip SPG step
- If `total < requested` → Execute SPG step

### 3. How to Find Donor HODs?

**Simple approach** (no complex role resolution):

```python
def get_donor_hod_for_project(project_id: UUID) -> User:
    """Get HOD for a project's department"""

    # 1. Get project
    project = await project_repo.get(project_id)

    # 2. Get department
    department = await department_repo.get(project.department_id)

    # 3. Get HOD from RoleMap
    # This uses existing role resolution (already working for unbudgeted flow)
    hod = await role_resolver.resolve_role(
        account_id=project.account_id,
        role_code="HOD",
        department_id=department.id,
        playbook_id=playbook_id
    )

    return hod
```

**Key insight**: Reuse existing role resolution that's already working!

---

## Implementation Steps

### Phase 1: Fix Existing Bugs (Day 1 Morning)
1. Add missing fields to CrossUtilizationRequest:
   - `requesting_department_id`
   - `fiscal_year`
2. Fix field name: `source_project_id` → `donor_project_id`
3. Populate `donor_department_id` during allocation
4. Fix budget transfer method

### Phase 2: Add Preview (Day 1 Afternoon)
1. Create `WorkflowPreviewGenerator`
2. Generate preview after initiator submits
3. Return preview in API response
4. Show "Steps will be determined after HOD reviews"

### Phase 3: Dynamic Step Injection (Day 2 Morning)
1. After Initiator HOD approves:
   - Check: `total_allocated vs requested_amount`
   - If match → Generate donor HOD steps
   - If less → Activate SPG step
2. After SPG allocates:
   - Generate donor HOD steps with SPG's allocations
3. Inject steps into running Temporal workflow

### Phase 4: Donor HOD Approvals (Day 2 Afternoon)
1. Create approval tasks for each donor HOD
2. Wait for all approvals (parallel)
3. On all approved → Execute budget transfers
4. On any rejected → Cancel request, notify all

---

## Temporal Workflow Design

```python
@workflow.defn
class CrossUtilApprovalWorkflow:

    def __init__(self):
        self.initiator_hod_approved = False
        self.spg_allocated = False
        self.donor_approvals = {}  # {allocation_id: bool}
        self.dynamic_steps = []

    @workflow.run
    async def run(self, request_id: UUID):

        # Step 1: Wait for Initiator HOD approval
        await workflow.wait_condition(
            lambda: self.initiator_hod_approved,
            timeout=timedelta(days=7)
        )

        # Step 2: Check if SPG needed
        request = await workflow.execute_activity(
            get_request_activity,
            request_id,
            start_to_close_timeout=timedelta(seconds=30)
        )

        if request.total_allocated < request.requested_amount:
            # SPG step needed
            await workflow.wait_condition(
                lambda: self.spg_allocated,
                timeout=timedelta(days=14)
            )

        # Step 3: Generate dynamic donor HOD steps
        donor_steps = await workflow.execute_activity(
            generate_donor_approval_steps_activity,
            request_id,
            start_to_close_timeout=timedelta(seconds=60)
        )

        self.dynamic_steps = donor_steps

        # Step 4: Wait for all donor HOD approvals (parallel)
        await self._wait_for_all_donor_approvals()

        # Step 5: Execute budget transfers
        await workflow.execute_activity(
            execute_budget_transfers_activity,
            request_id,
            start_to_close_timeout=timedelta(minutes=5)
        )

        return {"success": True}

    async def _wait_for_all_donor_approvals(self):
        """Wait for all donor HODs to approve"""

        # Create wait conditions for each donor
        conditions = [
            workflow.wait_condition(
                lambda step=step: self.donor_approvals.get(step["allocation_id"]) == True,
                timeout=timedelta(days=7)
            )
            for step in self.dynamic_steps
        ]

        # Wait for ALL to complete
        await asyncio.gather(*conditions)

    @workflow.signal
    async def approve_initiator_hod(self):
        self.initiator_hod_approved = True

    @workflow.signal
    async def approve_spg_allocation(self):
        self.spg_allocated = True

    @workflow.signal
    async def approve_donor_hod(self, allocation_id: str):
        self.donor_approvals[allocation_id] = True

    @workflow.signal
    async def reject_donor_hod(self, allocation_id: str):
        # Any rejection cancels entire workflow
        raise ApplicationError(
            f"Donor HOD rejected allocation {allocation_id}",
            non_retryable=True
        )
```

---

## API Changes Required

### 1. Allocate Endpoint Returns Preview

**Before**:
```python
POST /{request_id}/allocate-from-projects
Response: {
    "request_id": "...",
    "allocations": [...]
}
```

**After**:
```python
POST /{request_id}/allocate-from-projects
Response: {
    "request_id": "...",
    "allocations": [...],
    "workflow_preview": {
        "total_steps": 5,
        "steps": [
            {
                "step_number": 1,
                "step_name": "Your Submission",
                "status": "completed"
            },
            {
                "step_number": 2,
                "step_name": "Initiator HOD Approval",
                "status": "pending",
                "approver_name": "...",
                "approver_email": "..."
            },
            {
                "step_number": 3,
                "step_name": "Donor HOD Approvals",
                "status": "pending",
                "note": "Will be determined after HOD reviews"
            },
            {
                "step_number": 4,
                "step_name": "Standard Approval Chain",
                "status": "pending"
            }
        ]
    }
}
```

### 2. New Endpoint: Get Updated Preview

```python
GET /{request_id}/workflow-preview

Response: {
    "request_id": "...",
    "current_step": 3,
    "steps": [
        {
            "step_number": 1,
            "status": "completed",
            "completed_at": "2025-11-07T10:00:00Z"
        },
        {
            "step_number": 2,
            "status": "completed",
            "approver_name": "John Doe",
            "completed_at": "2025-11-07T11:00:00Z"
        },
        {
            "step_number": 3,
            "status": "in_progress",
            "substeps": [
                {
                    "approver_name": "HR HOD",
                    "allocation_amount": "30L",
                    "status": "pending"
                },
                {
                    "approver_name": "Finance HOD",
                    "allocation_amount": "20L",
                    "status": "approved"
                }
            ]
        }
    ]
}
```

---

## Summary

**Simple Design Principles**:
1. ✅ Reuse existing role resolution (already works for unbudgeted)
2. ✅ Generate dynamic steps AFTER data is known (not before)
3. ✅ Use Temporal workflow for orchestration
4. ✅ Conditional SPG step based on validation
5. ✅ Parallel donor HOD approvals

**No Complex Patterns Needed**:
- ❌ No event sourcing
- ❌ No complex mixins
- ❌ No ports/adapters for this feature
- ✅ Just fix bugs + add dynamic step generation + preview

**Implementation Time**: 2 days as planned
