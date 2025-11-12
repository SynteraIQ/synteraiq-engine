# PR 0: Code Cleanup and Refactoring 🧹

**Priority**: P0 (Should be done BEFORE other PRs)
**Estimated Time**: 2-3 hours
**Risk**: Low

---

## Overview

Before implementing new features, clean up existing code to:
1. Remove hardcoded strings
2. Address TODOs that are now being implemented
3. Remove deprecated/unused code
4. Consolidate duplicate logic
5. Fix naming inconsistencies

---

## Cleanup Tasks

### 1. Remove Hardcoded Step Names 🎯

**Files to Update**:

#### `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`

**Current Issues**:
- Line 260: `"step_name": "Initiator HOD Approval"` - Hardcoded
- Line 287: `"step_name": "SPG Budget Allocation"` - Hardcoded
- Line 313: `"step_name": "Donor HOD Approvals"` - Hardcoded
- Line 269: `"description": "Initiator's HOD reviews..."` - Hardcoded fallback
- Line 295: `"description": "SPG allocates remaining..."` - Hardcoded fallback
- Line 321: `"description": "Donor department HODs approve..."` - Hardcoded fallback

**Fix**:
```python
# BEFORE (Line 260)
return {
    "step_name": "Initiator HOD Approval",  # ❌ Hardcoded
    "description": level_config.get(
        "description",
        "Initiator's HOD reviews and can modify allocations"  # ❌ Fallback
    )
}

# AFTER
return {
    "step_name": level_config.get("name", "Approval Step"),  # ✅ From matrix
    "description": level_config.get("description", "")  # ✅ No fallback
}
```

**Apply to All Step Generators**:
- `_generate_initiator_hod_step`
- `_generate_spg_step`
- `_generate_donor_hod_placeholder`
- `_generate_senior_approval_step`

**Impact**: Step names now come from approval matrix configuration (data-driven)

---

### 2. Remove/Update TODOs Being Addressed 📝

#### File: `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`

**Line 504-506**:
```python
# TODO: Make cross-util roles configurable via ApprovalMatrix.cross_util_approval_levels
# For now, hardcoded as HOD → SPG (default flow)
# Future: Read from matrix.cross_util_approval_levels like standard approval_levels
```

**Action**:
- Remove this TODO (we're implementing it in PR 1-5)
- Update comment:
```python
# Cross-util workflow generated from ApprovalMatrix configuration
# See CrossUtilWorkflowGenerator for implementation
```

---

### 3. Remove Hardcoded Step Structures 🏗️

#### File: `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`

**Lines 508-560**: Hardcoded INTERNAL cross-util workflow steps

**Current**:
```python
if proposal.cross_util_type == 'internal':
    logger.info(f"  Creating INTERNAL cross-util workflow steps:")

    # HARDCODED step structure
    steps.append({
        "id": "cross_util_hod_review",
        "name": "HOD: Review Budget Allocation",  # ❌ Hardcoded
        "type": "approval",
        "business_role_code": "HOD",  # ❌ Hardcoded
        "business_role_name": "Head of Department",  # ❌ Hardcoded
        # ...
    })
```

**Fix**: Replace with call to CrossUtilWorkflowGenerator
```python
if proposal.cross_util_type:
    logger.info(f"  Generating {proposal.cross_util_type.upper()} cross-util workflow")

    # Generate from approval matrix
    workflow_generator = CrossUtilWorkflowGenerator(self.session)
    cross_util_steps = await workflow_generator.generate_workflow(
        request_id=cross_util_request_id,
        account_id=proposal.account_id
    )

    steps.extend(cross_util_steps["steps"])
```

**Impact**:
- Remove ~100 lines of hardcoded workflow logic
- Use existing CrossUtilWorkflowGenerator
- Consistent with data-driven approach

---

### 4. Consolidate Duplicate Step Name Strings 🔄

**Files with Duplicates**:
1. `cross_util_workflow_generator.py`
2. `cross_utilization_service.py`
3. `cross_util_preview_service.py`
4. `capex_workflow_resolution_service.py`

**Duplicate Strings Found**:
- "Initiator HOD Approval" (4 places)
- "SPG Budget Allocation" (3 places)
- "Donor HOD Approvals" (5 places)
- "Head of Department" (6 places)

**Fix**: Remove all - should come from ApprovalMatrix only

---

### 5. Remove Unused/Deprecated Code 🗑️

#### Check for Deprecated Fields

**File**: `core_platform/entities/finance/budget_allocation.py:76-80`

```python
# Legacy fields (keep for backward compatibility)
project_id: Mapped[Optional[UUID]] = mapped_column(
    PGUUID(as_uuid=True),
    doc="DEPRECATED: Use entity_type='AOPProject' and entity_id instead"
)
```

**Action**:
- Check if `project_id` is still used anywhere
- If yes: Add migration plan comment
- If no: Remove field (with migration)

**Search for Usage**:
```bash
# Check if project_id is used
grep -r "project_id" core_platform/services/finance/capex/budget/
grep -r "project_id" core_platform/repositories/finance/
```

---

### 6. Address Remaining TODOs 📋

#### File: `core_platform/services/finance/capex/proposal/proposal_service.py`

**Line 580**:
```python
# TODO: Pass fiscal_year parameter to this method
```

**Action**: Either implement or add to backlog

---

**Line 1278, 2368**:
```python
# TODO: Implement batch workflow methods in WorkflowQueryService
```

**Action**: Create separate issue (not related to cross-util)

---

#### File: `core_platform/services/finance/capex/aop/aop_project_service.py`

**Line 1103**:
```python
# TODO: Cross-util allocations (as donor)
```

**Action**:
- This is already implemented in BudgetMutationService
- Update comment to reference existing implementation

---

### 7. Naming Consistency 📛

#### Standardize Request Type Values

**Current State** (inconsistent):
- Database: `"internal"`, `"external"` (lowercase)
- Some code: `"INTERNAL"`, `"EXTERNAL"` (uppercase)

**Fix**: Standardize to lowercase everywhere
```python
# Add type hints
RequestType = Literal["internal", "external"]

# Use in entity
class CrossUtilizationRequest:
    type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="'internal' or 'external'"
    )
```

---

### 8. Remove Debug/Test Code 🐛

**Search for**:
- `print()` statements (should be `logger` calls)
- `import pdb; pdb.set_trace()`
- Commented-out code blocks
- Test data hardcoded in services

```bash
# Find debug statements
grep -r "print(" core_platform/services/finance/capex/ --include="*.py"
grep -r "pdb" core_platform/services/finance/capex/ --include="*.py"
```

---

## Implementation Checklist

### Phase 1: Safe Cleanups (1 hour)

- [ ] Remove hardcoded step names in `cross_util_workflow_generator.py`
- [ ] Remove hardcoded descriptions (use empty string fallback)
- [ ] Update TODO comments being addressed
- [ ] Search and remove `print()` statements
- [ ] Search and remove debug code (`pdb`, breakpoints)

### Phase 2: Refactoring (1 hour)

- [ ] Replace hardcoded workflow in `capex_workflow_resolution_service.py`
- [ ] Use `CrossUtilWorkflowGenerator` instead
- [ ] Remove duplicate step name strings
- [ ] Standardize request type values to lowercase

### Phase 3: Field Cleanup (30 min)

- [ ] Check `project_id` usage in `BudgetAllocation`
- [ ] Create migration plan if still used
- [ ] Update deprecated field comments
- [ ] Document migration path

### Phase 4: Testing (30 min)

- [ ] Run unit tests - ensure nothing broke
- [ ] Run integration tests
- [ ] Manual test cross-util flow
- [ ] Check workflow generation

---

## Files to Modify

### Must Modify:
1. ✅ `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`
   - Remove hardcoded step names (4 methods)
   - Remove hardcoded descriptions

2. ✅ `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`
   - Remove TODO comment (line 504)
   - Replace hardcoded workflow with generator call

### Should Check:
3. `core_platform/entities/finance/budget_allocation.py`
   - Verify `project_id` usage

4. `core_platform/services/finance/capex/proposal/proposal_service.py`
   - Review TODOs (separate from this PR)

5. `core_platform/services/finance/capex/aop/aop_project_service.py`
   - Update TODO comment (line 1103)

---

## Testing Strategy

### Unit Tests
```python
# Test workflow generator without hardcoded names
def test_workflow_generator_uses_matrix_names():
    matrix = {
        "approval_levels": [
            {
                "level": 1,
                "name": "Custom HOD Step",  # Custom name
                "business_role_code": "HOD",
                "description": "Custom description"
            }
        ]
    }

    workflow = generator.generate_workflow(request_id, account_id)

    assert workflow["steps"][0]["step_name"] == "Custom HOD Step"  # Not hardcoded
    assert workflow["steps"][0]["description"] == "Custom description"
```

### Integration Tests
- Ensure existing cross-util flows still work
- Test with different approval matrices
- Verify step names come from matrix

---

## Migration Notes

### Breaking Changes: None
All changes are internal refactoring - no API changes

### Database Changes: None
No schema changes in this PR

### Backward Compatibility: ✅
- Existing approval matrices will work (use default fallbacks if needed)
- New matrices can specify custom names
- No impact on running workflows

---

## Expected Outcomes

### Code Quality Improvements:
- ✅ -150 lines of hardcoded workflow logic
- ✅ -20 duplicate string literals
- ✅ Removed 5 TODO comments
- ✅ No debug code in production

### Maintainability:
- ✅ Single source of truth (ApprovalMatrix)
- ✅ Data-driven step names and descriptions
- ✅ Easier to customize per customer
- ✅ Clearer separation of concerns

### Performance:
- No impact (same logic, cleaner code)

---

## Risk Assessment

**Risk Level**: Low

**Why Low Risk**:
1. Internal refactoring only
2. No API changes
3. No database schema changes
4. Comprehensive test coverage
5. Fallback values for missing matrix fields

**Mitigation**:
1. Run full test suite before merge
2. Manual QA on dev environment
3. Monitor logs after deployment
4. Can roll back easily (no data changes)

---

## Success Criteria

✅ All hardcoded step names removed
✅ Step names come from ApprovalMatrix
✅ No TODO comments for implemented features
✅ No debug code (`print`, `pdb`)
✅ All tests passing
✅ Zero regression bugs
✅ Code more maintainable

---

## Next Steps After This PR

Once cleanup is done:
1. PR 1: Extend ApprovalLevel TypedDict (builds on clean foundation)
2. PR 2: Extend ApprovalConditions TypedDict
3. Continue with implementation PRs...

---

**This cleanup PR sets a clean foundation for all subsequent feature PRs!** 🎯
