# Cross-Util Deferred Approval Matrix Resolution

**Date**: 2025-11-17
**Feature**: Placeholder Regular Approval Chain for Cross-Util Proposals

---

## Problem Statement

### The Issue

For cross-utilization proposals, we face a chicken-and-egg problem:

1. **At submission time**: We don't know the final proposal amount
   - The proposal might be ₹60L
   - But HOD hasn't allocated budget yet
   - Shortfall is unknown (could be 0, could be ₹20L)
   - **We can't determine which regular approval matrix to use** (depends on final amount)

2. **After budget assembly**: We know the final amount
   - HOD allocated ₹40L, shortfall is ₹20L
   - Donor HOD approved ₹20L
   - **Final proposal amount is now ₹60L** (known)
   - Now we can determine the correct regular approval matrix (e.g., >₹50L → CEO approval)

### Traditional Approach (Failed)

**Attempt**: Match regular approval matrix at submission time based on proposal.amount

**Problem**:
- Proposal amount might be outside all configured matrix ranges
- Example: Proposal is ₹5010L, but only have matrix for 0-5L
- Result: No regular matrix matched → workflow creation fails ❌

---

## Solution: Deferred Resolution with Placeholder

### Concept

Create a **placeholder** regular approval chain step at submission time, then resolve the actual approval matrix at runtime when the step activates (after cross-util budget assembly completes).

### How It Works

#### Phase 1: Workflow Definition Creation (Submission Time)

```python
# For cross-util proposals, ALWAYS create regular approval chain
if regular_matrix or needs_cross_util:
    regular_chain_step = ApprovalChainStep(
        id="regular_approval_chain",
        name="Proposal Approval Chain",
        type="approval_chain",
        strategy="approval_matrix",
        expansion_config={
            "deferred_resolution": not bool(regular_matrix)  # Flag for runtime resolution
        },
        metadata={
            "matrix_id": str(regular_matrix.id) if regular_matrix else None,
            "matrix_name": regular_matrix.name if regular_matrix else "To Be Determined",
            "deferred_resolution": not bool(regular_matrix)  # Will resolve at runtime
        }
    )
```

**Result**: Workflow always has 3 items for cross-util proposals:
1. Trigger
2. Cross-util approval chain
3. Regular approval chain (placeholder if matrix unknown)

#### Phase 2: Runtime Expansion (After Budget Assembly)

When the regular approval chain step activates:

```python
# In ApprovalMatrixStrategy.expand()
deferred_resolution = approval_chain_step.metadata.get("deferred_resolution", False)

if deferred_resolution:
    # Resolve matrix NOW based on current entity state
    logger.info("Deferred resolution - resolving matrix at runtime")

    attributes = extract_attributes(entity)  # Gets current amount, category, etc.
    approval_matrix = query_matrix(attributes)  # Matches based on CURRENT state

    # Now we have the correct matrix based on final amount!
    generate_approval_steps(approval_matrix)
```

---

## Implementation Details

### 1. Workflow Definition Creation

**File**: `capex_workflow_resolution_service.py` (Lines 241-266)

**Logic**:
```python
if needs_cross_util:
    # Match cross-util approval matrix for budget assembly
    cross_util_matrix = await self._match_approval_matrix(
        proposal,
        is_cross_util=True
    )

    # DO NOT match regular matrix for cross-util proposals
    # It will be resolved at runtime based on final amount
    regular_matrix = None
    logger.info("⏭️  SKIPPING regular matrix matching - will use deferred resolution")
```

**Key Points**:
- For cross-util: Always creates step with `regular_matrix=None`
- For regular proposals: Only creates step if regular_matrix matched
- Sets `deferred_resolution=True` when matrix_id is None

---

### 2. Runtime Matrix Resolution

**File**: `approval_matrix_strategy.py` (Lines 103-150)

**Logic**:
```python
matrix_id = approval_chain_step.metadata.get("matrix_id")
deferred_resolution = approval_chain_step.metadata.get("deferred_resolution", False)

if matrix_id and not deferred_resolution:
    # Use pre-selected matrix
    approval_matrix = get_by_id(matrix_id)
else:
    # Deferred resolution: query for matrix based on current entity state
    attributes = extract_attributes(entity)  # Gets CURRENT amount
    approval_matrix = query_matrix(attributes)  # Matches CURRENT state
```

**Key Points**:
- Checks `deferred_resolution` flag
- If True: Queries for matrix using current entity attributes
- Uses entity's category (e.g., "budgeted") as workflow_type
- Matches based on FINAL amount (after budget assembly)

---

## Examples

### Example 1: Cross-Util with Deferred Resolution

**Submission Time**:
```
Proposal: ₹5010L
Regular matrices available: 0-5L only
Result: regular_matrix = None (amount out of range)

Creating workflow:
  - Trigger step
  - Cross-util approval chain (matrix_id: <cross-util-matrix-id>)
  - Regular approval chain (matrix_id: None, deferred_resolution: True)  ← PLACEHOLDER

Workflow items: 3 ✅
```

**Runtime (After Budget Assembly)**:
```
Entity amount updated (by budget assembly): ₹60L (HOD allocated ₹40L + Donor ₹20L)

Regular approval chain activates:
  - deferred_resolution=True detected
  - Query matrix with: {amount: 60, is_budgeted: True, workflow_type: "budgeted"}
  - Matches: "Budgeted Large 50-100L" matrix
  - Generates steps: GM → VP → CEO

Approval steps created: 3 ✅
```

---

### Example 2: Cross-Util with Pre-Selected Matrix

**Submission Time**:
```
Proposal: ₹30L
Regular matrices: 0-5L, 5-50L, 50-100L
Result: regular_matrix = "5-50L" (matched!)

Creating workflow:
  - Trigger step
  - Cross-util approval chain (matrix_id: <cross-util-matrix-id>)
  - Regular approval chain (matrix_id: <5-50L-matrix-id>, deferred_resolution: False)

Workflow items: 3 ✅
```

**Runtime**:
```
Regular approval chain activates:
  - matrix_id exists and deferred_resolution=False
  - Load pre-selected matrix by ID
  - Generates steps: GM → VP

Approval steps created: 2 ✅
```

---

### Example 3: Regular Proposal (No Cross-Util)

**Submission Time**:
```
Proposal: ₹30L (no cross-util)
Regular matrices: 0-5L, 5-50L
Result: regular_matrix = "5-50L" (matched!)

Creating workflow:
  - Trigger step
  - Regular approval chain (matrix_id: <5-50L-matrix-id>)

Workflow items: 2 ✅

NOTE: If regular_matrix is None for regular proposal, workflow creation FAILS
(This is correct - regular proposals MUST have a matching matrix)
```

---

## Benefits

### 1. Always Creates 3-Step Workflow for Cross-Util
- ✅ Predictable structure
- ✅ UI can show all steps upfront
- ✅ No confusion about "missing" steps

### 2. Handles Unknown Final Amounts
- ✅ Works even when submission amount doesn't match any matrix
- ✅ Defers matrix selection until budget assembly completes
- ✅ Uses ACTUAL final amount for matrix matching

### 3. Optimizes When Possible
- ✅ Pre-selects matrix if it can be determined at submission
- ✅ Only defers when necessary
- ✅ No unnecessary runtime queries

### 4. Backward Compatible
- ✅ Regular proposals work as before (no deferred resolution)
- ✅ Existing workflows continue to function
- ✅ No breaking changes

---

## Edge Cases

### Case 1: No Matrix Matches at Runtime

**Scenario**: Even at runtime, no regular matrix matches the final amount

**Behavior**:
```python
if not approval_matrix:
    logger.warning("No approval matrix matched")
    return []  # Empty approval steps
```

**Result**: Regular approval chain has 0 steps → workflow continues without regular approvals

**Mitigation**: Ensure you have "catch-all" regular matrices with wide ranges or no upper limit

---

### Case 2: Budget Assembly Fails

**Scenario**: Cross-util budget assembly fails (rejected by SPG or Donor HOD)

**Behavior**: Regular approval chain never activates (workflow stops at cross-util rejection)

**Result**: Proposal rejected before reaching regular approvals ✅ Correct!

---

### Case 3: Amount Changes During Workflow

**Scenario**: Amount is modified after submission but before regular approval chain activates

**Behavior**: Deferred resolution uses CURRENT entity.amount at expansion time

**Result**: Approval matrix matched based on latest amount ✅ Flexible!

---

## Configuration Requirements

### Approval Matrices Needed

**For Cross-Util**:
1. One cross-util matrix (no amount ranges):
   ```json
   {
     "workflow_type": "cross_utilization",
     "is_budgeted": true
   }
   ```

**For Regular Approvals**:
Multiple matrices covering different amount ranges:
```json
[
  {"amount_min": 0, "amount_max": 5, "is_budgeted": true},      // 0-5L
  {"amount_min": 5, "amount_max": 50, "is_budgeted": true},     // 5-50L
  {"amount_min": 50, "amount_max": 100, "is_budgeted": true},   // 50-100L
  {"amount_min": 100, "is_budgeted": true}                      // >100L (no max)
]
```

**Best Practice**: Create a catch-all matrix with no `amount_max` to handle all amounts above a threshold

---

## Logging

### Workflow Definition Creation

```
🔧 Creating Regular Approval Chain PLACEHOLDER (matrix will be resolved at runtime)...
   Reason: For cross-util proposals, final amount is unknown until budget assembly completes

✅ Step 3 added: Regular ApprovalChainStep
   - ID: regular_approval_chain
   - Matrix ID in metadata: None (deferred)
   - Deferred resolution: True
```

### Runtime Expansion

```
🔍 Deferred resolution - resolving matrix at runtime based on current entity state
   Reason: Matrix was not determinable at workflow definition time
   Using entity workflow_type for deferred resolution: budgeted

✅ Loaded matrix: Budgeted Large 50-100L (priority=50)
```

---

## Testing Checklist

### Test 1: Cross-Util with Deferred Resolution
- [ ] Create cross-util proposal with amount outside all regular matrix ranges
- [ ] Verify workflow has 3 items (including placeholder)
- [ ] Complete cross-util budget assembly
- [ ] Verify regular approval chain resolves correct matrix at runtime
- [ ] Verify approval steps are created based on final amount

### Test 2: Cross-Util with Pre-Selected Matrix
- [ ] Create cross-util proposal with amount inside a regular matrix range
- [ ] Verify workflow has 3 items with matrix_id populated
- [ ] Verify regular approval chain uses pre-selected matrix

### Test 3: Regular Proposal
- [ ] Create regular proposal (no cross-util)
- [ ] Verify workflow has 2 items
- [ ] Verify no deferred resolution flag

---

## Summary

**Problem**: Can't determine regular approval matrix for cross-util proposals at submission time

**Solution**: Create placeholder step with deferred resolution flag

**Result**:
- ✅ Always 3-step workflow for cross-util
- ✅ Matrix resolved at runtime based on final amount
- ✅ Works regardless of submission amount
- ✅ Optimizes when matrix is determinable upfront

**Key Innovation**: Decouples workflow structure (3 steps) from matrix selection (deferred to runtime)
