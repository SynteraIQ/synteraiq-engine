# Workflow Definition Step Names Review

## Current Flow

### Step 1: Approval Matrix Structure

The approval matrix stores `approval_levels` as a JSON array:

```json
{
  "approval_levels": [
    {
      "level": 1,
      "business_role_id": "uuid-1",
      "business_role_code": "GM",
      "name": null,  // ← Optional field
      "sla_hours": 24,
      "resolver": "role"
    },
    {
      "level": 2,
      "business_role_id": "uuid-2",
      "business_role_code": "VP",
      "name": null,  // ← Optional field
      "sla_hours": 48,
      "resolver": "role"
    }
  ]
}
```

### Step 2: Workflow Definition Generation

In `capex_workflow_resolution_service.py::_resolve_approval_steps()`:

```python
# Line 328
step_name = level_data.get('name') or f"Approval Level {level_num}"
```

**Current Behavior**:
- If `level_data.get('name')` exists and is not None → use it
- Otherwise → default to `f"Approval Level {level_num}"`

**Result**: If approval matrix levels don't have `name` set, you get:
- "Approval Level 1"
- "Approval Level 2"
- etc.

### Step 3: Workflow Definition Structure

The workflow definition is created at line 609-626:

```python
workflow_dict = {
    "workflow_type": WORKFLOW_TYPE_CAPEX_APPROVAL,
    "entity_type": ENTITY_TYPE_CAPEX_PROPOSAL_LOWER,
    "entity_id": str(proposal.id),
    "proposal_id": str(proposal.id),
    "proposal_no": proposal.proposal_no,
    "proposal_name": proposal.name,
    "proposal_amount": float(proposal.amount),
    "proposal_category": proposal.category,
    "items": steps,  # ← Array of step dictionaries
    "is_cross_util": is_cross_util,
    "matrix_id": str(matrix.id),
    "matrix_name": matrix.name,
    "approval_expansion_strategy": STRATEGY_APPROVAL_MATRIX,
    "total_workflow_steps": len(steps),
    "approval_levels": len(matrix.approval_levels),
    "estimated_duration_hours": sum(...)
}
```

Each step in `items` array has:
```python
{
    "id": "approval_level_1",
    "name": "Approval Level 1",  // ← This is what we're seeing
    "type": "approval",
    "level": 1,
    "sequence": 1,
    "assignment": {
        "type": "business_role",
        "role_code": "GM",
        "role_id": "uuid-1",
        "role_name": null,  // ← Not stored to avoid stale data
        "resolver": "role"
    },
    "decision_type": "any",
    "sla_hours": 24,
    "metadata": {...}
}
```

## The Problem

**"Approval Level 1" and "Approval Level 2" are generic fallback names** when:
1. Approval matrix levels don't have `name` field set
2. OR `name` field is `None`

## Solutions

### Option 1: Auto-Generate Names from Business Role

Generate step names from business role name/code:

```python
# In _resolve_approval_steps()
business_role = await self.business_role_repo.get_by_id(UUID(str(role_id)))

# Generate name from role
if level_data.get('name'):
    step_name = level_data.get('name')
else:
    # Auto-generate from business role
    role_name = business_role.name or business_role.code or "Approver"
    step_name = f"{role_name} Approval"
    # Result: "General Manager Approval", "VP Approval", etc.
```

**Pros**:
- ✅ Better than generic "Approval Level 1"
- ✅ Uses actual role information
- ✅ No UI changes needed

**Cons**:
- ⚠️ Names might become stale if role is renamed (but we don't store role_name anyway)

### Option 2: Require Names in Approval Matrix

Make `name` field required in approval matrix creation.

**Pros**:
- ✅ Full control over step names
- ✅ Can be descriptive (e.g., "Source HOD Review", "SPG Allocation")

**Cons**:
- ⚠️ Requires UI changes
- ⚠️ Breaking change for existing matrices

### Option 3: Generate Names at Workflow Definition Time (Recommended)

Generate descriptive names from business role + resolver context:

```python
# In _resolve_approval_steps()
if level_data.get('name'):
    step_name = level_data.get('name')
else:
    # Generate from business role + resolver
    role_name = business_role.name or business_role.code or "Approver"
    resolver = level_data.get('resolver')

    if resolver == 'source':
        step_name = f"{role_name} (Requesting Department)"
    elif resolver == 'donors':
        step_name = f"{role_name} (Contributing Departments)"
    elif resolver == 'strategic':
        step_name = f"{role_name} (Strategic)"
    else:
        step_name = f"{role_name} Approval"
```

**Pros**:
- ✅ Best of both worlds
- ✅ Descriptive names without requiring UI changes
- ✅ Uses resolver context for clarity
- ✅ Falls back gracefully

**Cons**:
- ⚠️ Names generated at definition time (but that's fine - they're just for display)

## Recommendation

**Use Option 3**: Generate names from business role + resolver context at workflow definition time.

This provides:
- Better UX (descriptive names)
- No breaking changes
- Uses available context (role + resolver)
- Still allows explicit names if provided

## Implementation

**Status**: ✅ Implemented

**Changes Made**:
1. **Step Name Generation** (Option 3):
   - Priority: explicit `name` from matrix > generated from role + resolver > fallback
   - Generated names:
     - `resolver == 'source'` → `"{role_name} (Requesting Department)"`
     - `resolver == 'donors'` → `"{role_name} (Contributing Departments)"`
     - `resolver == 'strategic'` → `"{role_name} (Strategic)"`
     - Default → `"{role_name} Approval"`

2. **Single Source of Truth**:
   - Steps come ONLY from approval matrix via `_resolve_approval_steps()`
   - Each approval level produces exactly ONE step

3. **Simplified Architecture**:
   - Removed `_expand_approval_chain_step()` and related helper methods (~650 lines)
   - `ApprovalChainStep` is now passed through directly as a `StepRun`
   - Expansion of `ApprovalChainStep` happens at RUNTIME in Temporal workflow executor, not at submission

**Code Locations**:
- `capex_workflow_resolution_service.py::_resolve_approval_steps()` - Creates steps
- `workflow_submission_service.py::_create_step_runs()` - Passes through directly

**Flow**:
```
Approval Matrix → _resolve_approval_steps() → workflow definition
                                                    ↓
                    _create_step_runs() (no expansion) → StepRun entities
                                                    ↓
                    Temporal Workflow Executor → Runtime expansion for approval_chain
```

---

**Last Updated**: 2025-01-27

