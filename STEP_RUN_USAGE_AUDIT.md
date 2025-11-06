# StepRun Usage Audit - Polymorphic Assignment Review

## 🎯 Goal

Find and update ALL places that access StepRun to use the new polymorphic assignment design.

**Key Changes:**
1. Use `step_run.get_config()` instead of direct JSON access
2. Use `isinstance(config.assignment, BusinessRoleAssignment)` instead of string matching
3. Access `config.assignment.role_code` instead of `step['assigned_to_business_role']`

---

## 📋 Files to Review

### Category 1: Core StepRun Access (CRITICAL!)

#### 1. ✅ `core_platform/entities/workflow/step_run.py`
**Status:** ✅ **UPDATED**
- Added `get_config()` method
- Centralized deserialization

---

#### 2. ✅ `core_platform/repositories/workflow/step_run.py`
**Status:** ✅ **ALREADY CLEAN**
- Just basic CRUD operations
- No direct context access
- ✅ No changes needed

---

#### 3. ✅ `flow/temporal/activities/workflow_persistence.py`
**Status:** ✅ **UPDATED**
- Uses `step_run.get_config()`
- Polymorphic `isinstance()` checks
- Type-safe assignment access

**Lines to check:**
- `record_step_started` - ✅ Updated
- `record_step_completed` - Need to check
- Other activities - Need to check

---

#### 4. 🔍 `core_platform/services/workflow/execution/step_orchestration_service.py`
**Status:** ⚠️ **NEEDS REVIEW**

**Current code:**
```python
# Line ~639: RBAC validation
metadata = step_run.context.get('metadata', {}) if step_run.context else {}
business_role_code = metadata.get('business_role_code')
```

**Should be:**
```python
# Use centralized deserialization
config = step_run.get_config()
if isinstance(config, ApprovalStepConfig):
    if isinstance(config.assignment, BusinessRoleAssignment):
        business_role_code = config.assignment.role_code
```

---

#### 5. 🔍 `core_platform/services/workflow/execution/query_service.py`
**Status:** ⚠️ **NEEDS REVIEW**

**Check for:**
- Direct context access
- assigned_to_type field access
- Should use `step_run.get_config()`

---

#### 6. 🔍 `core_platform/services/finance/capex/approval/approval_query_service.py`
**Status:** ⚠️ **NEEDS REVIEW**

**Check for:**
- StepRun usage in approval list
- Context access for approval details
- Should use `step_run.get_config()`

---

### Category 2: Workflow Activities (Check Each)

#### 7. 🔍 `flow/temporal/activities/workflow_tracking.py`
**Status:** ⚠️ **NEEDS REVIEW**

**Check for:**
- StepRun context access
- Assignment tracking

---

### Category 3: Services Using StepRun

#### 8. 🔍 `core_platform/services/workflow/assignment_resolver.py`
**Status:** ⚠️ **NEEDS REVIEW**

**Likely needs:**
- Use polymorphic assignment
- Type-safe resolution

---

#### 9. 🔍 `core_platform/services/workflow/execution/step_transition_service.py`
**Status:** ⚠️ **NEEDS REVIEW**

**Check for:**
- Status transition logic
- Context access

---

### Category 4: Flow Executor

#### 10. 🔍 `flow/core/executor.py`
**Status:** ⚠️ **NEEDS REVIEW**

**Check for:**
- StepRun usage in flow execution
- Might be legacy code

---

#### 11. 🔍 `flow/rules/engine.py`
**Status:** ⚠️ **NEEDS REVIEW**

**Check for:**
- Rule evaluation using StepRun

---

### Category 5: Scripts & Docs

#### 12. ℹ️ `scripts/check_latest_proposal.py`
**Status:** ℹ️ **DOCUMENTATION/TESTING ONLY**
- Script for debugging
- Update if used for testing

---

#### 13. ℹ️ `docs/architecture/WORKFLOW_DATA_ARCHITECTURE.md`
**Status:** ℹ️ **DOCUMENTATION ONLY**
- Update documentation with new design

---

### Category 6: Init Files (Auto-Export)

#### 14-18. ℹ️ Various `__init__.py` files
**Status:** ℹ️ **AUTO-IMPORT ONLY**
- Just exports
- No logic to update

---

## 🔍 Search Patterns to Find Issues

### Pattern 1: Direct Context Access
```bash
# Find: step_run.context['something']
grep -r "step_run\.context\[" core_platform/ flow/
grep -r "step\.context\[" core_platform/ flow/
```

### Pattern 2: Old Assignment Fields
```bash
# Find: assigned_to_type, assigned_to_business_role, etc.
grep -r "assigned_to_type" core_platform/ flow/
grep -r "assigned_to_business_role" core_platform/ flow/
grep -r "assigned_to_role" core_platform/ flow/
grep -r "assigned_to_dynamic" core_platform/ flow/
grep -r "assigned_to_users" core_platform/ flow/
```

### Pattern 3: Metadata Access
```bash
# Find: metadata.get('business_role_code')
grep -r "metadata.*business_role" core_platform/ flow/
grep -r "metadata.*approver_user" core_platform/ flow/
```

---

## ✅ Recommended Update Pattern

### Before (OLD - String Matching)
```python
# ❌ Direct JSON access, string matching
step_config = step_run.context.get('step_config', {})
assigned_to_type = step_config.get('assigned_to_type')

if assigned_to_type == 'business_role':
    role_code = step_config.get('assigned_to_business_role')
    role_id = step_config.get('metadata', {}).get('business_role_id')
```

### After (NEW - Type-Safe)
```python
# ✅ Centralized deserialization, polymorphic instanceof
from core_platform.entities.workflow.steps import ApprovalStepConfig, BusinessRoleAssignment

config = step_run.get_config()

if isinstance(config, ApprovalStepConfig):
    if isinstance(config.assignment, BusinessRoleAssignment):
        role_code = config.assignment.role_code  # Type-safe!
        role_id = config.assignment.role_id
        role_name = config.assignment.role_name
```

---

## 📊 Priority Review List

### P0: CRITICAL (Runtime Execution)
- [x] workflow_persistence.py - ✅ DONE
- [ ] step_orchestration_service.py - RBAC validation
- [ ] query_service.py - Workflow detail API
- [ ] approval_query_service.py - Approval list API

### P1: HIGH (User-Facing)
- [ ] assignment_resolver.py - User resolution service
- [ ] step_transition_service.py - Status transitions

### P2: MEDIUM (Support Functions)
- [ ] workflow_tracking.py - Tracking activities
- [ ] flow/core/executor.py - Flow execution (might be legacy)
- [ ] flow/rules/engine.py - Rules engine

### P3: LOW (Scripts/Docs)
- [ ] scripts/check_latest_proposal.py - Debug script
- [ ] docs/WORKFLOW_DATA_ARCHITECTURE.md - Documentation

---

## 🚀 Next Steps

**I'll review each P0 file and update them to use:**
1. ✅ `step_run.get_config()` for deserialization
2. ✅ `isinstance(config.assignment, BusinessRoleAssignment)` for type checking
3. ✅ `config.assignment.role_code` for field access

**Should I proceed with the P0 files review?** 🎯

