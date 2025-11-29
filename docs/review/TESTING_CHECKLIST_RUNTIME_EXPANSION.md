# Testing Checklist: Runtime Expansion of Approval Chains

## Test Scenario

**Goal**: Verify that donor HOD approval steps are created at runtime and executed correctly.

## Pre-Test Setup

1. ✅ Create a cross-utilization proposal
2. ✅ Ensure approval matrix has `resolver="donors"` configured
3. ✅ Ensure allocations are finalized (donor departments identified)
4. ✅ Start workflow execution

## Expected Flow

### Step 1: Workflow Starts
- [ ] Workflow loads initial StepRuns from database
- [ ] StepRuns list includes: `[trigger_step, approval_chain_placeholder, ...]`
- [ ] Approval chain placeholder has `step_type == "approval_chain"`

### Step 2: Expansion Happens
- [ ] Workflow executes approval_chain placeholder step
- [ ] `expand_approval_chain` activity is called
- [ ] Activity queries `CrossUtilizationAllocation` records
- [ ] Activity finds donor departments from allocations
- [ ] Activity creates child StepRuns (one per donor HOD)
- [ ] Each child StepRun has:
  - ✅ `parent_group_id` = placeholder step ID
  - ✅ `step_type` = "approval"
  - ✅ `status` = "pending"

### Step 3: Reload & Insert
- [ ] Workflow detects `step_type == "approval_chain"` after execution
- [ ] Workflow calls `get_step_runs_for_workflow_run` activity
- [ ] Activity returns updated StepRuns list including child StepRuns
- [ ] Workflow finds child StepRuns by `parent_group_id`
- [ ] Workflow inserts child StepRuns into execution queue
- [ ] Log shows: `"Found X child StepRun(s) created by expansion"`
- [ ] Log shows: `"Inserted X child StepRun(s) into execution queue"`

### Step 4: Execute Child StepRuns
- [ ] Workflow continues loop
- [ ] First child StepRun executes:
  - [ ] Sends notification to donor HOD
  - [ ] Waits for approval (blocks)
- [ ] After approval, second child StepRun executes:
  - [ ] Sends notification to second donor HOD
  - [ ] Waits for approval (blocks)
- [ ] Process repeats for all donor HODs

## Test Cases

### Test Case 1: Single Donor Department
- **Setup**: Proposal with allocations from 1 donor department
- **Expected**: 1 child StepRun created, 1 approval notification sent

### Test Case 2: Multiple Donor Departments
- **Setup**: Proposal with allocations from 3 donor departments
- **Expected**: 3 child StepRuns created, 3 approval notifications sent (sequentially)

### Test Case 3: No Donor Departments
- **Setup**: Proposal with no donor allocations
- **Expected**: No child StepRuns created, expansion returns skipped status

### Test Case 4: Expansion Idempotency
- **Setup**: Re-execute expansion activity with same context
- **Expected**: Returns existing child StepRuns (doesn't create duplicates)

## Logs to Check

1. **Expansion Activity**:
   ```
   expand_approval_chain - Starting expansion
   expand_approval_chain - Found X donor departments
   expand_approval_chain - Success (expanded_count=X)
   ```

2. **Workflow Executor**:
   ```
   🔄 Approval chain step executed - reloading StepRuns
   ✅ Found X child StepRun(s) created by expansion
   ✅ Inserted X child StepRun(s) into execution queue
   ```

3. **Child Step Execution**:
   ```
   🔍 Processing step_run: Donor HOD Approval (Department X)
   ➡️  Executing step: Donor HOD Approval (Department X)
   🔍 [APPROVAL-FLOW] Step X is approval type - waiting for decision
   ```

## Database Checks

1. **StepRuns Table**:
   ```sql
   SELECT step_definition_id, step_name, step_type, parent_group_id, status, sequence
   FROM step_runs
   WHERE workflow_run_id = '<workflow_run_id>'
   ORDER BY sequence;
   ```
   - [ ] Parent approval_chain placeholder exists
   - [ ] Child StepRuns have `parent_group_id` = placeholder step ID
   - [ ] Child StepRuns have correct `sequence` values
   - [ ] Child StepRuns have `status` = "pending" initially

2. **CrossUtilizationAllocation Table**:
   ```sql
   SELECT donor_department_id, allocated_amount
   FROM cross_utilization_allocations
   WHERE cross_utilization_request_id = '<request_id>';
   ```
   - [ ] All allocations have `donor_department_id` populated

## Common Issues to Watch For

1. ❌ **Child StepRuns not found**: Check `parent_group_id` matching
2. ❌ **Child StepRuns not inserted**: Check list modification logic
3. ❌ **Child StepRuns execute before insertion**: Check reload timing
4. ❌ **Duplicate child StepRuns**: Check idempotency logic
5. ❌ **Missing donor_department_id**: Check allocation creation logic

## Success Criteria

✅ Expansion creates correct number of child StepRuns
✅ Child StepRuns are inserted into execution queue
✅ Child StepRuns execute sequentially
✅ Each child StepRun sends notification and waits for approval
✅ Approvals are tracked correctly
✅ Workflow continues after all approvals

---

**Last Updated**: 2025-01-27

