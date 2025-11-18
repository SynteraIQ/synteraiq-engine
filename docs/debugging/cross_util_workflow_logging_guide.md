# Cross-Util Workflow Creation - Debugging Logging Guide

**Date**: 2025-11-17 (Updated: 2025-11-17 - Added Step Extraction Section)
**Purpose**: Guide to interpret logging output when creating cross-util workflows

---

## Update: ApprovalChain Preservation Fix

**Date**: 2025-11-17

✅ **Fixed**: ApprovalChain items are now properly preserved in workflow definitions

Previously, approval_chain items with empty `steps=[]` were being filtered out during step extraction. This has been fixed. You should now see:

```
📋 Preserved approval_chain item: Cross-Util Budget Assembly (will expand at runtime)
📋 Preserved approval_chain item: Proposal Approval Chain (will expand at runtime)
Extracted 3 steps from items
```

See `docs/fixes/approval_chain_preservation_fix_2025-11-17.md` for full details.

---

## Comprehensive Logging Added

We've added extensive logging throughout the workflow creation process to help debug issues. Here's what to look for:

---

## Section 1: Matrix Matching Phase

### For Cross-Util Proposals

When submitting a cross-util proposal, you should see:

```
🔍 CROSS-UTIL DETECTED - Matching TWO approval matrices...
   Proposal: <uuid> | Amount: 60.0 | Category: budgeted
   Cross-util type: internal | Shortfall: 20.0

✅ CROSS-UTIL matrix matched: Cross Util (id=<uuid>)
   Priority: 100 | Levels: 3

🔍 Now matching REGULAR approval matrix for final approvals...

✅ REGULAR matrix matched: CatchAll (id=<uuid>)
   Priority: 50 | Levels: 3

📊 MATRIX MATCHING SUMMARY:
   Cross-util matrix: ✅ Cross Util
   Regular matrix: ✅ CatchAll

🎯 Primary matrix for validation: Cross Util
```

### For Regular Proposals

```
🔍 REGULAR PROPOSAL - Matching single approval matrix...

✅ REGULAR matrix matched: CatchAll (id=<uuid>)
```

### Problem Indicators

❌ **If you see this:**
```
❌ NO CROSS-UTIL matrix matched! This will cause issues.
```
**Action**: Check that cross-util approval matrix exists with `workflow_type="cross_utilization"` in conditions

❌ **If you see this:**
```
⚠️ NO REGULAR matrix matched - workflow will only have cross-util steps
```
**Action**: Check that regular approval matrix exists with proper amount ranges

---

## Section 2: Workflow Definition Generation

### Building Approval Chains

```
🏗️ BUILDING APPROVAL CHAINS...
   needs_cross_util=True
   cross_util_matrix=✅ Cross Util
   regular_matrix=✅ CatchAll
```

### Cross-Util Chain Creation

```
🔧 Creating Cross-Util Approval Chain...
   Matrix: Cross Util (id=<uuid>)
   Approval levels: 3

✅ Step 2 added: Cross-Util ApprovalChainStep
   - ID: cross_util_approval_chain
   - Matrix ID in metadata: <uuid>
```

### Regular Chain Creation

```
🔧 Creating Regular Approval Chain...
   Matrix: CatchAll (id=<uuid>)
   Approval levels: 3

✅ Step 3 added: Regular ApprovalChainStep
   - ID: regular_approval_chain
   - Matrix ID in metadata: <uuid>
```

### Problem Indicators

❌ **If you see this:**
```
❌ PROBLEM: needs_cross_util=True but cross_util_matrix is None!
   This means cross-util matrix matching failed earlier.
```
**Action**: Go back to Section 1 logs - the cross-util matrix matching failed

❌ **If you see this:**
```
⚠️ SKIPPING Regular Approval Chain - regular_matrix is None!
```
**Action**: Regular matrix was not matched. Check matrix configuration for amount ranges.

---

## Section 3: Workflow Definition Summary

### Expected Output for Cross-Util Proposals (3 items)

```
================================================================================
📋 WORKFLOW DEFINITION SUMMARY
================================================================================
Total workflow items: 3
Needs cross-util: True

  [1] TRIGGER: Proposal Submitted
      ID: trigger_submit

  [2] APPROVAL_CHAIN: Cross-Util Budget Assembly (internal)
      ID: cross_util_approval_chain
      Matrix ID: <cross-util-matrix-uuid>
      Matrix Name: Cross Util
      Phase: budget_assembly

  [3] APPROVAL_CHAIN: Proposal Approval Chain
      ID: regular_approval_chain
      Matrix ID: <regular-matrix-uuid>
      Matrix Name: CatchAll
      Phase: proposal_approval

Matrix Usage:
  Cross-util matrix: Cross Util
  Regular matrix: CatchAll
================================================================================
```

### Expected Output for Regular Proposals (2 items)

```
================================================================================
📋 WORKFLOW DEFINITION SUMMARY
================================================================================
Total workflow items: 2
Needs cross-util: False

  [1] TRIGGER: Proposal Submitted
      ID: trigger_submit

  [2] APPROVAL_CHAIN: Proposal Approval Chain
      ID: regular_approval_chain
      Matrix ID: <regular-matrix-uuid>
      Matrix Name: CatchAll
      Phase: N/A

Matrix Usage:
  Cross-util matrix: ❌ None
  Regular matrix: CatchAll
================================================================================
```

### Problem Indicators

❌ **If total_workflow_items != 3 for cross-util proposals:**

**Possible Values & Meanings:**

- `Total workflow items: 1` → Only trigger created, no approval chains
  - **Cause**: Both matrix matching failed
  - **Action**: Check approval matrix configuration

- `Total workflow items: 2` → Trigger + one approval chain
  - **Cause**: One matrix matched, one didn't
  - **Action**: Look earlier in logs to see which matrix failed to match

---

## Section 4: Step Extraction and StepRun Creation

### Expected Output (After Fix - 2025-11-17)

When creating workflow run, you should see:

```
📋 [STEP 4/5] Creating workflow step runs...
Processing workflow steps...
   📋 Preserved approval_chain item: Cross-Util Budget Assembly (will expand at runtime)
   📋 Preserved approval_chain item: Proposal Approval Chain (will expand at runtime)
  Extracted 3 steps from items
  Creating 3 StepRun entities...
✅ Created 3 step runs for workflow execution
```

### Problem Indicators

❌ **If you see this:**
```
Extracted 1 steps from items
Creating 1 StepRun entities...
```

**Diagnosis**:
- Only trigger step was extracted
- Approval_chain items were filtered out
- **Fix**: Ensure you have the latest code with approval_chain preservation fix (2025-11-17)
- See `docs/fixes/approval_chain_preservation_fix_2025-11-17.md`

❌ **If you don't see "Preserved approval_chain item" messages:**

**Diagnosis**:
- The step extraction logic is not detecting approval_chain items
- Check that workflow definition items have `type='approval_chain'`
- Verify code at `workflow_submission_service.py` lines 652-666

### What Gets Created at Submission

**For Cross-Util Proposals** (3 StepRuns):
```
StepRun 1: Trigger (type=trigger, status=completed)
StepRun 2: Cross-Util Budget Assembly (type=approval_chain, status=pending)
StepRun 3: Proposal Approval Chain (type=approval_chain, status=pending)
```

**For Regular Proposals** (2 StepRuns):
```
StepRun 1: Trigger (type=trigger, status=completed)
StepRun 2: Proposal Approval Chain (type=approval_chain, status=pending)
```

**Important Notes**:
- ✅ Approval_chain StepRuns are created at submission but NOT expanded yet
- ✅ They have `steps=[]` in the definition (empty by design)
- ✅ Expansion happens later when Temporal workflow executes them
- ✅ After expansion, child StepRuns will be created with `parent_group_id` pointing to the approval_chain

---

## Section 5: Runtime Expansion Logging

### Pre-Selected Matrix Loading

When the workflow executes, you should see:

```
🎯 Using pre-selected approval matrix from workflow definition: matrix_id=<uuid>

✅ Loaded pre-selected matrix: Cross Util (priority=100)
```

### Legacy Dynamic Matching (Fallback)

If matrix_id is missing from metadata (shouldn't happen with our fix):

```
🔍 No pre-selected matrix_id - falling back to dynamic matching

⚠️ No approval matrix matched for entity <uuid>
```

---

## Troubleshooting Guide

### Issue 1: Only 1 Workflow Item Created

**Symptoms:**
```
Total workflow items: 1
```

**Diagnosis Steps:**
1. Check Section 1 logs - were ANY matrices matched?
2. Verify approval matrices exist in database:
   ```sql
   SELECT id, name, conditions, is_active
   FROM approval_matrices
   WHERE account_id = '<account-id>' AND deleted_at IS NULL;
   ```

---

### Issue 2: Only 2 Workflow Items for Cross-Util

**Symptoms:**
```
Total workflow items: 2
Needs cross-util: True
```

**Diagnosis Steps:**
1. Check which matrix failed to match in Section 1 logs
2. If cross-util matrix matched but regular didn't:
   - Check regular matrix has proper amount range (`amount_min`, `amount_max`)
   - Verify proposal amount falls within some regular matrix's range
   - Check regular matrix is active and not deleted
3. If regular matrix matched but cross-util didn't:
   - Check cross-util matrix has `"workflow_type": "cross_utilization"` in conditions
   - Verify cross-util matrix is active

---

### Issue 3: Both Matrices Matched But Only One Chain Created

**Symptoms:**
```
📊 MATRIX MATCHING SUMMARY:
   Cross-util matrix: ✅ Cross Util
   Regular matrix: ✅ CatchAll

...but later...

Total workflow items: 2  (should be 3!)
```

**Diagnosis Steps:**
1. Check Section 2 logs for SKIPPING warnings
2. Look for error messages between "BUILDING APPROVAL CHAINS" and "WORKFLOW DEFINITION SUMMARY"
3. Check if exception was raised during chain creation

---

### Issue 4: Matrices Passed to _generate_workflow_definition are None

**Symptoms:**
```
🏗️ BUILDING APPROVAL CHAINS...
   needs_cross_util=True
   cross_util_matrix=❌ None
   regular_matrix=❌ None
```

**Diagnosis Steps:**
1. This means the parameters passed to `_generate_workflow_definition()` are None
2. Check the code at lines 310-319 in `capex_workflow_resolution_service.py`
3. Verify that `cross_util_matrix` and `regular_matrix` variables are being passed correctly
4. Add logging right before the method call to see their values

---

### Issue 5: Only 1 StepRun Created (After 2025-11-17 Fix)

**Symptoms:**
```
Total workflow items: 3
...
Extracted 1 steps from items  ← Only 1 extracted!
Creating 1 StepRun entities...
```

**Diagnosis Steps:**
1. Workflow definition is correct (3 items) but step extraction is failing
2. Check that you have the latest code with approval_chain preservation fix
3. Verify workflow_submission_service.py lines 652-666 have the fix
4. Look for "Preserved approval_chain item" messages in logs
5. If not present, the fix hasn't been applied correctly

**Fix:**
```python
# Should see this in workflow_submission_service.py (lines 653-658)
if item.get('type') == 'approval_chain':
    # Preserve approval_chain items as-is for Temporal to expand at runtime
    workflow_steps.append(item)
    logger.info(f"   📋 Preserved approval_chain item: {item.get('name')} (will expand at runtime)")
```

**Verification:**
```bash
# Check the code is updated
grep -A 3 "approval_chain" core_platform/services/finance/capex/workflow/workflow_submission_service.py

# Should output the preservation logic
```

---

## Verification Checklist

After creating a cross-util proposal, verify:

### ✅ Phase 1: Matrix Matching
- [ ] Sees "CROSS-UTIL DETECTED" message
- [ ] Cross-util matrix matched successfully
- [ ] Regular matrix matched successfully
- [ ] Matrix matching summary shows both as ✅

### ✅ Phase 2: Chain Creation
- [ ] Sees "BUILDING APPROVAL CHAINS" message
- [ ] Cross-util chain created (Step 2)
- [ ] Regular chain created (Step 3)
- [ ] No SKIPPING warnings

### ✅ Phase 3: Summary
- [ ] Total workflow items: 3
- [ ] Item [1]: TriggerStep
- [ ] Item [2]: Cross-util ApprovalChainStep with matrix_id
- [ ] Item [3]: Regular ApprovalChainStep with matrix_id
- [ ] Matrix Usage shows both matrices

### ✅ Phase 4: Step Extraction and StepRun Creation (NEW - 2025-11-17)
- [ ] Sees "Processing workflow steps..." message
- [ ] Sees "Preserved approval_chain item: Cross-Util Budget Assembly"
- [ ] Sees "Preserved approval_chain item: Proposal Approval Chain"
- [ ] "Extracted 3 steps from items" (not 1!)
- [ ] "Creating 3 StepRun entities" (not 1!)
- [ ] "Created 3 step runs for workflow execution"

### ✅ Phase 5: Runtime Expansion
- [ ] Cross-util chain uses pre-selected matrix
- [ ] Regular chain uses pre-selected matrix
- [ ] Both chains expand into individual approval steps

---

## Common Error Patterns

### Pattern 1: Workflow Type Mismatch

**Logs:**
```
❌ workflow_type: budgeted != cross_utilization
```

**Meaning**: At runtime, the system is trying to match with wrong workflow_type

**Fix**: Our code now uses pre-selected matrix_id, so this shouldn't happen anymore. If you see it, check that `approval_matrix_strategy.py` was updated correctly (lines 103-137).

---

### Pattern 2: Amount Out of Range

**Logs:**
```
❌ amount: 60.0 not in range [5.0, 10.0]
```

**Meaning**: Proposal amount doesn't fall within any regular matrix's amount range

**Fix**: Create or update regular approval matrix with appropriate amount range for this proposal

---

### Pattern 3: No Matrices Found

**Logs:**
```
❌ NO APPROVAL MATRIX MATCHED
No approval matrix configured for proposals with amount ₹60.00...
```

**Meaning**: No approval matrices exist that match the proposal

**Fix**: Create required approval matrices in the system

---

## Quick Reference: Log Symbols

| Symbol | Meaning |
|--------|---------|
| 🔍 | Searching/querying operation |
| ✅ | Success/item added |
| ❌ | Failure/error condition |
| ⚠️ | Warning/potential issue |
| 🔧 | Creating/building something |
| 🏗️ | Construction phase starting |
| 📋 | Summary/overview |
| 📊 | Data/statistics |
| 🎯 | Using specific item |

---

## Log File Locations

- **API Gateway logs**: Check backend service logs
- **Temporal Worker logs**: Check temporal worker output
- **Database queries**: Enable SQL logging if needed

---

## Next Steps After Reviewing Logs

1. **If all ✅ checkmarks are present**: Workflow should work correctly
2. **If any ❌ appears**: Follow troubleshooting guide for that section
3. **If unclear**: Copy the full log output and analyze step by step

---

**Remember**: The logs are designed to be self-explanatory. Follow them in sequence from top to bottom to understand exactly what happened during workflow creation.
