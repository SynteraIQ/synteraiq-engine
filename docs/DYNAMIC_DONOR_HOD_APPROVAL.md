# Dynamic Donor HOD Approval Implementation

**Challenge:** We don't know which HODs need to approve until SPG selects the projects at runtime.

**Solution:** Dynamically inject workflow steps AFTER SPG allocation.

---

## 🎯 The Problem

```
At proposal creation time:
- We don't know which departments SPG will choose
- We don't know how many donor HODs need to approve
- We can't create static workflow steps

Example:
- SPG might choose 2 departments → 2 HOD approvals needed
- SPG might choose 5 departments → 5 HOD approvals needed
- This is determined at RUNTIME, not design time
```

---

## ✅ The Solution: Dynamic Step Injection

### Concept:
When SPG completes allocation, we **dynamically insert** donor HOD approval steps into the workflow.

```
Initial Workflow:
1. SPG: Allocate Budget Sources [ACTIVE]
2. Department A HOD: Approve Proposal [PENDING]
3. Finance: Review [PENDING]

After SPG Allocates (selects Dept B, C, D):
1. SPG: Allocate Budget Sources [COMPLETED] ✓
2. [INJECTED] Dept B HOD: Approve Budget Transfer [ACTIVE] ← NEW
3. [INJECTED] Dept C HOD: Approve Budget Transfer [PENDING] ← NEW
4. [INJECTED] Dept D HOD: Approve Budget Transfer [PENDING] ← NEW
5. Department A HOD: Approve Proposal [PENDING]
6. Finance: Review [PENDING]
```

---

## 🛠️ Implementation Approach

### Step 1: When SPG Submits Allocation

```python
# In CrossUtilizationService.allocate_from_projects()

async def allocate_from_projects(self, request_id, allocations, allocated_by):
    """After SPG selects projects"""

    # 1. Save allocations (already doing this)
    for alloc in allocations:
        create_allocation(alloc)

    # 2. Identify unique donor departments
    donor_departments = get_unique_departments(allocations)
    # Example: [Dept B, Dept C, Dept D]

    # 3. Get the proposal's workflow
    workflow = get_workflow_for_proposal(request.triggering_entity_id)

    # 4. Find current SPG step
    spg_step = find_step(workflow, step_id="cross_util_spg")
    spg_sequence = spg_step.sequence  # e.g., 2

    # 5. Dynamically create donor HOD approval steps
    injected_steps = []
    for idx, dept in enumerate(donor_departments):
        # Get HOD for this department
        hod = get_department_hod(dept.id)

        # Get allocations for this department
        dept_allocations = [a for a in allocations if a.department_id == dept.id]
        total_amount = sum(a.allocated_amount for a in dept_allocations)

        # Create workflow step
        new_step = WorkflowStep(
            id=uuid4(),
            workflow_id=workflow.id,
            step_id=f"donor_hod_{dept.id}",
            step_name=f"{dept.name} HOD: Approve Budget Transfer",
            step_type="approval",
            sequence=spg_sequence + idx + 1,  # Insert after SPG step
            status="pending",
            assigned_to_id=hod.id,
            context={
                "metadata": {
                    "is_cross_util_donor_approval": True,
                    "donor_department_id": str(dept.id),
                    "donor_department_name": dept.name,
                    "allocations": [
                        {
                            "project_id": a.aop_project_id,
                            "project_name": a.donor_name,
                            "amount": float(a.allocated_amount)
                        }
                        for a in dept_allocations
                    ],
                    "total_amount": float(total_amount),
                    "cross_util_request_id": str(request_id)
                }
            }
        )

        session.add(new_step)
        injected_steps.append(new_step)

    # 6. Increment sequence numbers of all subsequent steps
    subsequent_steps = get_steps_after_sequence(workflow, spg_sequence)
    for step in subsequent_steps:
        step.sequence += len(injected_steps)

    # 7. Mark SPG step as completed
    spg_step.status = "completed"
    spg_step.completed_at = datetime.now()
    spg_step.completed_by_id = allocated_by

    # 8. Activate first donor HOD step
    if injected_steps:
        injected_steps[0].status = "in_progress"
        injected_steps[0].started_at = datetime.now()

        # Send notification
        notify_donor_hod(injected_steps[0])

    await session.flush()

    return {
        "donor_approvals_created": len(injected_steps),
        "first_donor_hod_id": injected_steps[0].assigned_to_id if injected_steps else None
    }
```

---

## 📊 Database Changes

### No new tables needed! Use existing `workflow_steps`:

```python
# WorkflowStep already has all we need:
class WorkflowStep:
    id: UUID
    workflow_id: UUID
    step_id: str  # "donor_hod_{dept_id}"
    step_name: str  # "Engineering HOD: Approve Budget Transfer"
    step_type: str  # "approval"
    sequence: int  # Dynamically assigned
    status: str  # "pending", "in_progress", "completed"
    assigned_to_id: UUID  # The donor HOD's user ID
    context: dict  # Contains all allocation details

    # This context structure:
    {
        "metadata": {
            "is_cross_util_donor_approval": True,
            "donor_department_id": "uuid",
            "donor_department_name": "Engineering",
            "allocations": [
                {
                    "project_id": "uuid",
                    "project_name": "Data Center Upgrade",
                    "amount": 20.0
                }
            ],
            "total_amount": 20.0,
            "cross_util_request_id": "uuid"
        }
    }
```

---

## 🎨 UI Implementation

### 1. Donor HOD Approval Card

When HOD logs in and sees their pending approval:

```typescript
// WorkflowStepCard.tsx - Add new case for donor approval

if (step.context?.metadata?.is_cross_util_donor_approval) {
    return (
        <DonorHODApprovalCard
            step={step}
            allocations={step.context.metadata.allocations}
            totalAmount={step.context.metadata.total_amount}
            requestId={step.context.metadata.cross_util_request_id}
            onApprove={handleDonorApprove}
            onReject={handleDonorReject}
        />
    );
}
```

### 2. DonorHODApprovalCard Component

```typescript
// DonorHODApprovalCard.tsx

interface DonorHODApprovalCardProps {
    step: WorkflowStep;
    allocations: Array<{
        project_id: string;
        project_name: string;
        amount: number;
    }>;
    totalAmount: number;
    requestId: string;
    onApprove: () => void;
    onReject: () => void;
}

export const DonorHODApprovalCard: React.FC<DonorHODApprovalCardProps> = ({
    step,
    allocations,
    totalAmount,
    requestId,
    onApprove,
    onReject
}) => {
    return (
        <Card className="border-orange-200 bg-orange-50">
            <CardHeader>
                <CardTitle className="flex items-center gap-2">
                    <AlertCircle className="h-5 w-5 text-orange-600" />
                    Cross-Utilization Budget Transfer Approval
                </CardTitle>
            </CardHeader>

            <CardContent className="space-y-4">
                <Alert>
                    <InfoIcon className="h-4 w-4" />
                    <AlertDescription>
                        Another department is requesting to use budget from your AOP projects
                        for cross-utilization. Please review and approve/reject.
                    </AlertDescription>
                </Alert>

                <div>
                    <h4 className="font-semibold mb-2">Projects to Transfer Budget From:</h4>
                    {allocations.map((alloc) => (
                        <div key={alloc.project_id} className="flex justify-between p-2 bg-white rounded">
                            <span>{alloc.project_name}</span>
                            <span className="font-semibold text-orange-600">
                                ₹{alloc.amount.toFixed(1)}L
                            </span>
                        </div>
                    ))}
                </div>

                <div className="p-3 bg-orange-100 rounded">
                    <div className="flex justify-between items-center">
                        <span className="font-semibold">Total Budget to Transfer:</span>
                        <span className="text-xl font-bold text-orange-700">
                            ₹{totalAmount.toFixed(1)}L
                        </span>
                    </div>
                </div>

                <div className="flex gap-2">
                    <Button
                        onClick={onApprove}
                        className="flex-1 bg-green-600 hover:bg-green-700"
                    >
                        <CheckCircle className="mr-2 h-4 w-4" />
                        Approve Transfer
                    </Button>

                    <Button
                        onClick={onReject}
                        variant="destructive"
                        className="flex-1"
                    >
                        <XCircle className="mr-2 h-4 w-4" />
                        Reject
                    </Button>
                </div>

                <div className="text-xs text-muted-foreground">
                    <Link href={`/finance/capex/cross-utilization/${requestId}`}>
                        View full cross-utilization request details →
                    </Link>
                </div>
            </CardContent>
        </Card>
    );
};
```

---

## 🔄 Workflow Progression Logic

### When Donor HOD Approves:

```python
async def approve_donor_hod_step(step_id: UUID, user_id: UUID):
    """Donor HOD approves their allocation"""

    step = await get_workflow_step(step_id)

    # 1. Mark this step as completed
    step.status = "completed"
    step.completed_by_id = user_id
    step.completed_at = datetime.now()

    # 2. Mark allocation as approved
    request_id = step.context["metadata"]["cross_util_request_id"]
    dept_id = step.context["metadata"]["donor_department_id"]

    await mark_allocations_approved(request_id, dept_id)

    # 3. Check if there are more donor HOD steps pending
    workflow = step.workflow
    next_donor_steps = get_pending_donor_hod_steps(workflow)

    if next_donor_steps:
        # 3a. Activate next donor HOD step
        next_step = next_donor_steps[0]
        next_step.status = "in_progress"
        next_step.started_at = datetime.now()

        notify_donor_hod(next_step)

    else:
        # 3b. All donor HODs have approved!
        # Transfer budgets and continue workflow
        await transfer_budgets(request_id)

        # Update cross-util request status
        request = await get_cross_util_request(request_id)
        request.status = "allocated"

        # Activate next step in main workflow (e.g., Dept A HOD approval)
        next_main_step = get_next_main_workflow_step(workflow)
        if next_main_step:
            next_main_step.status = "in_progress"
            next_main_step.started_at = datetime.now()
            notify_user(next_main_step.assigned_to_id)

    await session.commit()
```

### When Donor HOD Rejects:

```python
async def reject_donor_hod_step(step_id: UUID, user_id: UUID, reason: str):
    """Donor HOD rejects their allocation"""

    step = await get_workflow_step(step_id)

    # 1. Mark step as rejected
    step.status = "rejected"
    step.completed_by_id = user_id
    step.completed_at = datetime.now()
    step.context["rejection_reason"] = reason

    # 2. Mark allocations as rejected
    request_id = step.context["metadata"]["cross_util_request_id"]
    dept_id = step.context["metadata"]["donor_department_id"]

    await mark_allocations_rejected(request_id, dept_id)

    # 3. Update cross-util request status
    request = await get_cross_util_request(request_id)
    request.status = "partially_rejected"

    # 4. Calculate remaining shortfall
    approved_total = await get_approved_allocations_total(request_id)
    remaining_shortfall = request.requested_amount - approved_total

    # 5. Notify SPG to reallocate
    notify_spg_reallocation_needed(
        request_id=request_id,
        rejected_dept=dept_id,
        remaining_shortfall=remaining_shortfall
    )

    # 6. Loop back to SPG step
    spg_step = find_step(workflow, step_id="cross_util_spg")
    spg_step.status = "pending"  # Reopen for SPG
    spg_step.context["reallocation_needed"] = True
    spg_step.context["remaining_shortfall"] = float(remaining_shortfall)

    await session.commit()
```

---

## 📋 Step-by-Step Implementation (4-6 hours)

### Hour 1-2: Backend Core Logic

```bash
# File: core_platform/services/finance/cross_utilization_service.py

✅ 1. Modify allocate_from_projects()
   - Add donor department identification
   - Add dynamic step creation logic
   - Add sequence renumbering

✅ 2. Add helper methods:
   - get_unique_departments()
   - get_department_hod()
   - create_donor_approval_step()
   - renumber_subsequent_steps()
```

### Hour 3: API Endpoints

```bash
# File: api_gateway/routers/finance/capex/workflow.py

✅ 1. POST /workflow/steps/{step_id}/approve-donor-allocation
   - Approve donor HOD step
   - Progress to next or complete

✅ 2. POST /workflow/steps/{step_id}/reject-donor-allocation
   - Reject donor HOD step
   - Notify SPG for reallocation
```

### Hour 4-5: Frontend UI

```bash
# File: apps/admin/src/features/workflow/ui/DonorHODApprovalCard.tsx

✅ 1. Create DonorHODApprovalCard component
✅ 2. Integrate in WorkflowStepCard
✅ 3. Add approve/reject handlers
✅ 4. Add status indicators
```

### Hour 6: Testing

```bash
✅ 1. Test SPG allocation creates donor steps
✅ 2. Test donor HOD can see and approve
✅ 3. Test multi-department scenario (3+ donors)
✅ 4. Test rejection and reallocation flow
✅ 5. Test final budget transfer
```

---

## 🎯 Simplified First Version

For Monday demo, we can do even simpler:

### Sequential Approval (Easier):

```python
# Create donor HOD steps sequentially
# Each step must complete before next activates

Step 1: SPG allocates [DONE]
Step 2: Donor HOD #1 approves [ACTIVE] ← Only this one active
Step 3: Donor HOD #2 approves [PENDING] ← Waits for #1
Step 4: Donor HOD #3 approves [PENDING] ← Waits for #2
Step 5: Continue main workflow [PENDING]
```

**Benefit:**
- No parallel logic needed
- Standard workflow progression
- Simpler to implement (3-4 hours instead of 6)

**Drawback:**
- Slower (sequential not parallel)
- BUT: For demo with 2-3 donors, this is FINE

---

## 💡 Key Insights

### Why This Works:

1. **No schema changes needed** ✅
   - Uses existing WorkflowStep table
   - Uses existing sequence/status fields

2. **Dynamic at runtime** ✅
   - Don't need to know HODs beforehand
   - Adapts to SPG's selection

3. **Reuses existing patterns** ✅
   - Same approval UI components
   - Same workflow progression engine
   - Same notification system

4. **Testable** ✅
   - Can test with 1, 2, or 10 donor departments
   - No hardcoded logic

---

## 🚀 Implementation Decision

### Option 1A: Sequential (Simpler - 3-4 hours)
```
✅ Meets requirement
✅ Lower risk
✅ Can do today
⚠️  Slightly slower
```

### Option 1B: Parallel (Complete - 6-8 hours)
```
✅ Meets requirement
✅ Faster for users
⚠️  More complex
⚠️  Higher risk
⚠️  Might need tomorrow
```

### Recommendation for Today:
**Go with Option 1A (Sequential)**
- Implement in 3-4 hours
- Test thoroughly (1-2 hours)
- Ready for Monday demo
- Can enhance to parallel in Phase 1.1

---

## 📝 Pseudocode Summary

```python
# When SPG completes allocation:

def on_spg_allocation_complete(request_id, allocations):
    # 1. Group allocations by department
    dept_groups = group_by_department(allocations)

    # 2. For each unique department:
    for dept_id in dept_groups:
        # Get HOD
        hod = get_hod_for_department(dept_id)

        # Create approval step
        step = create_workflow_step(
            step_id=f"donor_hod_{dept_id}",
            name=f"{dept.name} HOD: Approve Budget Transfer",
            assigned_to=hod,
            status="pending",  # First one will be "in_progress"
            metadata={
                "donor_department": dept_id,
                "allocations": dept_groups[dept_id],
                "total": sum(amounts)
            }
        )

        # Insert after SPG step
        insert_step_in_workflow(step, after="cross_util_spg")

    # 3. Activate first donor HOD step
    activate_first_donor_step()

    # 4. Mark SPG step complete
    mark_complete("cross_util_spg")
```

---

**Ready to implement?** This is doable today! 💪

Let me know and I'll start implementing the sequential version (3-4 hours).

