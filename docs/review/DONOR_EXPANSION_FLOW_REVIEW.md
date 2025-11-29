# Donor Expansion Flow Review

## Current Flow for `resolver == 'donors'`

### Phase 1: Workflow Definition Creation

**Location**: `capex_workflow_resolution_service.py::_resolve_approval_steps()`

When a level has `resolver == 'donors'`:
1. Creates an `ApprovalChainStep` (not `ApprovalStep`)
2. Stores it in workflow definition with:
   - `type="approval_chain"`
   - `strategy="approval_matrix"`
   - `metadata.matrix_id` = matrix UUID
   - `metadata.resolver` = "donors"

**Result**: Workflow definition contains `ApprovalChainStep` for donor HODs

---

### Phase 2: Workflow Submission

**Location**: `workflow_submission_service.py::_create_step_runs()`

#### Step 1: Extract Items from Definition
- Reads `workflow_def.definition['items']`
- Finds item with `type == 'approval_chain'`
- Calls `_expand_approval_chain_step()`

#### Step 2: Expand Approval Chain
**Location**: `workflow_submission_service.py::_expand_approval_chain_step()`

**For "donors" resolver** (lines 786-848):
1. **Sets empty department_ids** (line 799):
   ```python
   level_context["department_ids"] = []
   ```
   - **Reason**: Source HOD can change allocations, so donor departments must be determined at runtime based on final allocations

2. **Checks if resolver can resolve** (line 807):
   ```python
   if resolver.can_resolve(level_context) and resolver_code != "donors":
   ```
   - For "donors", `can_resolve()` returns `False` (empty `department_ids`)
   - **Always creates placeholder** (line 820)

3. **Creates placeholder step** (line 820-850):
   - `type="approval_chain"`
   - `metadata.placeholder=True`
   - `metadata.runtime_expansion=True`
   - `metadata.resolver="donors"`
   - `metadata.business_role_code="HOD"`
   - `metadata.deferred_reason="Source HOD can modify allocations during approval"`

4. **Creates StepRun** with placeholder:
   - `step_type="approval_chain"`
   - `status="pending"`
   - `context` contains placeholder metadata

**Result**: StepRun created with `type="approval_chain"` and `metadata.placeholder=True`

---

### Phase 3: Temporal Workflow Execution

**Location**: `definition_executor_workflow.py::run()`

#### Step 1: Load StepRuns
- Queries `step_runs` table
- Gets placeholder StepRun with `type="approval_chain"`

#### Step 2: Execute StepRun
**Location**: `step_executor.py::execute_step_with_agent()`

**Detection** (line 246):
```python
is_approval_chain = step.type.value == "approval_chain"

if is_approval_chain:
    # Expand approval_chain into concrete approval steps via activity
    result = await execute_approval_chain_expansion(...)
```

**Expansion** (line 302-355):
- Calls `expand_approval_chain` activity
- Passes `workflow_context` from `workflow_state.context`

#### Step 3: ApprovalChainExecutor Expansion
**Location**: `approval_chain_executor.py::expand_and_create_steps()`

1. **Resolves Strategy** (line 112):
   - Uses `ApprovalMatrixStrategy` (from `strategy="approval_matrix"`)

2. **Calls Strategy.expand()** (line 122):
   - `ApprovalMatrixStrategy.expand()` is called

#### Step 4: ApprovalMatrixStrategy Expansion
**Location**: `approval_matrix_strategy.py::_generate_steps_for_level()`

**For `resolver == 'donors'`** (line 364-405):
1. **Gets donor departments** (line 366):
   ```python
   donor_departments = self._get_donor_departments(context)
   ```

2. **`_get_donor_departments()` implementation** (line 495-508):
   ```python
   def _get_donor_departments(self, context: StrategyContext) -> List[Dict[str, Any]]:
       cross_util = context.workflow_context.get('cross_util', {})
       donor_departments = cross_util.get('donor_departments', [])
       return donor_departments
   ```

3. **If no donor departments** (line 368-369):
   ```python
   if not donor_departments:
       return []  # Returns empty list - no steps created!
   ```

4. **Creates approval steps** (line 372-403):
   - One step per donor department
   - Parallel execution (same `level`, different `level_order`)

---

## Critical Question: When is `donor_departments` populated?

**Expected Location**: `workflow_context['cross_util']['donor_departments']`

**When should it be populated?**
1. **At workflow start?** - No, allocations haven't been finalized yet
2. **After source HOD approves?** - Yes, this is when final allocations are known
3. **When placeholder step executes?** - Depends on execution order

**Current Issue**:
- Placeholder step is created at submission time
- It's in the StepRun list and will execute in sequence
- But `donor_departments` may not be populated yet when it executes

---

## Potential Problems

### Problem 1: Execution Order

**Scenario**:
1. Step 1: Source HOD Approval (concrete step)
2. Step 2: Donor HOD Approvals (placeholder - `type="approval_chain"`)
3. Step 3: SPG Approval (concrete step)

**Issue**:
- If Step 2 executes before Step 1 completes, `donor_departments` won't be in context
- `_get_donor_departments()` returns empty list
- No approval steps created → workflow continues without donor approvals

**Expected Behavior**:
- Step 2 should wait until Step 1 completes
- After Step 1, `donor_departments` should be populated in workflow context
- Then Step 2 expands into donor HOD approval steps

### Problem 2: Context Population

**Question**: Who populates `workflow_context['cross_util']['donor_departments']`?

**Possible Sources**:
1. Source HOD approval activity (when allocations are finalized)
2. Budget allocation service (when allocations are created)
3. Workflow submission service (if allocations exist at submission)

**Need to verify**: Is this context being populated correctly?

### Problem 3: Placeholder vs. ApprovalChainStep

**Current Behavior**:
- At submission: Creates placeholder StepRun with `type="approval_chain"`
- At runtime: Detects `type="approval_chain"` and expands it

**Alternative Approach**:
- At submission: Don't create StepRun for placeholder
- At runtime: When source HOD approves, dynamically create StepRuns for donor HODs

**Question**: Which approach is being used?

---

## Files to Review

1. **`workflow_submission_service.py`**:
   - `_expand_approval_chain_step()` (line 673) - Creates placeholder
   - `_get_donor_department_ids()` (line 1020) - Gets donor dept IDs from proposal

2. **`approval_matrix_strategy.py`**:
   - `_get_donor_departments()` (line 495) - Gets from workflow context
   - `_generate_steps_for_level()` (line 364) - Handles "donors" resolver

3. **`step_executor.py`**:
   - `execute_step_with_agent()` (line 246) - Detects approval_chain
   - `execute_approval_chain_expansion()` (line 302) - Expands at runtime

4. **`approval_chain_executor.py`**:
   - `expand_and_create_steps()` (line 55) - Creates StepRuns for expanded steps

---

## Questions to Answer

1. **When is `workflow_context['cross_util']['donor_departments']` populated?**
   - Is it populated at workflow start?
   - Is it populated after source HOD approval?
   - Is it populated when allocations are finalized?

2. **What happens if `donor_departments` is empty when placeholder executes?**
   - Does it return empty list (no steps created)?
   - Does it wait for context to be populated?
   - Does it fail the workflow?

3. **Is the execution order correct?**
   - Does donor placeholder execute after source HOD approval?
   - Or can it execute before (causing empty expansion)?

4. **How are donor departments determined?**
   - From `proposal.cross_util_initiator_selections` (initial selections)?
   - From `CrossUtilizationAllocation` records (final allocations)?
   - From workflow context (populated by source HOD approval)?

---

## Recommended Review Steps

1. **Trace workflow context population**:
   - Find where `workflow_context['cross_util']` is set
   - Verify `donor_departments` is populated correctly

2. **Check execution order**:
   - Verify placeholder step sequence is after source HOD approval
   - Verify context is populated before placeholder executes

3. **Test empty donor_departments scenario**:
   - What happens if placeholder executes with empty list?
   - Does workflow continue or fail?

4. **Verify expansion logic**:
   - Does `ApprovalMatrixStrategy._get_donor_departments()` work correctly?
   - Are expanded steps created with correct assignments?

---

## Summary

**Current Flow**:
1. ✅ Workflow definition creates `ApprovalChainStep` for donors
2. ✅ Submission creates placeholder StepRun with `type="approval_chain"` (intentional - allocations not finalized yet)
3. ✅ Runtime detects `approval_chain` and expands it via `ApprovalChainExecutor`
4. ✅ **FIXED**: `_get_donor_departments()` now queries `CrossUtilizationAllocation` records from database

**Key Fix**:
- Changed `_get_donor_departments()` from reading `workflow_context['cross_util']['donor_departments']` (which was never populated)
- Now queries `CrossUtilizationAllocation` records using `cross_util_request_id` from workflow context
- Extracts unique `donor_department_id` values from allocations
- Queries `Department` entities to get full details (id, code, name)
- Returns list of department dicts for expansion

**How It Works**:
1. Placeholder StepRun executes at runtime (after allocations are finalized)
2. `ApprovalMatrixStrategy._get_donor_departments()` is called
3. Gets `cross_util_request_id` from `workflow_context['cross_util_request_id']`
4. Queries `CrossUtilizationAllocation` records for that request
5. Extracts unique `donor_department_id` values
6. Queries `Department` entities to get full details
7. Returns list: `[{'id': '...', 'code': 'HR', 'name': 'Human Resources'}, ...]`
8. `_generate_steps_for_level()` loops over departments and creates one `ApprovalStep` per department HOD

**Execution Order**:
- Source HOD approves → Allocations finalized → Donor placeholder expands → Donor HOD steps created → Donor HODs approve

**Status**: ✅ **FIXED** - Donor expansion now queries database instead of relying on workflow context

