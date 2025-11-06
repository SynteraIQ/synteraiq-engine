# ApprovalStepConfig - Polymorphic Assignment Design

## 🎯 Problem: Current Design is Messy

### Current (WRONG!)
```python
class ApprovalStepConfig:
    assigned_to_type: AssignmentType  # "business_role", "user", "role", "dynamic"

    # ❌ ALL optional - only ONE will be populated!
    assigned_to_users: Optional[List[UUID]] = None
    assigned_to_role: Optional[str] = None
    assigned_to_business_role: Optional[str] = None
    assigned_to_dynamic: Optional[str] = None
```

**Issues:**
- ❌ 4 optional fields, only 1 used (waste!)
- ❌ No type safety (can set multiple by mistake)
- ❌ Need validators to enforce constraints
- ❌ Hard to deserialize correctly
- ❌ Messy JSON with null fields

**JSON looks ugly:**
```json
{
  "assigned_to_type": "business_role",
  "assigned_to_users": null,           // ❌ Null
  "assigned_to_role": null,            // ❌ Null
  "assigned_to_business_role": "CFO",  // ✅ Only this one!
  "assigned_to_dynamic": null          // ❌ Null
}
```

---

## ✅ Solution: Polymorphic Assignment

### Approach 1: Discriminated Union (Pydantic)

```python
from pydantic import BaseModel, Field
from typing import Union, Literal, List
from uuid import UUID

# ========== Assignment Configs (Polymorphic) ==========

class UserAssignment(BaseModel):
    """Direct user assignment."""
    type: Literal["user"] = "user"
    users: List[UUID] = Field(description="Assigned user IDs")


class RoleAssignment(BaseModel):
    """System role assignment."""
    type: Literal["role"] = "role"
    role_slug: str = Field(description="System role slug (admin, hod, etc.)")


class BusinessRoleAssignment(BaseModel):
    """Business role assignment."""
    type: Literal["business_role"] = "business_role"
    role_code: str = Field(description="Business role code (CFO, VP, GM, etc.)")
    role_id: Optional[UUID] = Field(None, description="Business role UUID (for faster resolution)")
    role_name: Optional[str] = Field(None, description="Display name")


class DynamicAssignment(BaseModel):
    """Dynamic assignment from entity properties."""
    type: Literal["dynamic"] = "dynamic"
    path: str = Field(description="Dot notation path (entity.department.head)")


class NoAssignment(BaseModel):
    """No assignment (system/auto step)."""
    type: Literal["none"] = "none"


# ========== Discriminated Union ==========
Assignment = Union[
    UserAssignment,
    RoleAssignment,
    BusinessRoleAssignment,
    DynamicAssignment,
    NoAssignment
]


# ========== ApprovalStepConfig (Clean!) ==========

class ApprovalStepConfig(BaseModel):
    """
    Approval step configuration.

    Uses polymorphic assignment for type safety.
    """

    # Step Identity
    id: str
    name: str
    type: Literal["approval"] = "approval"

    # ✅ Polymorphic Assignment (Clean!)
    assignment: Assignment = Field(discriminator='type')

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

    # Extra metadata
    metadata: Dict[str, Any] = Field(default_factory=dict)
```

---

## 📊 Clean JSON Examples

### Example 1: BUSINESS_ROLE Assignment

```json
{
  "id": "approval_level_1",
  "name": "Level 1: CFO Approval",
  "type": "approval",

  "assignment": {
    "type": "business_role",
    "role_code": "CFO",
    "role_id": "uuid",
    "role_name": "Chief Financial Officer"
  },

  "level": 1,
  "level_order": 1,
  "decision_type": "any",
  "allows_delegation": true,
  "requires_comments": false
}
```

**No null fields! Clean!** ✅

---

### Example 2: USER Assignment

```json
{
  "id": "ceo_approval",
  "name": "CEO Final Approval",
  "type": "approval",

  "assignment": {
    "type": "user",
    "users": [
      "ceo-user-uuid-1",
      "ceo-user-uuid-2"
    ]
  },

  "level": 3,
  "level_order": 1,
  "decision_type": "all",
  "allows_delegation": false
}
```

---

### Example 3: DYNAMIC Assignment

```json
{
  "id": "dept_head_approval",
  "name": "Department Head Approval",
  "type": "approval",

  "assignment": {
    "type": "dynamic",
    "path": "entity.department.head"
  },

  "level": 1,
  "level_order": 1,
  "decision_type": "any"
}
```

---

## 🔧 Usage Examples

### Creating Step Config

```python
# BUSINESS_ROLE
approval_step = ApprovalStepConfig(
    id="approval_level_1",
    name="CFO Approval",
    assignment=BusinessRoleAssignment(
        role_code="CFO",
        role_id=cfo_role_uuid,
        role_name="Chief Financial Officer"
    ),
    level=1,
    level_order=1
)

# USER
approval_step = ApprovalStepConfig(
    id="ceo_approval",
    name="CEO Approval",
    assignment=UserAssignment(
        users=[ceo_uuid]
    ),
    level=3,
    level_order=1
)
```

---

### Runtime Resolution (Type-Safe!)

```python
from core_platform.entities.workflow.steps import parse_step_config

# Deserialize
step_config = parse_step_config(step_run.config)

# Type-safe pattern matching!
if isinstance(step_config.assignment, BusinessRoleAssignment):
    # TypeScript-style type narrowing works!
    role_code = step_config.assignment.role_code  # Type-safe!
    role_id = step_config.assignment.role_id

    # Resolve users
    approvers = await resolve_approvers(
        business_role_id=role_id,
        business_role_code=role_code,
        ...
    )

elif isinstance(step_config.assignment, UserAssignment):
    # Already resolved!
    users = step_config.assignment.users

elif isinstance(step_config.assignment, DynamicAssignment):
    # Resolve from entity
    path = step_config.assignment.path
    users = resolve_dynamic_path(entity, path)
```

---

## 🎯 Benefits of Polymorphic Design

### 1. **Type Safety** ✅
```python
# OLD (UNSAFE)
if step.assigned_to_type == "business_role":
    role = step.assigned_to_business_role  # Might be None! 😱

# NEW (SAFE)
if isinstance(step.assignment, BusinessRoleAssignment):
    role = step.assignment.role_code  # Guaranteed to exist! ✅
```

### 2. **No Null Fields** ✅
```json
// OLD (UGLY)
{
  "assigned_to_users": null,
  "assigned_to_role": null,
  "assigned_to_business_role": "CFO",  // Only this!
  "assigned_to_dynamic": null
}

// NEW (CLEAN)
{
  "assignment": {
    "type": "business_role",
    "role_code": "CFO",
    "role_id": "uuid"
  }
}
```

### 3. **Validation** ✅
```python
# Pydantic automatically validates:
# - USER assignment MUST have users
# - BUSINESS_ROLE assignment MUST have role_code
# - No mixing of fields!

# This will fail:
UserAssignment(role_code="CFO")  # ❌ ValidationError!

# This will succeed:
BusinessRoleAssignment(role_code="CFO")  # ✅
```

### 4. **Extensibility** ✅
```python
# Add new assignment type:
class TeamAssignment(BaseModel):
    type: Literal["team"] = "team"
    team_id: UUID
    team_name: str

# Update union:
Assignment = Union[
    UserAssignment,
    RoleAssignment,
    BusinessRoleAssignment,
    DynamicAssignment,
    TeamAssignment,  # ✅ Just add here!
    NoAssignment
]
```

---

## 📋 Implementation Checklist

Would you like me to implement this clean polymorphic design?

**Tasks:**
1. [ ] Create assignment model classes (UserAssignment, BusinessRoleAssignment, etc.)
2. [ ] Update `ApprovalStepConfig` to use polymorphic `assignment` field
3. [ ] Update `BaseStepConfig` to use polymorphic `assignment` field
4. [ ] Update `capex_workflow_resolution_service.py` to create with new format
5. [ ] Update `workflow_submission_service.py` to handle new format
6. [ ] Update `workflow_persistence.py` to resolve with new format
7. [ ] Test serialization/deserialization

---

**Should I proceed with the polymorphic redesign?** 🚀
