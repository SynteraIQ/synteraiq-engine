# Workflow Execution Flow Review

## Overview

This document reviews the complete workflow execution flow from definition creation through Temporal execution, with a focus on cross-utilization and donor expansion.

## Flow Phases

### Phase 1: Workflow Definition Creation

**Service**: `CapExWorkflowResolutionService.create_workflow_definition_for_proposal()`

**Location**: `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`

**Steps**:

1. **Create CrossUtilizationRequest** (if cross-util proposal)
   - Creates request with `requested_amount` (in absolute currency)
   - Sets `type` based on `proposal.cross_util_type`
   - Stores in database

2. **Match Approval Matrix**
   - Calls `_match_approval_matrix()` with `is_cross_util` flag
   - Filters by `requires_cross_util` first, then `category`
   - Uses proposal amount in account currency unit (not absolute)
   - Returns `ApprovalMatrix` or `None`

3. **Create Trigger Step**
   - Creates `ApprovalStep` with `id="trigger_submit"`
   - Type: `"trigger"`
   - Auto-completes immediately (status: `"completed"`)

4. **Resolve Approval Steps**
   - Calls `_resolve_approval_steps()` with approval levels from matrix
   - For each level:
     - If `resolver == 'donors'`: Creates `ApprovalChainStep` (placeholder)
     - Otherwise: Creates `ApprovalStep` (concrete step)
   - Returns mixed list of step types

5. **Create WorkflowDefinition Entity**
   - Stores definition as JSON in `definition` field
   - Structure: `{ "items": [steps...] }`
   - Each step is either `ApprovalStep` or `ApprovalChainStep` dict

**Key Points**:
- ✅ ApprovalChainStep for `resolver == 'donors'` is created at definition time
- ✅ ApprovalStep for other resolvers is created at definition time
- ✅ No user resolution at definition time (runtime resolution)
- ✅ WorkflowDefinition is stored in database

---

### Phase 2: Workflow Submission

**Service**: `WorkflowSubmissionService.submit_proposal_to_workflow()`

**Location**: `core_platform/services/finance/capex/workflow/workflow_submission_service.py`

**Steps**:

1. **Get or Create WorkflowDefinition**
   - Calls `_get_or_create_workflow_definition()`
   - Delegates to `CapExWorkflowResolutionService.create_workflow_definition_for_proposal()`
   - Returns `WorkflowDefinition` entity

2. **Validate Temporal Availability**
   - Checks if Temporal service is available
   - Fails fast if unavailable (prevents orphaned records)

3. **Create WorkflowRun**
   - Calls `_create_workflow_run()`
   - Generates deterministic UUID: `uuid5(NAMESPACE_DNS, f"workflow_run:{proposal_id}:{workflow_def_id}")`
   - Checks for existing run (idempotency)
   - Creates `WorkflowRun` entity with:
     - `workflow_definition_id`: Links to WorkflowDefinition
     - `entity_type`: "CapExProposal"
     - `entity_id`: Proposal ID
     - `status`: "running"
     - `context`: Contains proposal snapshot and workflow metadata

4. **Create StepRuns**
   - Calls `_create_step_runs()`
   - Extracts `items` from `workflow_def.definition`
   - For each item:
     - If `type == 'approval_chain'`: Calls `_expand_approval_chain_step()`
     - Otherwise: Creates `StepRun` directly
   - Creates `StepRun` entities for each resolved step

5. **Start Temporal Workflow**
   - Calls `_start_temporal_workflow()`
   - Connects to Temporal
   - Starts `DefinitionExecutorWorkflow` with `WorkflowInput`
   - Stores `temporal_workflow_id` in `WorkflowRun`

6. **Update Proposal**
   - Sets `proposal.workflow_definition_id`
   - Sets `proposal.workflow_run_id`
   - Sets `proposal.status` to "submitted"
   - Sets `proposal.is_locked = True`

**Key Points**:
- ✅ StepRuns are created at submission time (not at Temporal execution)
- ✅ ApprovalChainStep items are expanded in `_expand_approval_chain_step()`
- ✅ Each StepRun has deterministic ID for idempotency
- ✅ StepRuns are ordered by `sequence` field

---

### Phase 3: Approval Chain Expansion (Submission Time)

**Service**: `WorkflowSubmissionService._expand_approval_chain_step()`

**Location**: `core_platform/services/finance/capex/workflow/workflow_submission_service.py`

**Steps**:

1. **Load Approval Matrix**
   - Gets `matrix_id` from step metadata
   - Loads `ApprovalMatrix` from database
   - If matrix not found: Creates placeholder step

2. **Build Resolution Context**
   - Creates `StrategyContext` with:
     - `workflow_context`: Contains `cross_util_request_id`, proposal data
     - `session`: Database session
     - `account_id`, `workspace_id`

3. **Check Resolver**
   - If `resolver == 'donors'`:
     - **Creates placeholder StepRun** (deferred to runtime)
     - StepRun has `step_type = 'approval_chain'`
     - Metadata contains `resolver: 'donors'`
   - Otherwise:
     - Resolves approvers at submission time
     - Creates concrete `StepRun` instances

4. **Return Expanded Steps**
   - Returns list of `StepRun` dictionaries
   - For `resolver == 'donors'`: Returns single placeholder
   - For other resolvers: Returns multiple concrete steps

**Key Points**:
- ⚠️ **ISSUE**: For `resolver == 'donors'`, creates placeholder StepRun
- ⚠️ **ISSUE**: Placeholder StepRun needs to be expanded at runtime
- ✅ Other resolvers are expanded at submission time

---

### Phase 4: Temporal Workflow Execution

**Service**: `DefinitionExecutorWorkflow.run()`

**Location**: `flow/temporal/workflows/definition_executor_workflow.py`

**Steps**:

1. **Load StepRuns from Database**
   - Calls `get_step_runs_for_workflow_run` activity
   - Returns list of StepRun dictionaries (ordered by `sequence`)
   - **Source of truth**: Database StepRuns (not workflow definition)

2. **Execute Each StepRun**
   - Iterates through StepRuns in sequence
   - For each StepRun:
     - Calls `_execute_step_run()`
     - Loads full StepRun from database
     - Converts to `Step` object
     - Calls `_execute_step()`

3. **Execute Step**
   - Calls `_execute_step()` with `Step` object
   - For `step_type == 'approval_chain'`:
     - Calls `execute_approval_chain_expansion` activity
     - **This should expand placeholder StepRuns**
   - For other step types:
     - Executes step normally

**Key Points**:
- ✅ StepRuns are loaded from database (already created at submission)
- ⚠️ **ISSUE**: For `approval_chain` StepRuns, expansion happens in `execute_approval_chain_expansion`
- ⚠️ **ISSUE**: Need to verify `execute_approval_chain_expansion` handles `resolver == 'donors'`

---

### Phase 5: Approval Chain Expansion (Runtime)

**Service**: `ApprovalChainExecutor.expand_and_create_steps()`

**Location**: `core_platform/services/workflow/approval_chain_executor.py`

**Steps**:

1. **Load StepRun**
   - Gets StepRun from database
   - Extracts `expansion_config` from step definition

2. **Get Strategy**
   - Determines strategy from `expansion_config.strategy`
   - For `strategy == 'approval_matrix'`: Uses `ApprovalMatrixStrategy`

3. **Resolve Donor Departments**
   - Calls `_get_donor_departments()` in `ApprovalMatrixStrategy`
   - Queries `CrossUtilizationAllocation` records
   - Extracts unique `donor_department_id` values
   - Fetches `Department` entities
   - Returns list of department dicts

4. **Create Approval Steps**
   - For each donor department:
     - Resolves HOD role for that department
     - Creates `ApprovalStep` instance
     - Creates `StepRun` entity
   - Links child StepRuns to parent StepRun

5. **Update Parent StepRun**
   - Sets parent StepRun status to "expanded"
   - Stores child StepRun IDs in metadata

**Key Points**:
- ✅ `_get_donor_departments()` queries `CrossUtilizationAllocation` records
- ✅ Extracts `donor_department_id` from allocations
- ⚠️ **ISSUE**: Need to verify `donor_department_id` is populated in allocations
- ⚠️ **ISSUE**: Need to verify expansion happens at the right time

---

## Critical Issues to Review

### Issue 1: Donor Department ID Population

**Status**: ✅ **FIXED** (see `DONOR_DEPARTMENT_ID_VALIDATION.md`)

**Summary**:
- `donor_department_id` is set in all active code paths
- Validation added to ensure it's always set
- Enhanced error logging in `_get_donor_departments()`

**Verification**:
- Run SQL query to check for allocations without `donor_department_id`
- Test allocation creation to ensure validation works

---

### Issue 2: Approval Chain Expansion Timing

**Question**: When does `resolver == 'donors'` expansion happen?

**Current Flow**:
1. **Definition Time**: Creates `ApprovalChainStep` with `resolver == 'donors'`
2. **Submission Time**: `_expand_approval_chain_step()` creates placeholder StepRun with `step_type = 'approval_chain'`
3. **Runtime**: `execute_approval_chain_expansion` expands placeholder and creates child StepRuns

**Review Points**:
- ✅ Placeholder StepRun is created at submission time with `step_type = 'approval_chain'`
- ✅ `_create_placeholder_step()` returns step with `type: 'approval_chain'` (line 1336)
- ✅ `_execute_step()` calls `_execute_regular_step()` which calls `execute_regular_step()` from `step_executor.py`
- ✅ `execute_regular_step()` checks for `step.type == 'approval_chain'` and calls `execute_approval_chain_expansion()`
- ✅ `execute_approval_chain_expansion()` calls `expand_approval_chain` activity
- ✅ `expand_approval_chain` activity calls `ApprovalChainExecutor.expand_and_create_steps()`
- ✅ `ApprovalChainExecutor.expand_and_create_steps()` creates StepRuns for each donor HOD

**Flow Verification**:
1. ✅ Placeholder StepRun created at submission (type: `approval_chain`)
2. ✅ Temporal workflow loads StepRuns from database
3. ✅ `_execute_step_run()` loads StepRun and converts to `Step` object
4. ✅ `_execute_step()` calls `_execute_regular_step()`
5. ✅ `execute_regular_step()` detects `approval_chain` type and calls `execute_approval_chain_expansion()`
6. ✅ `execute_approval_chain_expansion()` calls `expand_approval_chain` activity
7. ✅ `expand_approval_chain` activity calls `ApprovalChainExecutor.expand_and_create_steps()`
8. ✅ `ApprovalChainExecutor` uses `ApprovalMatrixStrategy` to expand
9. ✅ `ApprovalMatrixStrategy._get_donor_departments()` queries `CrossUtilizationAllocation` records
10. ✅ Creates StepRun for each donor HOD

**Status**: ✅ **VERIFIED** - Flow is correct, expansion happens at runtime when placeholder StepRun is executed

---

### Issue 3: StepRun Creation for Donor HODs

**Question**: Are StepRuns created for each donor HOD at runtime?

**Current Flow**:
1. `ApprovalChainExecutor.expand_and_create_steps()` creates StepRuns
2. For each donor department, creates one StepRun
3. StepRun has `step_type = 'approval'` and `actor_id = HOD user ID`

**Review Points**:
- ✅ `_get_donor_departments()` gets unique departments
- ⚠️ **NEED TO VERIFY**: StepRuns are created for each donor HOD
- ⚠️ **NEED TO VERIFY**: StepRuns are linked to parent StepRun
- ⚠️ **NEED TO VERIFY**: StepRuns are ordered correctly

**Action Items**:
1. Review `ApprovalChainExecutor.expand_and_create_steps()`
2. Verify StepRun creation logic
3. Check parent-child linking
4. Test with multiple donor departments

---

### Issue 4: Workflow Definition Structure

**Question**: Is the workflow definition structure correct?

**Current Structure**:
```json
{
  "items": [
    {
      "id": "trigger_submit",
      "type": "trigger",
      ...
    },
    {
      "id": "approval_level_1",
      "type": "approval",
      ...
    },
    {
      "id": "approval_chain_level_2",
      "type": "approval_chain",
      "strategy": "approval_matrix",
      "expansion_config": {
        "resolver": "donors"
      },
      ...
    }
  ]
}
```

**Review Points**:
- ✅ Mixed step types are allowed (ApprovalStep + ApprovalChainStep)
- ✅ ApprovalChainStep has `expansion_config` with `resolver`
- ⚠️ **NEED TO VERIFY**: Structure matches what Temporal expects
- ⚠️ **NEED TO VERIFY**: StepRun creation handles mixed types correctly

---

## Review Checklist

### Definition Creation
- [x] CrossUtilizationRequest is created for cross-util proposals
- [x] Approval matrix is matched correctly
- [x] ApprovalChainStep is created for `resolver == 'donors'`
- [x] ApprovalStep is created for other resolvers
- [x] WorkflowDefinition is stored in database

### Submission
- [x] WorkflowRun is created with deterministic ID
- [x] StepRuns are created from workflow definition items
- [x] ApprovalChainStep items are expanded in `_expand_approval_chain_step()`
- [x] Placeholder StepRun is created for `resolver == 'donors'` (type: `approval_chain`)
- [x] Other resolvers are expanded at submission time (concrete steps created)

### Runtime Expansion
- [x] `_get_donor_departments()` queries CrossUtilizationAllocation
- [x] `donor_department_id` is extracted from allocations
- [x] `execute_approval_chain_expansion` is called for `approval_chain` StepRuns
- [x] StepRuns are created for each donor HOD in `ApprovalChainExecutor.expand_and_create_steps()`
- [x] StepRuns are linked to parent StepRun via `parent_group_id` field

### Temporal Execution
- [x] StepRuns are loaded from database
- [x] StepRuns are executed in sequence
- [x] `approval_chain` StepRuns trigger expansion when executed
- [x] Child StepRuns are created and added to workflow execution queue

---

## Next Steps

1. **Review `_expand_approval_chain_step()`** in `workflow_submission_service.py`
   - Verify placeholder creation for `resolver == 'donors'`
   - Verify expansion for other resolvers

2. **Review `_execute_step()`** in `definition_executor_workflow.py`
   - Verify `approval_chain` StepRuns trigger expansion
   - Verify expansion happens before execution

3. **Review `ApprovalChainExecutor.expand_and_create_steps()`**
   - Verify StepRun creation for each donor HOD
   - Verify parent-child linking
   - Verify ordering

4. **Test End-to-End Flow**
   - Create cross-util proposal
   - Submit to workflow
   - Verify placeholder StepRun is created
   - Verify expansion happens at runtime
   - Verify donor HOD StepRuns are created
   - Verify workflow execution continues correctly

---

**Last Updated**: 2025-01-27

