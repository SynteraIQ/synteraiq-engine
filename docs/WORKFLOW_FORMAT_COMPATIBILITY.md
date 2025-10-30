# Workflow Format Compatibility Analysis 🔄

**Date:** 2025-10-30  
**Issue:** Form Builder vs CapEx Workflow Format Differences  
**Status:** CRITICAL - Needs Alignment

---

## 🚨 The Problem

**You have TWO different workflow definition formats!**

### Format 1: Form Builder (flow/core/models.py)

```python
# WorkflowDefinition (dataclass)
{
    "name": "Approval Flow",
    "description": "...",
    "version": "1.0.0",
    "step_groups": [
        {
            "id": "group_1",
            "name": "Approval Sequence",
            "execution_type": "sequential",  # or "parallel"
            "steps": [
                {
                    "id": "step_1",
                    "name": "HOD Approval",
                    "type": "approval",
                    "agent_type": "approval",  # ✅ HAS agent_type
                    "inputs": {...},           # ✅ HAS inputs
                    "timeout_seconds": 300,
                    "retries": 0
                }
            ]
        }
    ],
    "triggers": [],
    "inputs_schema": {},
    "outputs_schema": {},
    "metadata": {},
    "tags": []
}
```

**Key Characteristics:**
- ✅ Uses `flow.core.models.WorkflowDefinition` dataclass
- ✅ Has `step_groups` array
- ✅ Each step has `agent_type` and `inputs`
- ✅ Created by `WorkflowBuilder.build(react_flow)`
- ✅ Stored in `WorkflowDefinition.definition` (JSON column)
- ✅ Used by `UniversalWorkflow.run()`

---

### Format 2: CapEx (WorkflowResolutionService)

```python
# Dictionary format
{
    "workflow_type": "capex_approval",
    "entity_type": "capex_proposal",
    "entity_id": "uuid...",
    "proposal_id": "uuid...",
    "proposal_no": "PROP-001",
    "proposal_name": "...",
    "proposal_amount": 1000000.0,
    "proposal_category": "...",
    "matched_matrix_id": "uuid...",
    "matched_matrix_name": "Standard Approval",
    "approval_levels": [...],  # From ApprovalMatrix
    
    "step_groups": [
        {
            "id": "approval_sequence",
            "name": "Approval Sequence",
            "execution_type": "sequential",
            "steps": [
                {
                    "id": "approval_level_1",
                    "name": "HOD Approval",
                    "type": "approval",
                    "agent_type": "approval",  # ✅ NOW HAS (we just added!)
                    "inputs": {...},           # ✅ NOW HAS (we just added!)
                    "level_order": 1,
                    "business_role_code": "HOD",
                    "business_role_name": "Head of Department",
                    "sla_hours": 24,
                    "approver_user_ids": [...],
                    "approver_emails": [...]
                }
            ]
        }
    ],
    
    "total_approval_levels": 3,
    "needs_cross_util": false,
    "estimated_duration_hours": 72
}
```

**Key Characteristics:**
- ⚠️  Plain dictionary (not dataclass)
- ✅ Has `step_groups` array (SAME structure!)
- ✅ NOW has `agent_type` and `inputs` (we just added!)
- ⚠️  Has extra CapEx-specific fields
- ⚠️  Created by `WorkflowResolutionService.resolve_workflow_for_proposal()`
- ✅ Stored in `WorkflowDefinition.definition` (JSON column)
- ❓ Should be compatible with `UniversalWorkflow.run()`

---

## 🔍 Key Differences

| Aspect | Form Builder | CapEx | Compatible? |
|--------|-------------|--------|-------------|
| **Format** | Dataclass → dict | Plain dict | ✅ YES (after conversion) |
| **step_groups** | Yes | Yes | ✅ IDENTICAL |
| **agent_type** | Yes | Yes (NEW) | ✅ YES |
| **inputs** | Yes | Yes (NEW) | ✅ YES |
| **Extra fields** | Standard fields | CapEx fields | ⚠️  EXTRA (but OK) |
| **Execution** | UniversalWorkflow | UniversalWorkflow | ✅ SHOULD WORK |

---

## 💡 Critical Insights

### ✅ GOOD NEWS: Core Structure is Compatible!

**Both formats have:**
```python
{
    "step_groups": [
        {
            "id": "...",
            "name": "...",
            "execution_type": "sequential",  # or "parallel"
            "steps": [
                {
                    "id": "...",
                    "name": "...",
                    "type": "approval",  # or "system", "placeholder"
                    "agent_type": "approval",  # ✅ BOTH HAVE NOW
                    "inputs": {...}           # ✅ BOTH HAVE NOW
                }
            ]
        }
    ]
}
```

**UniversalWorkflow only cares about:**
- `step_groups[].steps[]` structure
- `step.id`, `step.name`, `step.type`
- `step.agent_type`, `step.inputs` ✅
- `step_groups[].execution_type`

**UniversalWorkflow IGNORES:**
- Extra top-level fields (entity_id, proposal_no, etc.)
- Extra step fields (business_role_code, sla_hours, etc.)

---

## 🎯 What We Need to Check

### 1. Verify WorkflowInput Compatibility ✅

**Form Builder creates:**
```python
WorkflowInput(
    workflow_run_id=UUID(...),
    entity_type="capex_proposal",      # ✅ We have this
    entity_id=UUID(...),                # ✅ We have this
    workspace_id=UUID(...),             # ✅ We have this
    account_id=UUID(...),               # ✅ We have this
    context={                           # ✅ We pass this
        "entity_type": "capex_proposal",
        "entity_id": "...",
        ...
    }
)
```

**CapEx should create the same!**

---

### 2. Check WorkflowExecutor.execute_workflow() ✅

**Current CapEx code:**
```python
# In proposal_service.py:
workflow_run_id = await workflow_executor.execute_workflow(
    workflow_def=workflow_def,          # Our dict format
    entity_type='capex_proposal',
    entity_id=proposal.id,
    workspace_id=proposal.workspace_id,
    account_id=proposal.account_id
)
```

**Does WorkflowExecutor accept plain dict?** 🔍 Need to verify!

---

### 3. Check UniversalWorkflow.run() ✅

**UniversalWorkflow.run() signature:**
```python
@workflow.run
async def run(self, input: WorkflowInput) -> WorkflowOutput:
    # Uses input.context to get workflow definition
    # Expects step_groups structure
```

**Should work if WorkflowExecutor passes correct WorkflowInput!**

---

## 🔧 Potential Issues & Fixes

### Issue 1: WorkflowExecutor Expects Dataclass? ❓

**If WorkflowExecutor does this:**
```python
workflow_def = WorkflowDefinition.from_dict(workflow_def_dict)
```

**Then we're OK!** ✅

**If it expects dataclass directly:**
```python
# We'd need to convert CapEx dict to dataclass
workflow_def_obj = WorkflowDefinition.from_dict(workflow_def)
```

---

### Issue 2: Missing Required Fields? ❓

**Form Builder format has:**
- `version`, `triggers`, `inputs_schema`, `outputs_schema`, `metadata`, `tags`

**CapEx format doesn't have these!**

**Fix:**
Add defaults in `_generate_workflow_definition()`:
```python
workflow_def = {
    # Existing CapEx fields
    "workflow_type": "capex_approval",
    "entity_type": "capex_proposal",
    ...
    
    # Add Form Builder compatibility fields
    "version": "1.0.0",
    "triggers": [],
    "inputs_schema": {},
    "outputs_schema": {},
    "metadata": {
        "source": "capex_workflow_resolution",
        "proposal_id": str(proposal.id),
        "matched_matrix": matrix.name if matrix else None
    },
    "tags": ["capex", "approval"]
}
```

---

### Issue 3: Step Format Differences? ✅

**Form Builder steps have:**
- `timeout_seconds`, `retries`

**CapEx steps have:**
- `sla_hours`, `level_order`, `business_role_code`

**This is OK!** UniversalWorkflow ignores extra fields.

**But we should add timeout:**
```python
step = {
    "id": "approval_level_1",
    "agent_type": "approval",
    "inputs": {...},
    "timeout_seconds": sla_hours * 3600,  # Convert hours to seconds
    ...
}
```

---

## 🧪 Testing Plan

### Test 1: Form Builder Workflow (Baseline)

```bash
# 1. Create workflow via form builder
POST /workflow/builder/
{
    "name": "Test Approval",
    "react_flow": {...}
}

# 2. Execute workflow
# Should work (already tested by engineer)

# 3. Approve step
# Should call our new decision_handler activities ✅
```

---

### Test 2: CapEx Workflow (Target)

```bash
# 1. Submit proposal
POST /proposals/{id}/submit

# 2. Check workflow created
GET /workflow/runs?entity_id={proposal_id}

# 3. Verify format
{
    "step_groups": [...]  # Should match form builder structure
}

# 4. Approve step
# Should call decision_handler activities ✅

# 5. Check business logic executed
# Budget allocated, status updated, audit trail ✅
```

---

### Test 3: Cross-Compatibility

**Can we execute a CapEx workflow with form builder UI?**

```bash
# 1. Get CapEx workflow definition
GET /workflow/definitions/{workflow_def_id}

# 2. Load in form builder UI (if possible)
# Should display steps correctly

# 3. Execute from form builder
# Should work!
```

---

## 📋 Action Items

### Immediate (Before Testing)

1. **✅ Verify WorkflowExecutor Accepts Dict**
   - Check `core_platform/services/workflow/execution/workflow_executor.py`
   - Does it call `WorkflowDefinition.from_dict()`?
   - Or does it expect dataclass?

2. **⏳ Add Missing Fields to CapEx Format**
   - Add `version`, `triggers`, `inputs_schema`, etc.
   - Add `timeout_seconds` to steps

3. **⏳ Add Conversion Helper (if needed)**
   ```python
   def capex_to_universal_format(capex_def: Dict) -> WorkflowDefinition:
       """Convert CapEx format to UniversalWorkflow format"""
       return WorkflowDefinition.from_dict({
           "name": capex_def.get("proposal_name", "CapEx Approval"),
           "description": f"Approval for {capex_def.get('proposal_no')}",
           "version": "1.0.0",
           "step_groups": capex_def["step_groups"],  # ALREADY COMPATIBLE!
           "triggers": [],
           "metadata": {
               "source": "capex",
               "entity_id": capex_def["entity_id"]
           }
       })
   ```

### Testing (After Fix)

4. **⏳ Test CapEx Workflow End-to-End**
   - Submit → Execute → Approve → Verify

5. **⏳ Test Form Builder Workflow**
   - Create → Execute → Approve → Verify

6. **⏳ Compare Logs**
   - Both should show same execution patterns
   - Both should call decision_handler activities

---

## 🎯 Expected Outcome

**After alignment, BOTH workflows should:**

1. ✅ Use same `step_groups` structure
2. ✅ Have `agent_type` and `inputs` in steps
3. ✅ Execute via `UniversalWorkflow.run()`
4. ✅ Call `execute_step_activity` → Agents
5. ✅ Wait for approval signals
6. ✅ Call `handle_approval_decision_activity` ✅
7. ✅ Execute business logic (budget, status, audit)

**Difference:** Extra CapEx metadata (proposal_no, amount, etc.) - but that's OK!

---

## 🚀 Next Step: Investigate WorkflowExecutor

**We need to check:**
```python
# core_platform/services/workflow/execution/workflow_executor.py

async def execute_workflow(
    self,
    workflow_def: Dict[str, Any] | WorkflowDefinition,  # Which type?
    entity_type: str,
    entity_id: UUID,
    ...
):
    # Does it convert dict to dataclass?
    # Or pass dict directly to Temporal?
```

**Want me to investigate this now?** 🔍

