# StepRun Helper Methods - Usage Guide

## 🎯 Centralized Step Access

**All step data access goes through StepRun methods!**
**No more direct JSON field access!**

---

## 📋 Available Methods

### 1. `get_config()` - Type-Safe Deserialization

**Returns:** Typed Pydantic model (`ApprovalStepConfig`, `TriggerStepConfig`, etc.)

```python
config = step_run.get_config()

# Type-safe access with IDE autocomplete!
if isinstance(config, ApprovalStepConfig):
    print(config.level)                      # Approval level
    print(config.decision_type)              # any, all, majority
    print(config.allows_delegation)          # True/False

    # Polymorphic assignment access
    if isinstance(config.assignment, BusinessRoleAssignment):
        print(config.assignment.role_code)    # "CFO"
        print(config.assignment.role_id)      # UUID
        print(config.assignment.role_name)    # "Chief Financial Officer"
```

---

### 2. `get_assignment_type()` - Quick Type Check

**Returns:** String ('user', 'role', 'business_role', 'dynamic', 'none')

```python
assignment_type = step_run.get_assignment_type()

if assignment_type == 'business_role':
    # Resolve business role users
    ...
elif assignment_type == 'user':
    # Already resolved (static)
    ...
```

---

### 3. `get_assignment_info()` - Generic Dict

**Returns:** Dict with assignment details (type + relevant fields)

```python
info = step_run.get_assignment_info()

# For BUSINESS_ROLE:
# {
#   'type': 'business_role',
#   'role_code': 'CFO',
#   'role_id': 'uuid',
#   'role_name': 'Chief Financial Officer'
# }

# For USER:
# {
#   'type': 'user',
#   'users': ['uuid1', 'uuid2'],
#   'user_count': 2
# }

# Useful for logging
logger.info(f"Step assignment: {info}")
```

---

### 4. `get_resolved_users()` - Resolved User IDs

**Returns:** List of user ID strings

```python
users = step_run.get_resolved_users()
# ['user_id_1', 'user_id_2']

# Empty for runtime resolution types until resolution happens
# Populated for USER type (static assignment)
```

---

### 5. `is_assigned_to_user(user_id)` - RBAC Check

**Returns:** Boolean

```python
if step_run.is_assigned_to_user(current_user_id):
    # User can act on this step
    return "Allowed"
else:
    # User not assigned
    return "Not authorized"
```

---

### 6. `requires_runtime_resolution()` - Resolution Check

**Returns:** Boolean

```python
if step_run.requires_runtime_resolution():
    # Need to resolve users
    config = step_run.get_config()

    if isinstance(config.assignment, BusinessRoleAssignment):
        users = await resolve_business_role(...)
```

---

## 🔧 Usage Patterns by Scenario

### Scenario 1: Runtime User Resolution

**File:** `flow/temporal/activities/workflow_persistence.py`

```python
# OLD (MESSY) ❌
step_config = step_run.context['config']['data']
assigned_to_type = step_config['assigned_to_type']
if assigned_to_type == 'business_role':
    role_code = step_config['assigned_to_business_role']
    role_id = step_config['metadata']['business_role_id']

# NEW (CLEAN) ✅
config = step_run.get_config()

if step_run.requires_runtime_resolution():
    if isinstance(config, ApprovalStepConfig):
        if isinstance(config.assignment, BusinessRoleAssignment):
            # Type-safe access!
            approvers = await resolve_approvers(
                business_role_id=config.assignment.role_id,
                role_code=config.assignment.role_code
            )
```

---

### Scenario 2: RBAC Validation

**File:** `core_platform/services/workflow/execution/step_orchestration_service.py`

```python
# OLD (MESSY) ❌
metadata = step_run.context.get('metadata', {})
business_role_code = metadata.get('business_role_code')
assigned_users = metadata.get('approver_user_ids', [])

if assigned_users and user_id not in assigned_users:
    return False, "Not authorized"

# NEW (CLEAN) ✅
# Quick check
if not step_run.is_assigned_to_user(user_id):
    return False, "Not authorized"

# Detailed check
config = step_run.get_config()
if isinstance(config, ApprovalStepConfig):
    if isinstance(config.assignment, BusinessRoleAssignment):
        # Check if user has this business role
        has_role = await check_user_has_role(
            user_id=user_id,
            role_code=config.assignment.role_code
        )
```

---

### Scenario 3: API Response Mapping

**File:** `api_gateway/mappers/workflow/step_run_mapper.py`

```python
# OLD (MESSY) ❌
context = step_run.context or {}
step_config = context.get('step_config', {})
assigned_to_type = step_config.get('assigned_to_type')
business_role = step_config.get('assigned_to_business_role')

response = {
    'assignment_type': assigned_to_type,
    'business_role': business_role if assigned_to_type == 'business_role' else None
}

# NEW (CLEAN) ✅
config = step_run.get_config()
assignment_info = step_run.get_assignment_info()

response = {
    'id': str(step_run.id),
    'name': step_run.step_name,
    'status': step_run.status,
    'assigned_to': step_run.get_resolved_users(),
    'assignment': assignment_info,  # Clean dict with all details
}

# Type-specific details
if isinstance(config, ApprovalStepConfig):
    response['approval'] = {
        'level': config.level,
        'decision_type': config.decision_type,
        'allows_delegation': config.allows_delegation
    }
```

---

### Scenario 4: Approval List Query

**File:** `core_platform/services/finance/capex/approval/approval_query_service.py`

```python
# OLD (MESSY) ❌
for step_run in all_steps:
    context = step_run.context or {}
    metadata = context.get('metadata', {})
    level = metadata.get('level')
    business_role = metadata.get('business_role_code')

# NEW (CLEAN) ✅
for step_run in all_steps:
    # Type-safe access
    config = step_run.get_config()

    if isinstance(config, ApprovalStepConfig):
        approval_item = {
            'level': config.level,
            'assigned_to': step_run.get_resolved_users(),
            'assignment': step_run.get_assignment_info(),  # Generic dict
            'status': step_run.status
        }
```

---

### Scenario 5: Workflow Query Service

**File:** `core_platform/services/workflow/execution/query_service.py`

```python
# OLD (MESSY) ❌
steps_data = []
for step in step_runs:
    step_dict = {
        'id': str(step.id),
        'name': step.step_name,
        'status': step.status,
        'context': step.context  # ❌ Exposing raw context!
    }

# NEW (CLEAN) ✅
steps_data = []
for step in step_runs:
    config = step.get_config()

    step_dict = {
        'id': str(step.id),
        'name': step.step_name,
        'status': step.status,
        'assigned_to': step.get_resolved_users(),
        'assignment': step.get_assignment_info(),  # ✅ Clean dict

        # Type-specific fields
        'level': config.level if isinstance(config, ApprovalStepConfig) else None,
        'decision_type': config.decision_type if isinstance(config, ApprovalStepConfig) else None
    }
```

---

### Scenario 6: Assignment Resolution Service

**File:** `core_platform/services/workflow/assignment_resolver.py`

```python
# OLD (MESSY) ❌
def needs_resolution(step_run):
    context = step_run.context or {}
    assigned_to_type = context.get('step_config', {}).get('assigned_to_type')
    return assigned_to_type in ['business_role', 'role', 'dynamic']

# NEW (CLEAN) ✅
def needs_resolution(step_run):
    return step_run.requires_runtime_resolution()  # One line!

def resolve_assignment(step_run, session):
    config = step_run.get_config()

    if isinstance(config.assignment, BusinessRoleAssignment):
        return await resolve_business_role(
            role_id=config.assignment.role_id,
            role_code=config.assignment.role_code
        )
    elif isinstance(config.assignment, RoleAssignment):
        return await resolve_system_role(
            role_slug=config.assignment.role_slug
        )
    # etc...
```

---

## 📊 Migration Checklist

### P0: Critical (Runtime Execution)

- [x] ✅ `workflow_persistence.py` - Updated
- [ ] `step_orchestration_service.py` - RBAC validation
- [ ] `query_service.py` - Workflow detail API
- [ ] `approval_query_service.py` - Approval list API

### P1: High (User-Facing)

- [ ] `assignment_resolver.py` - User resolution
- [ ] `step_transition_service.py` - Status transitions

### P2: Medium (Support)

- [ ] `workflow_tracking.py` - Tracking
- [ ] Mappers - API responses

### P3: Low (Scripts/Docs)

- [ ] `scripts/check_latest_proposal.py`
- [ ] Update documentation

---

## 🎯 Standard Update Pattern

**For EVERY file that accesses StepRun:**

### Step 1: Find Direct Context Access
```bash
# Search for:
step_run.context['config']
step_run.context.get('config')
step.context['step_config']
```

### Step 2: Replace with Helper Methods
```python
# BEFORE:
config_dict = step_run.context['config']['data']
assigned_to_type = config_dict['assigned_to_type']

# AFTER:
config = step_run.get_config()
assigned_to_type = step_run.get_assignment_type()
```

### Step 3: Use Polymorphic Checks
```python
# BEFORE:
if assigned_to_type == 'business_role':
    role_code = config_dict['assigned_to_business_role']

# AFTER:
if isinstance(config.assignment, BusinessRoleAssignment):
    role_code = config.assignment.role_code
```

---

## ✅ Success Criteria

**A file is "updated" when:**
1. ✅ No direct `step_run.context['config']` access
2. ✅ No `step.context.get('step_config')` access
3. ✅ Uses `step_run.get_config()` for deserialization
4. ✅ Uses `isinstance()` for polymorphic checks
5. ✅ Uses `config.assignment.XXX` for type-safe access

---

## 🚀 Next: Review P0 Files

**Shall I review and update these critical files?**
1. `step_orchestration_service.py`
2. `query_service.py`
3. `approval_query_service.py`

These are user-facing APIs - critical for correct behavior!

