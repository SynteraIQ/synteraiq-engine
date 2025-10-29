# PR #6: Dynamic Injection Implementation Plan

**Purpose:** Add dynamic donor HOD step injection to CrossUtilizationService
**Complexity:** High - Modifies workflow at runtime

---

## 🎯 What Needs to Happen

When SPG completes allocation in `allocate_from_projects()`:

### Current Flow (What We Have):
```python
1. Save allocations from SPG's selections ✅
2. Update request.total_allocated ✅
3. Return success ✅
```

### New Flow (What We Need):
```python
1. Save allocations from SPG's selections ✅
2. Update request.total_allocated ✅
3. ⭐ Identify unique donor departments (NEW)
4. ⭐ Get the workflow for this proposal (NEW)
5. ⭐ Find and remove placeholder step (NEW)
6. ⭐ Create donor HOD approval steps (NEW)
7. ⭐ Get cross-util senior approval levels (NEW)
8. ⭐ Create senior approval steps (NEW)
9. ⭐ Renumber subsequent main approval steps (NEW)
10. ⭐ Activate first donor HOD step (NEW)
11. Return success with injection info ✅
```

---

## 📋 Detailed Implementation

### Step 3: Identify Unique Donor Departments

```python
# Group allocations by donor department
donor_depts = {}
for alloc in created_allocations:
    dept_id = alloc.donor_department_id

    if dept_id not in donor_depts:
        donor_depts[dept_id] = {
            'department_id': dept_id,
            'allocations': [],
            'total_amount': Decimal('0')
        }

    donor_depts[dept_id]['allocations'].append(alloc)
    donor_depts[dept_id]['total_amount'] += alloc.allocated_amount

logger.info(f"  Identified {len(donor_depts)} unique donor departments")
```

### Step 4-5: Get Workflow and Remove Placeholder

```python
# Get workflow
from core_platform.repositories.workflow.definition import WorkflowDefinitionRepository
workflow_repo = WorkflowDefinitionRepository(self.session)

workflow = await workflow_repo.find_by_entity(
    entity_type='CapExProposal',
    entity_id=request.triggering_entity_id
)

if not workflow:
    logger.warning("No workflow found - skipping dynamic injection")
    return result

# Find placeholder step
placeholder = None
for step in workflow.steps:
    if step.step_id == "cross_util_dynamic_placeholder":
        placeholder = step
        break

if not placeholder:
    logger.warning("Placeholder not found - skipping dynamic injection")
    return result

placeholder_sequence = placeholder.sequence
await self.session.delete(placeholder)
await self.session.flush()

logger.info(f"  Removed placeholder at sequence {placeholder_sequence}")
```

### Step 6: Create Donor HOD Steps

```python
from core_platform.entities.workflow.step import WorkflowStep

dynamic_steps = []
sequence = placeholder_sequence

for dept_id, dept_data in donor_depts.items():
    # Get department info
    from core_platform.repositories.core.department import DepartmentRepository
    dept_repo = DepartmentRepository(self.session)
    department = await dept_repo.get_by_id(dept_id)

    if not department:
        continue

    # Get HOD for this department
    hod_user = await self._get_department_hod(dept_id)

    # Create donor HOD approval step
    step = WorkflowStep(
        id=uuid4(),
        workflow_id=workflow.id,
        step_id=f"donor_hod_{dept_id}",
        step_name=f"{department.name} HOD: Approve Budget Transfer",
        step_type="approval",
        sequence=sequence,
        status="pending",
        assigned_to_id=hod_user.id if hod_user else None,
        context={
            "metadata": {
                "is_cross_util_donor_approval": True,
                "donor_department_id": str(dept_id),
                "donor_department_name": department.name,
                "allocations": [
                    {
                        "allocation_id": str(a.id),
                        "project_id": str(a.donor_project_id),
                        "project_name": a.donor_name,
                        "amount": float(a.allocated_amount)
                    }
                    for a in dept_data['allocations']
                ],
                "total_amount": float(dept_data['total_amount']),
                "cross_util_request_id": str(request_id)
            }
        }
    )

    dynamic_steps.append(step)
    self.session.add(step)
    sequence += 1
```

### Step 7-8: Add Senior Approval Steps

```python
# Get cross-util senior levels from workflow service
from core_platform.services.finance.capex.workflow_resolution_service import WorkflowResolutionService

# Get proposal
from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
proposal_repo = CapExProposalRepository(self.session)
proposal = await proposal_repo.get_by_id(request.triggering_entity_id)

if proposal:
    workflow_service = WorkflowResolutionService(self.session)
    senior_levels = await workflow_service.get_cross_util_senior_approval_levels(
        proposal,
        request.requested_amount
    )

    # Resolve approvers and create steps
    for level in senior_levels:
        # Resolve approver for this level
        # Create workflow step
        step = WorkflowStep(
            id=uuid4(),
            workflow_id=workflow.id,
            step_id=f"cross_util_senior_{level['business_role_code']}",
            step_name=f"{level['business_role_code']}: Approve Cross-Utilization",
            step_type="approval",
            sequence=sequence,
            status="pending",
            context={
                "metadata": {
                    "is_cross_util_senior_approval": True,
                    "business_role_code": level['business_role_code'],
                    "amount": float(request.requested_amount),
                    "cross_util_request_id": str(request_id)
                }
            }
        )

        dynamic_steps.append(step)
        self.session.add(step)
        sequence += 1
```

### Step 9: Renumber Subsequent Steps

```python
# Get all steps after placeholder
subsequent_steps = [
    s for s in workflow.steps
    if s.sequence > placeholder_sequence
]

# Renumber them
offset = len(dynamic_steps)
for step in subsequent_steps:
    step.sequence += offset

logger.info(f"  Renumbered {len(subsequent_steps)} subsequent steps (+{offset})")
```

### Step 10: Activate First Donor HOD

```python
# Activate first donor HOD step
if dynamic_steps:
    dynamic_steps[0].status = "in_progress"
    dynamic_steps[0].started_at = datetime.now()

    logger.info(f"  ✅ Activated first donor HOD step: {dynamic_steps[0].step_name}")

await self.session.flush()
```

---

## ⚠️ Challenges

### Challenge 1: Finding the Workflow
**Issue:** How to get workflow from proposal ID?

**Solution Options:**
- Use WorkflowDefinitionRepository (if available)
- Query WorkflowStep table by proposal
- Pass workflow_id as parameter

### Challenge 2: Getting Department HOD
**Issue:** How to find HOD user for a department?

**Solution:**
```python
async def _get_department_hod(self, department_id: UUID) -> Optional[User]:
    # Option A: Query users with HOD role in department
    # Option B: Department.hod_id field
    # Option C: Business role mapping
```

### Challenge 3: Circular Imports
**Issue:** CrossUtilService imports WorkflowService

**Solution:** Import inside method, not at module level

---

## 🎯 Simplified First Version

For today, let's implement a **simplified version**:

1. ✅ Save allocations (already works)
2. ✅ Log that dynamic injection would happen
3. ⏸️ Skip actual injection (implement in PR #7)
4. ✅ Return success with metadata

**This allows us to:**
- Test allocation saving
- Test budget tracking integration
- Implement injection logic carefully later

---

**Should we:**
- **Option A:** Implement full dynamic injection now (2-3 hours, complex)
- **Option B:** Implement simplified version (30 min, safe)
- **Option C:** Review approach first, then decide

**Your preference?** 🤔

