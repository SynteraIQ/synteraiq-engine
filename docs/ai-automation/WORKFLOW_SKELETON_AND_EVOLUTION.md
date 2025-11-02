# Workflow Skeleton and Dynamic Evolution

**Question:** What workflow do users see initially vs. after dynamic injection?

---

## 🎯 Three Stages of Workflow Visibility

### Stage 1: At Proposal Submission (Initial Skeleton)
### Stage 2: After SPG Allocation (Dynamic Injection)
### Stage 3: After All Approvals (Complete)

---

## 📊 Stage 1: Initial Workflow Skeleton

**When:** Initiator submits proposal with external cross-util

**What They See:**

```
Proposal: "New Data Center Equipment" - 200L
Status: Pending Cross-Utilization

┌─────────────────────────────────────────────────────────┐
│ WORKFLOW STEPS                                          │
├─────────────────────────────────────────────────────────┤
│                                                          │
│ ✓ Proposal Submitted                                    │
│   By: John Doe (Initiator)                              │
│   At: Oct 29, 2024 10:00 AM                             │
│                                                          │
│ ⏳ Step 1: SPG - Allocate Budget Sources                │
│    Status: In Progress                                   │
│    Amount: 50L (shortfall)                              │
│    Assigned to: SPG SPOC                                │
│    Description: SPG to select projects from other       │
│                 departments to cover 50L shortfall      │
│                                                          │
│ ⏸️  Step 2: [Pending Dynamic Steps]                     │
│    Status: Not Started                                   │
│    Note: Additional approval steps will be added        │
│          after SPG completes allocation                 │
│                                                          │
│ ⏸️  Step 3: Department A HOD - Approve Proposal         │
│    Status: Not Started                                   │
│    Amount: 200L (full proposal)                         │
│    Assigned to: [HOD Name]                              │
│                                                          │
│ ⏸️  Step 4: VP - Approve Proposal                       │
│    Status: Not Started                                   │
│    Amount: 200L                                         │
│                                                          │
│ ⏸️  Step 5: EVP - Approve Proposal                      │
│    Status: Not Started                                   │
│    Amount: 200L                                         │
│                                                          │
│ ⏸️  Step 6: Deputy CEO - Approve Proposal               │
│    Status: Not Started                                   │
│    Amount: 200L                                         │
│                                                          │
│ ⏸️  Step 7: CEO - Final Approval                        │
│    Status: Not Started                                   │
│    Amount: 200L                                         │
│                                                          │
└─────────────────────────────────────────────────────────┘

ℹ️  Note: After SPG selects budget sources, donor department
    HODs will need to approve the budget transfer. Those steps
    will be added automatically.
```

---

## 📊 Stage 2: After SPG Allocation (Dynamic Injection)

**When:** SPG completes allocation (selects Engineering 20L, IT 30L)

**What They See NOW:**

```
Proposal: "New Data Center Equipment" - 200L
Status: Pending Donor Approval

┌─────────────────────────────────────────────────────────┐
│ WORKFLOW STEPS                                          │
├─────────────────────────────────────────────────────────┤
│                                                          │
│ ✅ Step 1: SPG - Allocate Budget Sources                │
│    Status: Completed                                     │
│    Amount: 50L allocated                                │
│    By: SPG SPOC                                          │
│    At: Oct 29, 2024 11:30 AM                            │
│    ┌─────────────────────────────────────────────┐     │
│    │ Allocation Details:                          │     │
│    │ • Engineering Dept - Project X: 20L          │     │
│    │ • IT Dept - Project Y: 30L                   │     │
│    │ Total: 50L ✓                                 │     │
│    └─────────────────────────────────────────────┘     │
│                                                          │
│ ⏳ Step 2: Engineering HOD - Approve Budget Transfer    │
│    Status: In Progress                                   │
│    Amount: 20L                                          │
│    Assigned to: Engineering HOD                         │
│    Description: Approve transferring 20L from           │
│                 Engineering Project X to Sales Dept     │
│    🆕 DYNAMICALLY ADDED                                 │
│                                                          │
│ ⏸️  Step 3: IT HOD - Approve Budget Transfer            │
│    Status: Pending                                       │
│    Amount: 30L                                          │
│    Assigned to: IT HOD                                  │
│    Description: Approve transferring 30L from           │
│                 IT Project Y to Sales Dept              │
│    🆕 DYNAMICALLY ADDED                                 │
│                                                          │
│ ⏸️  Step 4: VP - Approve Cross-Utilization              │
│    Status: Pending                                       │
│    Amount: 50L (cross-util)                             │
│    Description: Approve budget reallocation             │
│                                                          │
│ ⏸️  Step 5: EVP - Approve Cross-Utilization             │
│    Status: Pending                                       │
│    Amount: 50L (cross-util)                             │
│                                                          │
│ ⏸️  Step 6: Deputy CEO - Approve Cross-Utilization      │
│    Status: Pending                                       │
│    Amount: 50L (cross-util)                             │
│                                                          │
│ ⏸️  Step 7: CEO - Approve Cross-Utilization             │
│    Status: Pending                                       │
│    Amount: 50L (cross-util)                             │
│                                                          │
│ ⏸️  Step 8: Department A HOD - Approve Proposal         │
│    Status: Pending                                       │
│    Amount: 200L (full proposal)                         │
│    [Renumbered from Step 3]                             │
│                                                          │
│ ⏸️  Step 9: VP - Approve Proposal                       │
│    Status: Pending                                       │
│    Amount: 200L                                         │
│    [Renumbered from Step 4]                             │
│                                                          │
│ ⏸️  Step 10: EVP - Approve Proposal                     │
│    Status: Pending                                       │
│    Amount: 200L                                         │
│    [Renumbered from Step 5]                             │
│                                                          │
│ ⏸️  Step 11: Deputy CEO - Approve Proposal              │
│    Status: Pending                                       │
│    Amount: 200L                                         │
│    [Renumbered from Step 6]                             │
│                                                          │
│ ⏸️  Step 12: CEO - Final Approval                       │
│    Status: Pending                                       │
│    Amount: 200L                                         │
│    [Renumbered from Step 7]                             │
│                                                          │
└─────────────────────────────────────────────────────────┘

ℹ️  Workflow expanded: 6 new steps added after SPG allocation
    (2 donor HODs + 4 cross-util senior approvers)
```

---

## 🤔 Design Decision: Skeleton Approach

### Option A: Placeholder Step (Recommended) ✅

**Initial Workflow:**
```python
steps = [
    {"id": "cross_util_spg", "name": "SPG: Allocate", ...},
    {
        "id": "cross_util_placeholder",
        "name": "Pending: Donor Approvals",
        "type": "placeholder",
        "status": "not_started",
        "description": "Steps will be added after SPG allocation"
    },
    {"id": "hod_approval", "name": "HOD: Approve Proposal", ...},
    # ... rest of main approval chain
]
```

**After SPG Allocation:**
```python
# Remove placeholder
remove_step("cross_util_placeholder")

# Inject real steps
inject_steps_after("cross_util_spg", [
    donor_hod_engineering,
    donor_hod_it,
    vp_cross_util,
    evp_cross_util,
    # ...
])

# Renumber subsequent steps
renumber_steps_after(last_injected_step)
```

**Benefits:**
- ✅ User sees "something is coming"
- ✅ Clear expectation setting
- ✅ Clean transition

---

### Option B: No Placeholder (Simpler) ⚠️

**Initial Workflow:**
```python
steps = [
    {"id": "cross_util_spg", "name": "SPG: Allocate", ...},
    # Nothing here - jump directly to main approval
    {"id": "hod_approval", "name": "HOD: Approve Proposal", ...},
    # ... rest
]
```

**After SPG Allocation:**
```python
# Just inject steps
inject_steps_after("cross_util_spg", [donor_hods, seniors])
renumber_subsequent_steps()
```

**Benefits:**
- ✅ Simpler code
- ⚠️  User might be confused when steps suddenly appear
- ⚠️  Looks like 3 steps initially, then becomes 12 steps

---

### Option C: Pre-Generate Generic Steps (Not Recommended) ❌

**Initial Workflow:**
```python
steps = [
    {"id": "cross_util_spg", ...},
    {"id": "donor_hod_1", "name": "Donor HOD #1", "assigned_to": None},
    {"id": "donor_hod_2", "name": "Donor HOD #2", "assigned_to": None},
    # ... generic steps
]
```

**Problems:**
- ❌ Don't know how many donor HODs
- ❌ Can't show meaningful names
- ❌ Confusing for users

---

## ✅ Recommended Approach: Option A (Placeholder)

### Implementation:

```python
def _generate_workflow_definition(self, proposal, needs_cross_util, ...):
    """Generate initial workflow skeleton"""

    steps = []

    if needs_cross_util and proposal.cross_util_type == 'external':
        # Step 1: SPG allocates
        steps.append({
            "id": "cross_util_spg",
            "name": "SPG: Allocate Budget Sources",
            "sequence": 1,
            "status": "in_progress",
            # ...
        })

        # Step 2: Placeholder for dynamic steps
        steps.append({
            "id": "cross_util_dynamic_placeholder",
            "name": "Pending: Donor Department Approvals",
            "type": "placeholder",
            "sequence": 2,
            "status": "not_started",
            "description": (
                "After SPG allocates budget, donor department HODs "
                "and senior approvers will need to approve. "
                "These steps will be added automatically."
            ),
            "is_placeholder": True,
            "metadata": {
                "will_be_replaced": True,
                "reason": "Donor departments not known until SPG allocation"
            }
        })

        # Step 3+: Main approval chain (with higher sequence numbers)
        base_sequence = 3

        # Get main approval chain
        main_chain = self._get_approval_chain(
            amount=proposal.amount,
            department_id=proposal.department_id
        )

        for idx, level in enumerate(main_chain):
            steps.append({
                "id": f"approval_{level.level}",
                "name": f"{level.role}: Approve Proposal",
                "sequence": base_sequence + idx,
                "status": "not_started",
                "amount": float(proposal.amount),
                # ...
            })

    return {"steps": steps}
```

### When SPG Completes:

```python
async def handle_spg_allocation_complete(workflow_id, allocations):
    """Replace placeholder with real steps"""

    workflow = await get_workflow(workflow_id)

    # 1. Find and remove placeholder
    placeholder = workflow.get_step_by_id("cross_util_dynamic_placeholder")
    placeholder_sequence = placeholder.sequence
    await session.delete(placeholder)

    # 2. Generate dynamic steps
    donor_depts = get_unique_departments(allocations)

    dynamic_steps = []
    sequence = placeholder_sequence

    # 2a. Donor HOD steps
    for dept in donor_depts:
        step = create_donor_hod_step(dept, sequence)
        dynamic_steps.append(step)
        sequence += 1

    # 2b. Cross-util senior approval steps
    cross_util_chain = get_approval_chain(shortfall_amount)
    for level in cross_util_chain:
        step = create_cross_util_senior_step(level, sequence)
        dynamic_steps.append(step)
        sequence += 1

    # 3. Insert dynamic steps
    for step in dynamic_steps:
        session.add(step)

    # 4. Renumber subsequent steps
    subsequent_steps = workflow.get_steps_after_sequence(placeholder_sequence)
    offset = len(dynamic_steps)
    for step in subsequent_steps:
        step.sequence += offset

    await session.flush()

    # 5. Notify users
    notify_workflow_updated(workflow_id, "Dynamic approval steps added")
```

---

## 🎨 UI Components

### Placeholder Step Rendering:

```typescript
// WorkflowStepCard.tsx

if (step.is_placeholder) {
  return (
    <div className="border-2 border-dashed border-gray-300 rounded-lg p-4 bg-gray-50">
      <div className="flex items-center gap-2 text-gray-600">
        <ClockIcon className="h-5 w-5" />
        <h3 className="font-semibold">{step.name}</h3>
      </div>

      <p className="text-sm text-gray-500 mt-2">
        {step.description}
      </p>

      <Alert className="mt-3" variant="info">
        <InfoIcon className="h-4 w-4" />
        <AlertDescription>
          Additional approval steps will appear here after
          SPG completes budget allocation.
        </AlertDescription>
      </Alert>

      <div className="mt-3 text-xs text-gray-400">
        <span className="font-mono">
          Expected: 2-5 approval steps
        </span>
      </div>
    </div>
  );
}
```

### Dynamic Steps Notification:

```typescript
// When workflow updates, show notification

useEffect(() => {
  const subscription = workflowSubscription(proposalId);

  subscription.on('steps_updated', (event) => {
    if (event.type === 'dynamic_injection') {
      toast.info('Workflow Updated', {
        description: `${event.steps_added} approval steps have been added to the workflow.`,
        action: {
          label: 'View',
          onClick: () => scrollToWorkflowPanel()
        }
      });

      // Refresh workflow data
      refetchWorkflow();
    }
  });

  return () => subscription.unsubscribe();
}, [proposalId]);
```

---

## 📊 Database: Step Type

### Add Step Type Field:

```python
class WorkflowStep(BaseEntity):
    # ... existing fields ...

    step_type: Mapped[str] = mapped_column(default="approval")
    # Values: "approval", "placeholder", "notification", "automated"

    is_placeholder: Mapped[bool] = mapped_column(default=False)
```

### Query Active Steps Only:

```sql
-- Get non-placeholder steps for progress calculation
SELECT COUNT(*)
FROM workflow_steps
WHERE workflow_id = ?
  AND is_placeholder = FALSE
  AND status IN ('completed', 'in_progress');
```

---

## 🔄 Workflow Progression Logic

### Progress Calculation:

```python
def calculate_workflow_progress(workflow: Workflow) -> dict:
    """Calculate progress excluding placeholders"""

    # Get real steps only
    real_steps = [s for s in workflow.steps if not s.is_placeholder]

    total_steps = len(real_steps)
    completed_steps = len([s for s in real_steps if s.status == 'completed'])

    progress_percent = (completed_steps / total_steps * 100) if total_steps > 0 else 0

    return {
        "total_steps": total_steps,
        "completed_steps": completed_steps,
        "progress_percent": progress_percent,
        "current_step": next((s for s in real_steps if s.status == 'in_progress'), None)
    }
```

---

## ✅ Summary: What Users See

### Timeline:

```
T0 (Submission):
"Your proposal has 7 steps. Currently at Step 1: SPG Allocation"

Steps visible:
1. SPG ⏳
2. [Pending donor approvals...]
3. HOD
4. VP
5. EVP
6. Deputy CEO
7. CEO

───────────────────────────────────────────

T1 (After SPG allocates):
"Workflow updated! 6 steps added. Now 12 steps total. Currently at Step 2."

Notification: "Workflow expanded: Donor HODs and senior approvers added"

Steps visible:
1. SPG ✅
2. Engineering HOD ⏳
3. IT HOD
4. VP (Cross-Util)
5. EVP (Cross-Util)
6. Deputy CEO (Cross-Util)
7. CEO (Cross-Util)
8. HOD (Proposal)
9. VP (Proposal)
10. EVP (Proposal)
11. Deputy CEO (Proposal)
12. CEO (Proposal)
```

---

## 🎯 Implementation Decision

### For Monday Demo:

**Use Option A (Placeholder):**

✅ **Pros:**
- Clear user expectation
- Professional UX
- Easy to explain to customer

⚠️ **Extra work:**
- ~1 hour additional implementation
- Need placeholder rendering
- Need notification system

**Total time:** 5 hours instead of 4 hours

---

## 💡 Alternative for Speed

### Quick Version (Option B - No Placeholder):

Just inject steps when SPG completes. Simpler but less polished.

**Implementation:**
```python
# Skip placeholder entirely
# Just inject steps after SPG completes
# Update frontend to show "Workflow updated" notification
```

**Time saved:** 1 hour → 4 hours total

---

**Which approach do you prefer?**

1. **Option A (Placeholder)** - 5 hours, better UX
2. **Option B (No Placeholder)** - 4 hours, simpler

Your call! ⏰
