# Centralized Step Config Deserialization

## 🎯 Your Key Insight

**"Having a centralized way to get the resolved ApprovalStepConfig will ensure we don't deal with individual JSON fields"**

**Absolutely right!** ✅

---

## 📊 Current Problem (Messy)

### Scenario: Runtime Resolution

```python
# workflow_persistence.py

# ❌ MESSY: Direct JSON access
step_config_dict = step_run.context['config']['data']
assignment = step_config_dict['assignment']
assignment_type = assignment['type']

if assignment_type == 'business_role':
    role_code = assignment['role_code']
    role_id = assignment['role_id']
    # ... lots of string key lookups!
```

**Issues:**
- ❌ No type safety
- ❌ Typo-prone (string keys)
- ❌ Repeated everywhere
- ❌ Hard to maintain

---

## ✅ Proposed Solution: Centralized Deserialization

### Approach 1: StepRun Method (Recommended!)

```python
# core_platform/entities/workflow/step_run.py

from core_platform.entities.workflow.steps import parse_step_config
from typing import Union

class StepRun:
    # ... existing fields ...
    
    def get_config(self) -> Union[ApprovalStepConfig, TriggerStepConfig, AutomationStepConfig]:
        """
        Deserialize step config from context to typed Pydantic model.
        
        Returns:
            Typed step config (ApprovalStepConfig, TriggerStepConfig, etc.)
            
        Raises:
            ValueError: If config is missing or invalid
        
        Example:
            step_run = await repo.get_by_id(step_id)
            config = step_run.get_config()  # ✅ Returns ApprovalStepConfig!
            
            # Type-safe access!
            if isinstance(config, ApprovalStepConfig):
                print(config.assignment.role_code)  # IDE autocomplete works!
                print(config.level)
                print(config.decision_type)
        """
        if not self.context or 'config' not in self.context:
            raise ValueError(f"Step run {self.id} has no config in context")
        
        config_wrapper = self.context['config']
        
        # Support both formats:
        # NEW: {'type': 'approval', 'data': {...}}
        # OLD: Just the dict itself
        if isinstance(config_wrapper, dict) and 'type' in config_wrapper and 'data' in config_wrapper:
            # New format
            return parse_step_config(config_wrapper)
        else:
            # Old format or direct dict - try to parse
            return parse_step_config(config_wrapper)
    
    def get_assignment_type(self) -> str:
        """
        Get assignment type without full deserialization (fast).
        
        Returns:
            Assignment type: 'user', 'role', 'business_role', 'dynamic', 'none'
        """
        config = self.get_config()
        return config.assignment.type
    
    def is_runtime_resolution(self) -> bool:
        """
        Check if this step requires runtime user resolution.
        
        Returns:
            True if BUSINESS_ROLE, ROLE, or DYNAMIC assignment
        """
        config = self.get_config()
        return config.is_runtime_resolution
```

---

### Approach 2: Repository Helper (Alternative)

```python
# core_platform/repositories/workflow/step_run.py

from core_platform.entities.workflow.steps import parse_step_config, ApprovalStepConfig

class StepRunRepository:
    # ... existing methods ...
    
    async def get_with_config(
        self,
        step_run_id: UUID
    ) -> tuple[StepRun, Union[ApprovalStepConfig, TriggerStepConfig]]:
        """
        Get step_run and its deserialized config.
        
        Returns:
            (step_run entity, typed step config)
            
        Example:
            step_run, config = await repo.get_with_config(step_id)
            
            if isinstance(config, ApprovalStepConfig):
                print(config.assignment.role_code)
        """
        step_run = await self.get_by_id(step_run_id)
        if not step_run:
            raise ValueError(f"Step run {step_run_id} not found")
        
        config = step_run.get_config()  # Uses method from Approach 1
        return step_run, config
```

---

## 🎯 Recommended: Approach 1 (Entity Method)

**Add `get_config()` method directly to `StepRun` entity!**

**Why?**
- ✅ Centralized (one place)
- ✅ Always available (call anywhere)
- ✅ Type-safe (returns Pydantic models)
- ✅ Clean API (`step_run.get_config()`)

---

## 🔧 Usage Examples

### Example 1: Runtime Resolution

```python
# flow/temporal/activities/workflow_persistence.py

from core_platform.entities.workflow.steps import ApprovalStepConfig, BusinessRoleAssignment

# Get step_run
step_run = await step_run_repo.get_by_id(step_id)

# ✅ Deserialize to typed model
config = step_run.get_config()

# ✅ Type-safe access!
if isinstance(config, ApprovalStepConfig):
    # Check assignment type
    if isinstance(config.assignment, BusinessRoleAssignment):
        # Resolve users for business role
        approvers = await resolve_approvers(
            business_role_id=config.assignment.role_id,
            business_role_code=config.assignment.role_code,
            account_id=...
        )
        
        # Update step_run
        step_run.assigned_to = [user.id for user in approvers]
        
        logger.info(
            f"✅ Resolved {len(approvers)} users for "
            f"{config.assignment.role_name}"
        )
```

---

### Example 2: Mappers (API Response)

```python
# api_gateway/mappers/workflow/step_run_mapper.py

from core_platform.entities.workflow.steps import ApprovalStepConfig, BusinessRoleAssignment

class StepRunMapper:
    @staticmethod
    def to_response(step_run: StepRun) -> dict:
        # ✅ Centralized deserialization
        config = step_run.get_config()
        
        response = {
            'id': str(step_run.id),
            'name': step_run.step_name,
            'type': step_run.step_type,
            'status': step_run.status,
        }
        
        # ✅ Type-safe polymorphic handling
        if isinstance(config, ApprovalStepConfig):
            response['approval'] = {
                'level': config.level,
                'decision_type': config.decision_type,
                'allows_delegation': config.allows_delegation,
            }
            
            # ✅ Type-safe assignment info
            if isinstance(config.assignment, BusinessRoleAssignment):
                response['assignment'] = {
                    'type': 'business_role',
                    'role_code': config.assignment.role_code,
                    'role_name': config.assignment.role_name
                }
            elif isinstance(config.assignment, UserAssignment):
                response['assignment'] = {
                    'type': 'user',
                    'user_count': len(config.assignment.users)
                }
        
        return response
```

---

### Example 3: RBAC Validation

```python
# core_platform/services/workflow/execution/step_orchestration_service.py

async def _validate_can_act_on_step(user_id, step_run, workflow_run):
    # ✅ Centralized deserialization
    config = step_run.get_config()
    
    # ✅ Type-safe access
    if isinstance(config, ApprovalStepConfig):
        if isinstance(config.assignment, BusinessRoleAssignment):
            # Check if user has this business role
            has_role = await check_user_has_role(
                user_id=user_id,
                role_code=config.assignment.role_code
            )
            
            if not has_role:
                return False, f"User does not have {config.assignment.role_name} role"
    
    return True, None
```

---

## 🎯 Implementation

### Step 1: Add get_config() to StepRun Entity

```python
# core_platform/entities/workflow/step_run.py

from typing import Union
from core_platform.entities.workflow.steps import (
    parse_step_config,
    ApprovalStepConfig,
    TriggerStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
)

StepConfigUnion = Union[
    ApprovalStepConfig,
    TriggerStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
]

class StepRun:
    # ... existing fields ...
    
    def get_config(self) -> StepConfigUnion:
        """
        Deserialize step configuration to typed Pydantic model.
        
        Centralized deserialization - use this instead of direct JSON access!
        
        Returns:
            Typed step config (ApprovalStepConfig, TriggerStepConfig, etc.)
            
        Raises:
            ValueError: If config is missing or invalid
        """
        if not self.context or 'config' not in self.context:
            raise ValueError(f"Step run {self.id} has no config in context")
        
        return parse_step_config(self.context['config'])
```

---

### Step 2: Update parse_step_config()

```python
# core_platform/entities/workflow/steps/__init__.py

def parse_step_config(config: dict) -> StepConfigUnion:
    """
    Deserialize step config from JSON to typed Pydantic model.
    
    Supports TWO formats:
    1. Wrapped: {'type': 'approval', 'data': {...}}
    2. Direct: {...} (with 'type' field)
    
    Args:
        config: Step configuration dict (from step_run.context['config'])
    
    Returns:
        Typed Pydantic model (ApprovalStepConfig, TriggerStepConfig, etc.)
    """
    # Handle wrapped format
    if 'type' in config and 'data' in config and isinstance(config['data'], dict):
        step_type = config['type']
        step_data = config['data']
    else:
        # Direct format
        step_type = config.get('type')
        step_data = config
    
    # Get appropriate Pydantic class
    if step_type not in STEP_TYPE_REGISTRY:
        raise ValueError(f"Unknown step type: {step_type}")
    
    step_class = STEP_TYPE_REGISTRY[step_type]
    
    # Deserialize to Pydantic model
    return step_class.parse_obj(step_data)
```

---

## 📋 Benefits

### 1. **Single Source of Truth** ✅
```python
# Everyone uses step_run.get_config()
# No one does step_run.context['config']['data'][...]
```

### 2. **Type Safety** ✅
```python
config = step_run.get_config()
# IDE knows it's ApprovalStepConfig!
# Autocomplete works!
# Type checking works!
```

### 3. **Consistent Pattern** ✅
```python
# Everywhere in codebase:
config = step_run.get_config()

# Runtime resolution
if isinstance(config.assignment, BusinessRoleAssignment):
    ...

# Mappers
response['level'] = config.level

# RBAC
has_role = check_role(config.assignment.role_code)
```

### 4. **Easy Testing** ✅
```python
# Tests can mock get_config()
mock_config = ApprovalStepConfig(...)
step_run.get_config = lambda: mock_config
```

---

## ✅ Implementation Plan

**I'll implement:**

1. ✅ Add `get_config()` method to `StepRun` entity
2. ✅ Update `parse_step_config()` to handle both formats
3. ✅ Update `workflow_persistence.py` to use `step_run.get_config()`
4. ✅ Add repository helpers if needed
5. ✅ Update mappers to use `step_run.get_config()`

**Benefits:**
- One line to deserialize: `config = step_run.get_config()`
- Type-safe everywhere
- No JSON field juggling
- Easy to maintain

---

**Should I implement this now?** 🚀
