# Cross-Utilization Workflow Review

**Date**: 2025-11-22  
**Status**: Under Review  
**Purpose**: Review cross-utilization workflow structure, expansion logic, and identify potential issues

---

## 📋 Workflow Structure for Cross-Util Proposals

### Step 1: Trigger Step (Auto-completed)
- **Type**: `trigger`
- **Name**: "Proposal Submitted"
- **ID**: `trigger_submit`
- **Assignment**: User who submitted the proposal
- **Status**: Auto-completed

### Step 2: Cross-Util Approval Chain (Budget Assembly)
- **Type**: `approval_chain`
- **Name**: "Cross-Util Budget Assembly ({cross_util_type})"
- **ID**: `cross_util_approval_chain`
- **Strategy**: `approval_matrix`
- **Matrix**: Cross-util approval matrix (matched by `workflow_type="cross_utilization"`)
- **Execution**: Sequential (HOD → SPG → Donor HODs)
- **Level**: 2
- **Sequence**: 2

**Expansion Logic**:
1. Load cross-util approval matrix from metadata
2. For each approval level:
   - **Requesting Department Resolver**: Creates HOD approval step for requesting department
   - **Donor Departments Resolver**: Creates parallel HOD approval steps for each donor department
   - **Account Resolver**: Creates SPG approval step (if configured)

**Example Expansion**:
```
cross_util_approval_chain (approval_chain)
  ├── requesting_dept_hod (approval) - Concrete step
  ├── donor_dept_hr_hod (approval) - Concrete step (if projects selected)
  ├── donor_dept_it_hod (approval) - Concrete step (if projects selected)
  └── spg_approval (approval) - Concrete step (if shortfall > 0)
```

### Step 3: Regular Approval Chain (Proposal Approval)
- **Type**: `approval_chain`
- **Name**: "Proposal Approval Chain"
- **ID**: `regular_approval_chain`
- **Strategy**: `approval_matrix`
- **Matrix**: Regular proposal approval matrix (may be deferred for cross-util)
- **Execution**: Sequential (GM → VP → CEO)
- **Level**: 3
- **Sequence**: 3

**For Cross-Util Proposals**:
- **Matrix**: May be `None` at submission (deferred resolution)
- **Reason**: Final amount is unknown until budget assembly completes
- **Deferred Resolution**: `metadata.deferred_resolution = true`
- **At Runtime**: Matrix will be resolved based on final amount

**For Regular Proposals**:
- **Matrix**: Pre-selected at submission
- **Expansion**: Fully expanded at submission time

**Example Expansion**:
```
regular_approval_chain (approval_chain)
  ├── gm_approval (approval) - Concrete step
  ├── vp_approval (approval) - Concrete step
  └── ceo_approval (approval) - Concrete step
```

---

## 🔍 Key Components

### 1. Approval Chain Expansion (`_expand_approval_chain_step`)

**Location**: `workflow_submission_service.py:665`

**Flow**:
1. Load approval matrix from metadata (`matrix_id`)
2. Build resolution context (account_id, workspace_id, proposal_id, department_id, amount, cross_util_type)
3. For each approval level:
   - Get resolver code (defaults to "account" if not configured)
   - Get business_role_code (required, raises error if missing)
   - Build level-specific context (adds department_id or department_ids)
   - Check if resolver can resolve (`resolver.can_resolve(level_context)`)
     - **If True**: Create concrete step(s) via `_create_concrete_steps_from_level`
     - **If False**: Create placeholder step via `_create_placeholder_step`
4. Enrich steps with cross-util metadata

**Key Validation**:
- ✅ `business_role_code` is required (raises `BusinessException` if missing)
- ✅ Resolver code defaults to "account" if not configured
- ⚠️ If matrix not found, creates placeholder (continues workflow)

### 2. Donor Department Resolution (`_get_donor_department_ids`)

**Location**: `workflow_submission_service.py:789`

**Flow**:
1. Get `cross_util_initiator_selections` from proposal (JSONB array)
2. Extract unique project IDs from selections
3. Query projects to get their department IDs
4. Return list of unique donor department UUIDs

**Key Points**:
- ✅ Works with `cross_util_initiator_selections` (selected during proposal creation)
- ✅ Returns empty list if no selections (donor HOD steps will be placeholders)
- ✅ Deduplicates departments (multiple projects from same department → one HOD approval)

### 3. Concrete Step Creation (`_create_concrete_steps_from_level`)

**Location**: `workflow_submission_service.py:835`

**Flow**:
1. Resolve approvers using resolver (`resolver.resolve(context)`)
2. Create `ApprovalStep` with `BusinessRoleAssignment`
3. Store resolved user IDs in metadata (for tracking)
4. Set step name (prefers business role name, then level config name, then fallback)
5. Handle special cases:
   - **Donor Departments Resolver**: Creates parallel steps (one per department)
   - **Regular Resolver**: Creates single step

**Key Points**:
- ✅ Always uses `BusinessRoleAssignment` (not `UserAssignment`)
- ✅ Stores resolved user IDs in `metadata.resolved_user_ids`
- ✅ Ensures step name is always a valid string

### 4. Placeholder Step Creation (`_create_placeholder_step`)

**Location**: `workflow_submission_service.py:930`

**Flow**:
1. Create `ApprovalChainStep` with placeholder metadata
2. Set step name (derives from approval_chain_item or level_config)
3. Store expansion context for runtime resolution

**Key Points**:
- ✅ Placeholder will be expanded at runtime (by Temporal workflow)
- ✅ Contains expansion context in metadata
- ✅ Step name is always set (never None)

---

## ⚠️ Potential Issues

### Issue 1: Regular Matrix May Be None for Cross-Util Proposals

**Location**: `capex_workflow_resolution_service.py:258-263`

**Problem**:
```python
# For cross-util proposals, regular matrix is NOT matched at submission
regular_matrix = None
logger.info(f"⏭️  SKIPPING regular matrix matching - will use deferred resolution")
```

**Impact**:
- Regular approval chain has `metadata.matrix_id = None`
- Expansion will fail when trying to load matrix: `approval_matrix = await matrix_repo.get_by_id(UUID(matrix_id))` (line 697)
- This will cause `ValueError: invalid UUID` or `None` check failure

**Current Handling**:
- Line 691-693: If `matrix_id` is missing, creates placeholder
- Line 698-700: If matrix not found, creates placeholder
- **BUT**: Line 697 will fail if `matrix_id` is `None` string (not missing key)

**Recommendation**:
```python
# In _expand_approval_chain_step, check if matrix_id is None or empty string
matrix_id = approval_chain_item.get('metadata', {}).get('matrix_id')
if not matrix_id or matrix_id == 'None':
    logger.warning(f"⚠️ No matrix_id in approval_chain metadata (deferred resolution) - creating placeholder")
    return [self._create_placeholder_step(approval_chain_item, "Matrix resolution deferred to runtime")]
```

### Issue 2: Deferred Resolution Not Handled at Runtime

**Problem**:
- Regular approval chain for cross-util proposals has `metadata.deferred_resolution = true`
- But the expansion logic doesn't check this flag before loading matrix
- At runtime, Temporal workflow should resolve matrix based on final amount, but expansion happens at submission time

**Current Flow**:
1. Submission time: Regular matrix is `None` → Creates placeholder
2. Runtime: Placeholder should be expanded, but expansion logic doesn't handle deferred resolution

**Recommendation**:
- Check `metadata.deferred_resolution` flag before loading matrix
- If deferred, skip expansion and let Temporal workflow handle it later
- OR: Store expansion context in metadata for runtime resolution

### Issue 3: Missing Cross-Util Request ID

**Location**: `capex_workflow_resolution_service.py:168-231`

**Problem**:
- Cross-util request is created ONLY if `needs_cross_util and budget_shortfall > 0`
- But `cross_util_request_id` is passed to workflow definition generation
- If shortfall is 0 but `is_cross_util = True`, request ID will be `None`

**Impact**:
- Workflow context may reference `cross_util_request_id` that doesn't exist
- Lifecycle handlers may fail when trying to access request

**Recommendation**:
- Validate that `cross_util_request_id` is set if `is_cross_util = True`
- OR: Make request creation conditional on actual shortfall vs. just `is_cross_util`

### Issue 4: Step Name May Be None

**Location**: `workflow_submission_service.py:930-970`

**Problem**:
- `_create_placeholder_step` derives name from `approval_chain_item` or `level_config`
- But if both are missing names, step name may be `None` or empty
- Database constraint requires `step_name` to be non-null

**Current Handling**:
- Line 956-958: Falls back to generic "Step N" if name is missing
- **BUT**: This may not always work if `level_config` is None

**Recommendation**:
- Always provide a fallback name: `step_name = level_config.get('name') or approval_chain_item.get('name') or f"Approval Step {level_idx + 1}"`

---

## ✅ Recommendations

### 1. Fix Matrix ID Handling for Deferred Resolution

```python
# In _expand_approval_chain_step
matrix_id = approval_chain_item.get('metadata', {}).get('matrix_id')
deferred_resolution = approval_chain_item.get('metadata', {}).get('deferred_resolution', False)

if deferred_resolution or not matrix_id or matrix_id == 'None':
    logger.info(f"⏸️  Matrix resolution deferred to runtime - creating placeholder")
    return [self._create_placeholder_step(approval_chain_item, "Matrix resolution deferred to runtime")]
```

### 2. Validate Cross-Util Request Creation

```python
# In resolve_workflow_for_proposal
if needs_cross_util:
    if budget_shortfall > 0:
        # Create or get existing request
        cross_util_request_id = ...
    else:
        logger.warning(f"Cross-util proposal has no budget shortfall - skipping request creation")
        # Optionally: Still create request for workflow tracking?
```

### 3. Always Set Step Name

```python
# In _create_placeholder_step
step_name = (
    level_config.get('name') if level_config else None
) or approval_chain_item.get('name') or f"Approval Step {level_idx + 1 if level_idx is not None else 'N'}"
```

### 4. Add Runtime Matrix Resolution

For cross-util proposals with deferred resolution:
- Store expansion context in metadata (amount, category, etc.)
- At runtime (after budget assembly), resolve matrix based on final amount
- Expand regular approval chain with resolved matrix

---

## 🔍 Testing Checklist

- [ ] Cross-util proposal with all context (projects selected) → Fully expanded
- [ ] Cross-util proposal without project selections → Placeholders for donor HODs
- [ ] Cross-util proposal with deferred regular matrix → Placeholder created correctly
- [ ] Regular proposal → Fully expanded (no placeholders)
- [ ] Cross-util request creation when shortfall = 0
- [ ] Step name is always set (never None)
- [ ] Matrix ID validation for deferred resolution

---

## 📝 Next Steps

1. **Fix Issue 1**: Add proper handling for deferred matrix resolution
2. **Fix Issue 2**: Implement runtime matrix resolution for cross-util proposals
3. **Fix Issue 3**: Validate cross-util request creation logic
4. **Fix Issue 4**: Ensure step names are always set
5. **Test**: Create test proposals for all scenarios
6. **Monitor**: Add logging for expansion failures

