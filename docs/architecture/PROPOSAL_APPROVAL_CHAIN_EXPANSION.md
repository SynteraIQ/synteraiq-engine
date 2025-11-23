# Proposal Approval Chain Expansion - Complete Flow

**Date**: 2025-01-XX
**Purpose**: Comprehensive documentation of proposal submission → workflow creation → approval chain expansion flow

---

## 🎯 Overview

This document explains the complete flow of how proposals trigger workflow creation and how approval chains are expanded at submission time using approval matrices.

**Key Principles:**
1. **Approval chains MUST be expanded at submission time** when we have the approval matrix
2. **For cross-util proposals**, some steps can be resolved immediately, others need dynamic extension
3. **Regular proposals** expand fully at submission time
4. **Cross-util proposals** may have placeholders for steps that depend on runtime conditions (e.g., donor departments, SPG intervention)

---

## 📋 Complete Flow

### Phase 1: Workflow Definition Creation (At Proposal Submission)

**File**: `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`

**Entry Point**: `resolve_workflow_for_proposal(proposal)`

**Steps:**
1. **Check budget availability** → Determine if cross-utilization is needed
2. **Create cross-utilization request** (if needed)
3. **Match approval matrices**:
   - For **cross-util proposals**: Match cross-util matrix ONLY (regular matrix deferred)
   - For **regular proposals**: Match regular matrix
4. **Generate workflow definition** with approval chains:

```python
# For cross-util proposals:
steps = [
    {
        "id": "trigger_step",
        "type": "trigger",
        "name": "Proposal Submitted"
    },
    {
        "id": "cross_util_approval_chain",
        "type": "approval_chain",
        "name": "Cross-Util Budget Assembly",
        "strategy": "approval_matrix",
        "steps": [],  # EMPTY - will be populated at expansion
        "metadata": {
            "matrix_id": "<cross_util_matrix_id>",
            "is_cross_util": True,
            "phase": "budget_assembly"
        }
    },
    {
        "id": "regular_approval_chain",
        "type": "approval_chain",
        "name": "Proposal Approval Chain",
        "strategy": "approval_matrix",
        "steps": [],  # EMPTY - will be populated at expansion
        "metadata": {
            "matrix_id": "<regular_matrix_id>" or None,  # Deferred for cross-util
            "is_cross_util": False,
            "phase": "proposal_approval",
            "deferred_resolution": True  # If matrix_id is None
        }
    }
]
```

**Key Points:**
- Approval chains are stored as `ApprovalChainStep` objects with `steps=[]` (empty)
- Each chain has `metadata.matrix_id` pointing to the approval matrix to use
- For cross-util proposals, regular approval chain may have `matrix_id=None` (deferred resolution)

---

### Phase 2: Workflow Submission & Approval Chain Expansion

**File**: `core_platform/services/finance/capex/workflow/workflow_submission_service.py`

**Entry Point**: `submit_proposal_to_workflow(proposal, ...)`

**Steps:**
1. **Get or create workflow definition** (from Phase 1)
2. **Create workflow run** record
3. **Create step runs** → **THIS IS WHERE EXPANSION HAPPENS**

#### Step Run Creation Process

**Method**: `_create_step_runs(workflow_def, workflow_run, proposal, ...)`

**Process:**
1. Extract `items` from workflow definition
2. For each item:
   - **If `type == 'approval_chain'`**: Call `_expand_approval_chain_step()`
   - **Otherwise**: Use step as-is

#### Approval Chain Expansion

**Method**: `_expand_approval_chain_step(approval_chain_item, proposal, ...)`

**Process:**
1. **Load approval matrix** from `metadata.matrix_id`
2. **For each level in approval matrix**:
   - Get `resolver` code (e.g., "requesting_department", "donor_departments", "account")
   - Get `business_role_code` (e.g., "HOD", "VP", "SPG")
   - Build resolution context
   - **Check if resolver can resolve now**: `resolver.can_resolve(context)`
   - **If YES** → Create concrete approval step(s) with assigned users
   - **If NO** → Create placeholder step for runtime expansion

3. **Return list of steps** (mix of concrete steps and placeholders)

**Example Expansion:**

```python
# Approval Matrix Levels:
[
    {
        "level": 1,
        "business_role_code": "HOD",
        "resolver": "requesting_department",
        "name": "Source HOD Approval"
    },
    {
        "level": 2,
        "business_role_code": "HOD",
        "resolver": "donor_departments",
        "name": "Donor HOD Approvals"
    },
    {
        "level": 3,
        "business_role_code": "SPG",
        "resolver": "account",
        "name": "SPG Intervention",
        "when": "shortfall_exists"
    }
]

# Expansion Result:
[
    # Level 1: Concrete step (can resolve now)
    {
        "id": "cross_util_approval_chain_level_1",
        "type": "approval",
        "name": "Source HOD Approval",
        "assignment": {
            "type": "user",
            "users": ["<user_id>"]
        },
        "status": "pending"
    },
    # Level 2: Placeholder (donor departments not known yet)
    {
        "id": "cross_util_approval_chain_level_2_placeholder",
        "type": "approval_chain",
        "name": "Donor HOD Approvals - Awaiting donor_departments resolution",
        "metadata": {
            "placeholder": True,
            "reason": "Awaiting donor_departments resolution"
        }
    },
    # Level 3: Concrete step (can resolve now)
    {
        "id": "cross_util_approval_chain_level_3",
        "type": "approval",
        "name": "SPG Intervention",
        "assignment": {
            "type": "user",
            "users": ["<spg_user_id>"]
        },
        "status": "pending"
    }
]
```

---

## 🔧 Resolvers

**File**: `core_platform/services/finance/capex/workflow/resolver_registry.py`

### RequestingDepartmentResolver

**Purpose**: Resolves approver from the requesting department (e.g., Initiator's HOD)

**Can Resolve At Submission**:
- ✅ **YES** - If `department_id` is available (always available from proposal)

**Example**:
```python
context = {
    "account_id": "<account_id>",
    "business_role_code": "HOD",
    "department_id": "<proposal.department_id>"  # ✅ Available at submission
}
resolver.can_resolve(context)  # True → Creates concrete step
```

### DonorDepartmentsResolver

**Purpose**: Resolves approvers from multiple donor departments (parallel execution)

**Can Resolve At Submission**:
- ⚠️ **MAYBE** - Depends on whether donor department IDs are known

**Example**:
```python
# Scenario 1: Donor departments known (from cross_util_initiator_selections)
context = {
    "account_id": "<account_id>",
    "business_role_code": "HOD",
    "department_ids": ["<dept1_id>", "<dept2_id>"]  # ✅ Available
}
resolver.can_resolve(context)  # True → Creates concrete steps

# Scenario 2: Donor departments not known yet
context = {
    "account_id": "<account_id>",
    "business_role_code": "HOD",
    "department_ids": []  # ❌ Empty list
}
resolver.can_resolve(context)  # False → Creates placeholder
```

**How Donor Departments Are Determined**:
- Method: `_get_donor_department_ids(proposal)`
- Source: `proposal.cross_util_initiator_selections` (project selections)
- Process: Extract project IDs → Query projects → Get department IDs

### AccountResolver

**Purpose**: Resolves account-level approver (e.g., VP, CEO, SPG)

**Can Resolve At Submission**:
- ✅ **YES** - If `account_id` and `business_role_code` are available (always available)

**Example**:
```python
context = {
    "account_id": "<account_id>",
    "business_role_code": "SPG"  # ✅ Available at submission
}
resolver.can_resolve(context)  # True → Creates concrete step
```

---

## 🔄 Cross-Utilization Flow

### Scenario 1: Cross-Util Proposal with All Context Available

**At Submission:**
1. ✅ Cross-util approval chain expands:
   - ✅ Source HOD → Concrete step
   - ✅ Donor HODs → Concrete steps (if projects selected)
   - ✅ SPG → Concrete step (if configured)
2. ✅ Regular approval chain expands:
   - ✅ All approval levels → Concrete steps

**Result**: Fully expanded workflow, no placeholders

### Scenario 2: Cross-Util Proposal with Missing Context

**At Submission:**
1. ⚠️ Cross-util approval chain expands:
   - ✅ Source HOD → Concrete step
   - ⏸️ Donor HODs → Placeholder (projects not selected yet)
   - ✅ SPG → Concrete step
2. ⏸️ Regular approval chain:
   - ⏸️ Placeholder (final amount unknown until budget assembly completes)

**At Runtime (Dynamic Extension):**
1. When donor departments are selected → Expand donor HOD placeholder
2. When budget assembly completes → Expand regular approval chain placeholder

---

## 🎯 Key Implementation Details

### Expansion at Submission Time

**Why Expand at Submission?**
- We have the approval matrix at submission time
- We can resolve most steps immediately using resolvers
- Creates concrete `StepRun` records with assigned users
- Better user experience (users see their pending approvals immediately)

**What Gets Expanded?**
- ✅ Steps that can be resolved immediately (have all required context)
- ✅ Steps that match conditional logic (`when` conditions)

**What Gets Deferred?**
- ⏸️ Steps that depend on runtime conditions (e.g., donor departments)
- ⏸️ Steps that depend on dynamic data (e.g., final amount for cross-util)

### Placeholder Steps

**When Created:**
- When resolver cannot resolve (missing context)
- When approval matrix is deferred (cross-util regular chain)

**What They Contain:**
- `type: "approval_chain"` (not "approval")
- `metadata.placeholder: True`
- `metadata.reason: "..."` (why it's a placeholder)

**How They're Resolved:**
- At runtime by `ApprovalChainExecutor`
- Uses `ApprovalMatrixStrategy` to expand at execution time

### Step Name Handling

**Priority:**
1. Explicit `name` from level config
2. Business role label from approval chain
3. Derived step name using `_derive_step_name()`

**Fallback Logic:**
```python
def _derive_step_name(step: Dict[str, Any], idx: int) -> str:
    # 1. Try to get business role label
    role_code = step.get('metadata', {}).get('business_role_code')
    role_label = _format_business_role_label(role_code)

    # 2. Use step type
    step_type = step.get('type', 'Step')

    # 3. Combine or use generic
    if role_label:
        return f"{role_label} {step_type}".strip()
    return f"{step_type} {idx + 1}".strip()
```

---

## 🔍 Troubleshooting

### Issue: Approval Chain Not Expanding

**Check:**
1. Is `metadata.matrix_id` present in approval chain?
2. Is the approval matrix loaded successfully?
3. Are approval levels present in the matrix?

### Issue: Too Many Placeholders

**Check:**
1. Are resolvers receiving correct context?
2. Is `can_resolve()` returning False incorrectly?
3. Are donor department IDs being extracted correctly?

### Issue: Step Name Is None

**Check:**
1. Is `name` field in level config?
2. Is `business_role_code` in level config?
3. Is `_derive_step_name()` being called for fallback?

---

## 📝 Summary

**Approval chain expansion happens at workflow submission time:**

1. **Workflow Definition Creation** (proposal submission):
   - Creates workflow definition with approval chain steps (empty `steps=[]`)
   - Stores `matrix_id` in metadata for each chain

2. **Approval Chain Expansion** (workflow submission):
   - For each approval chain, loads the approval matrix
   - For each level in matrix, checks if resolver can resolve
   - Creates concrete steps if resolvable, placeholders if not

3. **Dynamic Extension** (runtime, if needed):
   - Placeholders are expanded by `ApprovalChainExecutor` at runtime
   - Uses same approval matrix and resolvers

**For cross-util proposals:**
- Most steps can be expanded at submission
- Some steps (donor HODs, deferred regular chain) may be placeholders
- These are expanded dynamically when context becomes available

