# StepRun - Clean Polymorphic Design

## 🎯 Design Principles (Your Requirements)

1. ✅ **Don't dump too much into context** - Keep it minimal and purposeful
2. ✅ **Deserializable objects** - Mappers can reconstruct Pydantic models
3. ✅ **Follow polymorphism** - Different step types, clean handling

---

## 🏗️ Clean Architecture

### Separation of Concerns

```
┌─────────────────────────────────────────────────────────┐
│ StepRun Entity (Database)                               │
├─────────────────────────────────────────────────────────┤
│                                                         │
│ EXECUTION STATE (Top-Level Columns)                    │
│ ├─ status: str          # Current state                │
│ ├─ started_at: datetime # When started                 │
│ ├─ completed_at: datetime # When finished              │
│ └─ actor_id: UUID       # Who acted                    │
│                                                         │
│ CONFIGURATION (JSON - Deserializable!)                 │
│ └─ config: {                                           │
│      'type': 'approval',  # Step type discriminator    │
│      'data': {...}        # Type-specific Pydantic     │
│    }                                                    │
│                                                         │
│ RESULT (JSON - Step Output)                            │
│ └─ result: {                                           │
│      'decision': 'approved',  # For approval           │
│      'outputs': {...}         # For automation         │
│    }                                                    │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

---

## 📋 Field-by-Field Design

### Top-Level Columns (Execution State Only!)

**ONLY execution state that applies to ALL step types:**

```python
class StepRun:
    # Identity
    id: UUID
    workflow_run_id: UUID
    step_id: str              # Step definition ID (from step_config.id)
    step_name: str            # Display name (from step_config.name)
    step_type: str            # Discriminator: 'approval', 'trigger', 'automation', etc.
    sequence: int             # Ordering

    # Execution State (UNIVERSAL!)
    status: str               # pending, running, completed, failed, approved, rejected
    started_at: DateTime      # When execution started
    completed_at: DateTime    # When execution finished
    actor_id: UUID            # Who performed the action (if any)

    # Assignment (AFTER runtime resolution - ONLY resolved user IDs!)
    assigned_to: ARRAY[UUID]  # Resolved user IDs (empty until resolution)

    # SLA (UNIVERSAL for time-sensitive steps)
    due_at: DateTime          # SLA deadline (calculated from step_config.sla_hours)

    # Data Storage (Polymorphic!)
    config: JSON              # ✅ NEW: Deserializable step configuration
    result: JSON              # Step execution result
    error_message: Text       # Error details
```

---

## 🎯 The `config` Field - Deserializable Design

### Structure (Type-Safe!)

```json
{
  "type": "approval",  // Discriminator for deserialization
  "data": {
    // Complete ApprovalStepConfig (Pydantic-serialized)
    "id": "approval_level_1",
    "name": "Level 1: GM Approval",
    "assigned_to_type": "business_role",
    "assigned_to_business_role": "GM",
    "level": 1,
    "level_order": 1,
    "sla_hours": 72,
    "decision_type": "any",
    "allows_delegation": true,
    "status": "pending",
    "metadata": {
      "business_role_id": "uuid",
      "business_role_code": "GM",
      "business_role_name": "General Manager"
    }
  }
}
```

### Deserialization (Type-Safe!)

```python
from core_platform.entities.workflow.steps import parse_step_config

# Read from database
step_run = await step_run_repo.get_by_id(step_run_id)

# Deserialize to proper Pydantic model
step_config = parse_step_config(step_run.config)
# Returns: ApprovalStepConfig | TriggerStepConfig | AutomationStepConfig | etc.

# Now you have type safety!
if isinstance(step_config, ApprovalStepConfig):
    print(step_config.assigned_to_type)  # Type-safe access!
    print(step_config.assigned_to_business_role)
    print(step_config.level)
```

---

## 🎯 Storage Strategy

### What Goes Where?

#### Top-Level Columns (Queryable Execution State)
```python
# Only what you need to QUERY frequently!
assigned_to: ARRAY[UUID]  # "Show my pending approvals"
due_at: DateTime          # "Show overdue steps"
status: str               # "Show failed steps"
started_at: DateTime      # "Show steps started today"
```

#### `config` JSON (Step Definition)
```json
{
  "type": "approval",  // Discriminator
  "data": {
    // Complete ApprovalStepConfig (Pydantic)
    // Everything needed for runtime resolution
    // Deserializable back to Pydantic model
  }
}
```

#### `result` JSON (Execution Outcome)
```json
{
  // Approval step:
  "decision": "approved",
  "comment": "Looks good",
  "decided_at": "2025-11-05T...",

  // Automation step:
  "outputs": {"key": "value"},
  "execution_time_ms": 1234,

  // Conditional step:
  "condition_result": true,
  "branch_taken": "approve_path"
}
```

---

## 🔧 Implementation Example

### 1. Store Step Config (During Step Creation)

```python
# workflow_submission_service.py

from core_platform.entities.workflow.steps import ApprovalStepConfig

# Step is already an ApprovalStepConfig dict from _resolve_approval_steps
step_config_dict = step  # Already validated Pydantic dict

# Calculate SLA deadline
due_at = None
if step_config_dict.get('sla_hours'):
    due_at = datetime.now() + timedelta(hours=step_config_dict['sla_hours'])

# Determine assigned_to (ONLY for USER type - static assignment)
assigned_to = []
if step_config_dict.get('assigned_to_type') == 'user':
    assigned_to = step_config_dict.get('assigned_to_users', [])

# Create StepRun
step_run = StepRun(
    step_id=step_config_dict['id'],
    step_name=step_config_dict['name'],
    step_type=step_config_dict['type'],
    status=step_config_dict.get('status', 'pending'),

    # ✅ Top-level (queryable)
    assigned_to=assigned_to,  # Empty for runtime types
    due_at=due_at,

    # ✅ Deserializable config
    config={
        'type': step_config_dict['type'],  # Discriminator
        'data': step_config_dict            # Complete Pydantic dict
    },

    # ✅ Empty result (will be populated on completion)
    result={}
)
```

---

### 2. Runtime Resolution (Deserialize & Resolve)

```python
# workflow_persistence.py (record_step_started)

from core_platform.entities.workflow.steps import parse_step_config

# Get step_run
step_run = await step_run_repo.get_by_id(step_run_id)

# ✅ Deserialize config to Pydantic model
step_config = parse_step_config(step_run.config)
# Returns: ApprovalStepConfig with full type safety!

# Check assignment type (type-safe!)
if step_config.assigned_to_type == 'business_role':
    # Resolve users
    approvers = await resolve_approvers(
        business_role=step_config.assigned_to_business_role,
        account_id=...
    )

    # Update top-level assigned_to with resolved UUIDs
    step_run.assigned_to = [str(user.id) for user in approvers]

elif step_config.assigned_to_type == 'user':
    # Already resolved (static)
    step_run.assigned_to = step_config.assigned_to_users

# etc...
```

---

### 3. Mappers (Deserialize for API)

```python
# api_gateway/mappers/workflow/step_run_mapper.py

from core_platform.entities.workflow.steps import parse_step_config

class StepRunMapper:
    @staticmethod
    def to_response(step_run: StepRun) -> Dict[str, Any]:
        # ✅ Deserialize config to get type-safe access
        step_config = parse_step_config(step_run.config)

        response = {
            'id': str(step_run.id),
            'step_id': step_run.step_id,
            'name': step_run.step_name,
            'type': step_run.step_type,
            'status': step_run.status,
            'assigned_to': step_run.assigned_to,  # Resolved user IDs
            'due_at': step_run.due_at.isoformat() if step_run.due_at else None,
        }

        # Add type-specific fields (polymorphic!)
        if isinstance(step_config, ApprovalStepConfig):
            response['approval'] = {
                'level': step_config.level,
                'level_order': step_config.level_order,
                'decision_type': step_config.decision_type,
                'allows_delegation': step_config.allows_delegation,
                'business_role': step_config.assigned_to_business_role if step_config.assigned_to_type == 'business_role' else None
            }
            # Add decision from result
            if step_run.result:
                response['decision'] = step_run.result.get('decision')
                response['comment'] = step_run.result.get('comment')

        elif isinstance(step_config, AutomationStepConfig):
            response['automation'] = {
                'automation_type': step_config.automation_type,
                'retry_policy': step_config.retry_policy
            }
            # Add outputs from result
            if step_run.result:
                response['outputs'] = step_run.result.get('outputs')

        # etc. for other types...

        return response
```

---

## 📊 Final Clean Structure

### StepRun Entity
```python
class StepRun:
    # ========== Execution State (Top-Level) ==========
    id: UUID
    workflow_run_id: UUID
    step_id: str              # From config.data.id
    step_name: str            # From config.data.name
    step_type: str            # From config.type (discriminator)
    sequence: int
    status: str
    actor_id: UUID
    started_at: DateTime
    completed_at: DateTime

    # ========== Assignment (After Resolution) ==========
    assigned_to: ARRAY[UUID]  # ✅ ONLY resolved user IDs (after runtime resolution)
    # Empty until resolution happens!

    # ========== SLA ==========
    due_at: DateTime          # ✅ Calculated from config.data.sla_hours

    # ========== Configuration (Deserializable!) ==========
    config: JSON = {
        'type': 'approval',   # Discriminator for parse_step_config()
        'data': {
            # Complete ApprovalStepConfig dict
            # Can deserialize to: ApprovalStepConfig | TriggerStepConfig | etc.
        }
    }

    # ========== Result (Execution Outcome) ==========
    result: JSON = {
        # Type-specific outputs
        # Approval: decision, comment
        # Automation: outputs, execution_time
        # Conditional: condition_result, branch
    }

    error_message: Text
```

---

## 🎯 Key Benefits

### 1. **Minimal Context** ✅
```json
// BEFORE (BLOATED!)
{
  "step_config": {...},  // Entire config
  "resolved_assignees": [],
  "assigned_on": "...",
  "level": 1,
  "business_role": "GM",
  "business_role_id": "uuid",
  // ... lots of duplication!
}

// AFTER (CLEAN!)
{
  "type": "approval",
  "data": {
    // Just the ApprovalStepConfig
    // No duplication!
  }
}
```

### 2. **Deserializable** ✅
```python
# Mappers can reconstruct Pydantic models!
step_config = parse_step_config(step_run.config)
# Returns typed object: ApprovalStepConfig

# Type-safe access!
if isinstance(step_config, ApprovalStepConfig):
    print(step_config.level)
    print(step_config.assigned_to_business_role)
```

### 3. **Polymorphic** ✅
```python
# Different step types, different configs
if step_run.step_type == 'approval':
    config = ApprovalStepConfig.parse_obj(step_run.config['data'])
elif step_run.step_type == 'trigger':
    config = TriggerStepConfig.parse_obj(step_run.config['data'])
elif step_run.step_type == 'automation':
    config = AutomationStepConfig.parse_obj(step_run.config['data'])
```

---

## 🔧 Implementation

### Step 1: Update `parse_step_config` Helper

```python
# core_platform/entities/workflow/steps/__init__.py

from typing import Union
from .trigger_step import TriggerStepConfig
from .approval_step import ApprovalStepConfig
from .automation_step import AutomationStepConfig
from .conditional_step import ConditionalStepConfig

StepConfigUnion = Union[
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
]

def parse_step_config(config_dict: dict) -> StepConfigUnion:
    """
    Deserialize step config from database JSON to typed Pydantic model.

    Args:
        config_dict: {
            'type': 'approval',  # Discriminator
            'data': {...}        # Pydantic dict
        }

    Returns:
        Typed Pydantic model (ApprovalStepConfig, TriggerStepConfig, etc.)

    Raises:
        ValueError: If type is unknown
    """
    step_type = config_dict.get('type')
    step_data = config_dict.get('data', {})

    if step_type == 'trigger':
        return TriggerStepConfig.parse_obj(step_data)
    elif step_type == 'approval':
        return ApprovalStepConfig.parse_obj(step_data)
    elif step_type == 'automation':
        return AutomationStepConfig.parse_obj(step_data)
    elif step_type == 'conditional':
        return ConditionalStepConfig.parse_obj(step_data)
    else:
        raise ValueError(f"Unknown step type: {step_type}")


def serialize_step_config(step_config: StepConfigUnion) -> dict:
    """
    Serialize typed Pydantic model to database JSON format.

    Args:
        step_config: Typed Pydantic model

    Returns:
        {
            'type': 'approval',
            'data': {...}  # Pydantic dict
        }
    """
    return {
        'type': step_config.type,
        'data': step_config.dict()
    }
```

---

### Step 2: Store Config (Workflow Submission)

```python
# workflow_submission_service.py

from core_platform.entities.workflow.steps import serialize_step_config, parse_step_config

# Step is ApprovalStepConfig dict from _resolve_approval_steps
# Wrap it for deserialization
step_config_json = {
    'type': step['type'],  # 'approval', 'trigger', etc.
    'data': step           # Complete Pydantic dict
}

# Calculate SLA deadline from config
sla_hours = step.get('sla_hours')
due_at = (datetime.now() + timedelta(hours=sla_hours)) if sla_hours else None

# Determine assigned_to (ONLY for USER type - static)
assigned_to = []
if step.get('assigned_to_type') == 'user':
    assigned_to = step.get('assigned_to_users', [])
# For other types: empty array (runtime resolution)

# Create StepRun
step_run = StepRun(
    step_id=step['id'],
    step_name=step['name'],
    step_type=step['type'],
    status=step.get('status', 'pending'),
    sequence=idx,

    # ✅ Top-level execution state
    assigned_to=assigned_to,  # Empty for BUSINESS_ROLE until runtime
    due_at=due_at,

    # ✅ Deserializable config (NO duplication!)
    config=step_config_json,

    # ✅ Empty result (populated on completion)
    result={}
)
```

---

### Step 3: Runtime Resolution

```python
# workflow_persistence.py (record_step_started)

from core_platform.entities.workflow.steps import parse_step_config

# Get step_run
step_run = await step_run_repo.get_by_id(step_run_id)

# ✅ Deserialize config to typed Pydantic model
step_config = parse_step_config(step_run.config)

# Type-safe access!
if isinstance(step_config, ApprovalStepConfig):
    # Check assignment type
    if step_config.assigned_to_type == 'business_role':
        # Resolve users
        approvers = await resolve_approvers(
            business_role=step_config.assigned_to_business_role,
            business_role_id=step_config.metadata.get('business_role_id'),
            account_id=...
        )

        # Update top-level assigned_to with resolved UUIDs
        step_run.assigned_to = [user.id for user in approvers]

        logger.info(
            f"✅ Runtime resolution: {len(approvers)} users resolved for "
            f"{step_config.assigned_to_business_role}"
        )
```

---

### Step 4: Mappers (API Response)

```python
# api_gateway/mappers/workflow/step_run_mapper.py

from core_platform.entities.workflow.steps import parse_step_config, ApprovalStepConfig

class StepRunMapper:
    @staticmethod
    def to_response(step_run: StepRun) -> dict:
        # ✅ Deserialize config for type-safe access
        step_config = parse_step_config(step_run.config)

        base_response = {
            'id': str(step_run.id),
            'step_id': step_run.step_id,
            'name': step_run.step_name,
            'type': step_run.step_type,
            'status': step_run.status,
            'sequence': step_run.sequence,

            # From top-level columns
            'assigned_to': [str(uid) for uid in step_run.assigned_to] if step_run.assigned_to else [],
            'due_at': step_run.due_at.isoformat() if step_run.due_at else None,
            'started_at': step_run.started_at.isoformat() if step_run.started_at else None,
            'completed_at': step_run.completed_at.isoformat() if step_run.completed_at else None,
        }

        # ✅ Polymorphic type-specific fields
        if isinstance(step_config, ApprovalStepConfig):
            base_response['approval_details'] = {
                'level': step_config.level,
                'level_order': step_config.level_order,
                'assignment_type': step_config.assigned_to_type,
                'business_role': step_config.assigned_to_business_role if step_config.assigned_to_type == 'business_role' else None,
                'decision_type': step_config.decision_type,
                'allows_delegation': step_config.allows_delegation,
                'sla_hours': step_config.sla_hours,
            }

            # Add decision from result
            if step_run.result:
                base_response['decision'] = step_run.result.get('decision')
                base_response['comment'] = step_run.result.get('comment')
                base_response['decided_by'] = step_run.result.get('decided_by')

        elif isinstance(step_config, AutomationStepConfig):
            base_response['automation_details'] = {
                'automation_type': step_config.automation_type,
                'retry_policy': step_config.retry_policy
            }

            if step_run.result:
                base_response['outputs'] = step_run.result.get('outputs')

        # etc. for other types...

        return base_response
```

---

## 📊 Data Flow (Complete)

### Creation → Storage → Runtime → API

```
1. CREATION (workflow_submission_service.py)
   ↓
   ApprovalStepConfig (Pydantic)
   {
     assigned_to_type: 'business_role',
     assigned_to_business_role: 'CFO',
     sla_hours: 72
   }
   ↓
   serialize_step_config()
   ↓
   StepRun.config = {
     'type': 'approval',
     'data': {...}  // Pydantic dict
   }
   StepRun.assigned_to = []  // Empty (runtime resolution)
   StepRun.due_at = now + 72h

2. RUNTIME RESOLUTION (workflow_persistence.py)
   ↓
   parse_step_config(step_run.config)
   ↓
   ApprovalStepConfig (Pydantic - reconstructed!)
   ↓
   Resolve users for CFO role
   ↓
   StepRun.assigned_to = [user_id_1, user_id_2]  // Updated!

3. API RESPONSE (mapper)
   ↓
   parse_step_config(step_run.config)
   ↓
   ApprovalStepConfig (Pydantic - type-safe!)
   ↓
   Build response with type-specific fields
   {
     'id': '...',
     'assigned_to': ['user_id_1', 'user_id_2'],  // From column
     'approval_details': {  // From deserialized config
       'level': 1,
       'business_role': 'CFO'
     }
   }
```

---

## ✅ Benefits

### 1. **Minimal Storage** ✅
- Config stores ONLY the step definition
- No duplication (assigned_to, due_at are top-level)
- No cherry-picking fields

### 2. **Type-Safe** ✅
- Deserialize to proper Pydantic models
- IDE autocomplete works
- Compile-time type checking

### 3. **Polymorphic** ✅
- Different step types handled cleanly
- Easy to add new types (just add new Pydantic class)
- No schema changes for new types

### 4. **Queryable** ✅
- `assigned_to` column for "my approvals"
- `due_at` column for SLA queries
- Fast PostgreSQL array and index queries

### 5. **Future-Proof** ✅
- Add new step type? Just create new Pydantic class!
- No migration needed
- Fully backward compatible

---

## 🚀 Migration Required

### Add `assigned_to` Column

```sql
ALTER TABLE step_runs
ADD COLUMN assigned_to UUID[];

CREATE INDEX ix_step_runs_assigned_to
ON step_runs USING GIN(assigned_to);

-- Backfill from context
UPDATE step_runs
SET assigned_to = ARRAY(
    SELECT jsonb_array_elements_text(context->'resolved_assignees')::UUID
)
WHERE context ? 'resolved_assignees'
  AND jsonb_typeof(context->'resolved_assignees') = 'array';
```

### Already Have `due_at`?
Check if it exists, if not add it too.

---

## 📝 Implementation Checklist

- [ ] Update `parse_step_config()` to deserialize from new format
- [ ] Update `serialize_step_config()` to create new format
- [ ] Add migration for `assigned_to` column
- [ ] Update `workflow_submission_service.py` to use new format
- [ ] Update `workflow_persistence.py` to deserialize and update assigned_to
- [ ] Update mappers to use deserialized Pydantic models
- [ ] Remove duplication from context (keep only config)

---

**Should I implement this clean design?** 🚀

