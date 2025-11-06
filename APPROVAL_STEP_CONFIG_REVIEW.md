# ApprovalStepConfig - Storage Review

## 🎯 Goal: Store Minimal, Essential Data

Review what fields are truly needed in `step_run.config` vs what's redundant or can be computed.

---

## 📋 Current ApprovalStepConfig Fields

### From BaseStepConfig (Inherited)

| Field | Source | Store? | Why/Why Not |
|-------|--------|--------|-------------|
| `id` | Base | ❌ NO | Duplicate! Already in `step_run.step_id` |
| `name` | Base | ❌ NO | Duplicate! Already in `step_run.step_name` |
| `type` | Base | ❌ NO | Duplicate! Already in `step_run.step_type` |
| `assigned_to_type` | Base | ✅ YES | **CRITICAL for runtime resolution** |
| `assigned_to_users` | Base | ✅ YES | Needed if USER type |
| `assigned_to_role` | Base | ✅ YES | Needed if ROLE type |
| `assigned_to_business_role` | Base | ✅ YES | Needed if BUSINESS_ROLE type |
| `assigned_to_dynamic` | Base | ✅ YES | Needed if DYNAMIC type |
| `status` | Base | ❌ NO | Duplicate! Already in `step_run.status` |
| `sequence` | Base | ❌ NO | Duplicate! Already in `step_run.sequence` |
| `level` | Base | ✅ YES | Approval-specific (for display) |
| `level_order` | Base | ✅ YES | Approval-specific (for ordering) |
| `sla_hours` | Base | ❌ NO | Computed! Use `step_run.due_at` instead |
| `icon` | Base | ✅ MAYBE | UI display (can be hardcoded per type?) |
| `color` | Base | ✅ MAYBE | UI display (can be hardcoded per type?) |
| `description` | Base | ❌ NO | Computed from @property |
| `metadata` | Base | ✅ YES | Extra info (business_role_id, etc.) |

### From ApprovalStepConfig (Specific)

| Field | Store? | Why/Why Not |
|-------|--------|-------------|
| `type` = "approval" | ❌ NO | Duplicate! Already in `step_run.step_type` |
| `level` | ✅ YES | Approval-specific (1, 2, 3, ...) |
| `level_order` | ✅ YES | For parallel approvals at same level |
| `status` | ❌ NO | Duplicate! Use `step_run.status` |
| `decision_type` | ✅ YES | How decision is made (any, all, majority) |
| `sla_hours` | ❌ NO | Computed! Use `step_run.due_at` |
| `icon` | ✅ MAYBE | UI display |
| `color` | ✅ MAYBE | UI display |
| `approval_type` | ✅ YES | budget, legal, technical, etc. |
| `requires_comments` | ✅ YES | UI validation rule |
| `allows_delegation` | ✅ YES | Business rule |
| `conditional_on` | ✅ YES | Conditional approval logic |

---

## ✅ Recommended Minimal Storage

### Store in `step_run.config`

**ONLY fields needed for:**
1. Runtime resolution
2. Business logic
3. Cannot be computed from other data

```json
{
  "type": "approval",  // Discriminator
  "data": {
    // ========== Assignment (CRITICAL!) ==========
    "assigned_to_type": "business_role",
    "assigned_to_business_role": "CFO",  // Only if type=business_role
    // OR
    "assigned_to_users": ["uuid1", "uuid2"],  // Only if type=user
    // OR
    "assigned_to_role": "admin",  // Only if type=role
    // OR
    "assigned_to_dynamic": "entity.department.head",  // Only if type=dynamic

    // ========== Approval Logic ==========
    "level": 1,
    "level_order": 1,
    "decision_type": "any",  // any, all, majority

    // ========== Business Rules ==========
    "allows_delegation": true,
    "requires_comments": false,
    "approval_type": "budget",  // budget, legal, technical, etc.

    // ========== Conditional Logic (Optional) ==========
    "conditional_on": {
      "amount": {"gt": 5000000}
    },

    // ========== Extra Metadata ==========
    "metadata": {
      "business_role_id": "uuid",  // For faster resolution
      "business_role_code": "CFO",
      "business_role_name": "Chief Financial Officer"
    }
  }
}
```

### DON'T Store (Redundant!)

```json
{
  // ❌ Don't store these - they're in top-level columns!
  "id": "approval_level_1",      // → step_run.step_id
  "name": "CFO Approval",        // → step_run.step_name
  "type": "approval",            // → step_run.step_type
  "status": "pending",           // → step_run.status
  "sequence": 1,                 // → step_run.sequence
  "sla_hours": 72,               // → step_run.due_at (computed)

  // ❌ Don't store UI-only fields (can be hardcoded)
  "icon": "✅",                   // Hardcode: approval → ✅
  "color": "blue",               // Hardcode: approval → blue

  // ❌ Don't store computed properties
  "description": "Approval required from CFO"  // @property method
}
```

---

## 🎯 Clean Storage Example

### Example 1: BUSINESS_ROLE Approval

**Store:**
```json
{
  "type": "approval",
  "data": {
    "assigned_to_type": "business_role",
    "assigned_to_business_role": "CFO",
    "level": 2,
    "level_order": 1,
    "decision_type": "any",
    "allows_delegation": true,
    "requires_comments": false,
    "metadata": {
      "business_role_id": "ff5a0c16-d138-4a09-8b9e-46719cbe85c5",
      "business_role_code": "CFO",
      "business_role_name": "Chief Financial Officer"
    }
  }
}
```

**Top-Level Columns:**
```python
step_run.step_id = "approval_level_2"  # From data (but we can generate)
step_run.step_name = "Level 2: CFO Approval"
step_run.step_type = "approval"
step_run.status = "pending"
step_run.sequence = 2
step_run.assigned_to = []  # Empty until runtime resolution
step_run.due_at = now + 72 hours
```

---

### Example 2: USER Approval (Static)

**Store:**
```json
{
  "type": "approval",
  "data": {
    "assigned_to_type": "user",
    "assigned_to_users": [
      "ceo-user-uuid-1"
    ],
    "level": 3,
    "level_order": 1,
    "decision_type": "any",
    "allows_delegation": false,
    "approval_type": "executive"
  }
}
```

**Top-Level Columns:**
```python
step_run.step_id = "ceo_approval"
step_run.step_name = "CEO Final Approval"
step_run.step_type = "approval"
step_run.status = "pending"
step_run.assigned_to = ["ceo-user-uuid-1"]  # ✅ Resolved immediately!
step_run.due_at = now + 72 hours
```

---

## 🔧 Optimization: Remove Redundant Fields

### Issue: Duplication

**Currently storing:**
```json
// In step_run.config
{
  "type": "approval",
  "data": {
    "id": "approval_level_1",        // ❌ Duplicate!
    "name": "CFO Approval",          // ❌ Duplicate!
    "type": "approval",              // ❌ Duplicate!
    "status": "pending",             // ❌ Duplicate!
    "sequence": 1,                   // ❌ Duplicate!
    "sla_hours": 72,                 // ❌ Can compute from due_at!
    ...
  }
}

// In step_run columns
step_run.step_id = "approval_level_1"    // Same!
step_run.step_name = "CFO Approval"      // Same!
step_run.step_type = "approval"          // Same!
step_run.status = "pending"              // Same!
step_run.sequence = 1                    // Same!
```

**This is wasteful!** Each field stored twice!

---

### Solution: Store ONLY Non-Redundant Fields

**Proposed config storage:**
```json
{
  "type": "approval",
  "data": {
    // ========== Assignment (Not in columns) ==========
    "assigned_to_type": "business_role",
    "assigned_to_business_role": "CFO",

    // ========== Approval Logic (Not in columns) ==========
    "level": 2,
    "level_order": 1,
    "decision_type": "any",

    // ========== Business Rules (Not in columns) ==========
    "allows_delegation": true,
    "requires_comments": false,
    "approval_type": "budget",

    // ========== Metadata (Extra info) ==========
    "metadata": {
      "business_role_id": "uuid",
      "business_role_code": "CFO",
      "business_role_name": "Chief Financial Officer",
      "department_id": "uuid",  // Context for resolution
      "entity_type": "CapExProposal"
    }
  }
}
```

**DON'T store:**
- ❌ `id` → Use `step_run.step_id`
- ❌ `name` → Use `step_run.step_name`
- ❌ `type` → Use `step_run.step_type`
- ❌ `status` → Use `step_run.status`
- ❌ `sequence` → Use `step_run.sequence`
- ❌ `sla_hours` → Compute from `step_run.due_at`
- ❌ `icon`, `color` → Hardcode by type or store in UI config
- ❌ `description` → Compute on-the-fly (@property)

---

## 🎯 Recommended Final Structure

### StepRun Table (Execution State)
```python
class StepRun:
    # Identity & Type
    id: UUID
    workflow_run_id: UUID
    step_id: str              # "approval_level_2"
    step_name: str            # "Level 2: CFO Approval"
    step_type: str            # "approval"
    sequence: int             # 2

    # Execution State
    status: str               # "pending", "approved", "rejected"
    started_at: DateTime
    completed_at: DateTime
    actor_id: UUID

    # Assignment (After Resolution)
    assigned_to: ARRAY[UUID]  # Resolved user IDs

    # SLA
    due_at: DateTime          # Deadline

    # Configuration (Minimal!)
    config: JSON = {
        "type": "approval",
        "data": {
            // ONLY non-redundant fields!
            "assigned_to_type": "business_role",
            "assigned_to_business_role": "CFO",
            "level": 2,
            "level_order": 1,
            "decision_type": "any",
            "allows_delegation": true,
            "requires_comments": false,
            "metadata": {...}
        }
    }

    # Result (Outcome)
    result: JSON = {
        "decision": "approved",
        "decided_by": "user_id",
        "decided_at": "2025-11-05T...",
        "comment": "Approved"
    }

    error_message: Text
```

---

## 🔍 Size Comparison

### Before (Bloated)
```json
// ~500 bytes per step
{
  "id": "approval_level_1",
  "name": "Level 1: GM Approval",
  "type": "approval",
  "assigned_to_type": "business_role",
  "assigned_to_business_role": "GM",
  "assigned_to_users": null,
  "assigned_to_role": null,
  "assigned_to_dynamic": null,
  "level": 1,
  "level_order": 1,
  "status": "pending",
  "sequence": 1,
  "sla_hours": 72,
  "icon": "✅",
  "color": "blue",
  "description": "Approval required from GM",
  "decision_type": "any",
  "allows_delegation": true,
  "requires_comments": false,
  "metadata": {
    "business_role_id": "uuid",
    "business_role_code": "GM",
    "business_role_name": "General Manager"
  }
}
```

### After (Minimal)
```json
// ~200 bytes per step (60% reduction!)
{
  "assigned_to_type": "business_role",
  "assigned_to_business_role": "GM",
  "level": 1,
  "level_order": 1,
  "decision_type": "any",
  "allows_delegation": true,
  "metadata": {
    "business_role_id": "uuid",
    "business_role_code": "GM"
  }
}
```

**Storage savings:** 60% reduction! For 1000 steps = 300KB saved!

---

## 🎯 Reconstruction Strategy

### Storage (Minimal)
```json
// step_run.config
{
  "type": "approval",
  "data": {
    "assigned_to_type": "business_role",
    "assigned_to_business_role": "CFO",
    "level": 2,
    "level_order": 1,
    "decision_type": "any",
    "allows_delegation": true,
    "metadata": {
      "business_role_id": "uuid"
    }
  }
}
```

### Reconstruction (Full Pydantic Model)
```python
from core_platform.entities.workflow.steps import ApprovalStepConfig

# Read from database
step_run = await repo.get_by_id(step_run_id)

# Reconstruct full ApprovalStepConfig
config_data = step_run.config['data']

# Add fields from columns (not stored in config)
full_config = ApprovalStepConfig(
    # From config
    assigned_to_type=config_data['assigned_to_type'],
    assigned_to_business_role=config_data['assigned_to_business_role'],
    level=config_data['level'],
    level_order=config_data['level_order'],
    decision_type=config_data['decision_type'],
    allows_delegation=config_data['allows_delegation'],
    metadata=config_data['metadata'],

    # From columns
    id=step_run.step_id,
    name=step_run.step_name,
    type=step_run.step_type,
    status=step_run.status,
    sequence=step_run.sequence,

    # Computed
    sla_hours=_calculate_sla_hours(step_run.due_at, step_run.started_at) if step_run.due_at else 72
)

# Now you have complete ApprovalStepConfig with all fields!
```

---

## 🏗️ Implementation Plan

### Phase 1: Define Minimal Config Schema

Create a `MinimalApprovalStepConfig` for storage:

```python
# core_platform/entities/workflow/steps/approval_step.py

class MinimalApprovalStepConfig(BaseModel):
    """
    Minimal approval step config for database storage.

    Excludes fields that are stored in top-level columns:
    - id → step_run.step_id
    - name → step_run.step_name
    - type → step_run.step_type
    - status → step_run.status
    - sequence → step_run.sequence
    - sla_hours → step_run.due_at
    """

    # Assignment (CRITICAL!)
    assigned_to_type: AssignmentType
    assigned_to_users: Optional[List[UUID]] = None
    assigned_to_role: Optional[str] = None
    assigned_to_business_role: Optional[str] = None
    assigned_to_dynamic: Optional[str] = None

    # Approval Logic
    level: int
    level_order: int
    decision_type: Literal["any", "all", "majority"] = "any"

    # Business Rules
    allows_delegation: bool = True
    requires_comments: bool = False
    approval_type: Optional[str] = None

    # Conditional (Optional)
    conditional_on: Optional[Dict[str, Any]] = None

    # Metadata (Extra info)
    metadata: Dict[str, Any] = Field(default_factory=dict)
```

---

### Phase 2: Update Storage

```python
# workflow_submission_service.py

# Convert ApprovalStepConfig to MinimalApprovalStepConfig
minimal_config = MinimalApprovalStepConfig(
    assigned_to_type=step['assigned_to_type'],
    assigned_to_business_role=step.get('assigned_to_business_role'),
    assigned_to_users=step.get('assigned_to_users'),
    level=step['level'],
    level_order=step['level_order'],
    decision_type=step.get('decision_type', 'any'),
    allows_delegation=step.get('allows_delegation', True),
    metadata=step.get('metadata', {})
)

# Store
step_run.config = {
    'type': 'approval',
    'data': minimal_config.dict(exclude_none=True)  # ✅ Exclude null fields!
}
```

---

### Phase 3: Update Reconstruction

```python
# Helper function
def reconstruct_approval_step_config(step_run: StepRun) -> ApprovalStepConfig:
    """
    Reconstruct full ApprovalStepConfig from minimal storage.
    """
    minimal = MinimalApprovalStepConfig.parse_obj(step_run.config['data'])

    # Reconstruct full config
    return ApprovalStepConfig(
        # From minimal config
        **minimal.dict(),

        # From columns
        id=step_run.step_id,
        name=step_run.step_name,
        type=step_run.step_type,
        status=step_run.status,
        sequence=step_run.sequence,

        # Computed
        sla_hours=_calculate_sla_hours(step_run.due_at)
    )
```

---

## 📊 Trade-Offs

### Option A: Store Complete ApprovalStepConfig (Current)

**Pros:**
- ✅ Easy to reconstruct (just parse JSON)
- ✅ No computation needed
- ✅ Simple code

**Cons:**
- ❌ Wastes 60% storage (duplication)
- ❌ Out of sync risk (status in 2 places)

---

### Option B: Store Minimal Config (Recommended)

**Pros:**
- ✅ 60% storage reduction
- ✅ Single source of truth (no duplication)
- ✅ No out-of-sync risk

**Cons:**
- ❌ Need reconstruction logic
- ❌ Slightly more complex code

---

## 🎯 My Recommendation

**Start with Option A (store complete config) for now:**

**Why?**
1. **Simpler** - Just store step.dict()
2. **Works today** - No reconstruction logic needed
3. **Optimize later** - Can migrate to minimal storage when needed
4. **Storage is cheap** - 300KB vs 750KB doesn't matter much

**But ensure:**
- ✅ Use `step_run.status` (not config['data']['status'])
- ✅ Use `step_run.assigned_to` (not config['data']['assigned_to_users'])
- ✅ Always read from columns, not config!

---

**Should we:**
1. **Option A:** Store complete config (simpler, works today)
2. **Option B:** Store minimal config (optimal, more work)

**I recommend Option A for now!** What do you think? 🤔
