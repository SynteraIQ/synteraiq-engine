# Workflow Step Types Design

**Date:** 2025-11-04
**Status:** 🎨 Design Discussion
**Priority:** High

---

## Current Problem

**Generic Steps with Mixed Concerns:**
```python
# Current: Everything is a dict with flexible schema
{
  "id": "initiator_submit",
  "name": "Initiator: Submit Proposal",
  "type": "system",  # Too generic
  "status": "completed",
  "metadata": {"auto_completed": True}
}

# Issues:
- ❌ No type safety
- ❌ No schema validation
- ❌ Unclear who is assigned (user? role? business_role?)
- ❌ Different step types mixed together
```

---

## Proposed Design: Opinionated Step Types

### Step Type Hierarchy

```
BaseStep (Abstract)
├─> InitiatorStep (ProposalSubmitStep)
│   └─> Shows who submitted
│   └─> Auto-completed
│   └─> assigned_to: [submitter_user_id]
│
├─> ApprovalStep
│   ├─> assigned_to_type: "user" | "role" | "business_role"
│   ├─> assigned_to: [user_ids] (if type=user)
│   ├─> assigned_to_role: "hod" (if type=role)
│   └─> assigned_to_business_role: "CFO" (if type=business_role)
│
├─> EventStep
│   └─> Triggers events/notifications
│   └─> No assignment needed
│
├─> ConditionalStep
│   └─> Branching logic
│   └─> No assignment needed
│
├─> CrossUtilApprovalStep (extends ApprovalStep)
│   └─> Cross-util specific approval
│   └─> assigned_to_business_role: "SPG_COORDINATOR"
│
└─> SystemActionStep
    └─> Budget allocation, notifications, etc.
    └─> Auto-executed
```

---

## Step Type Schemas

### 1. InitiatorStep (ProposalSubmitStep)

```python
class InitiatorStepConfig(BaseModel):
    """Step showing who initiated the proposal."""

    id: str = "initiator_submit"
    name: str = "Initiator: Submit Proposal"
    type: Literal["initiator"] = "initiator"

    # Assignment (always the submitter)
    assigned_to_type: Literal["user"] = "user"
    assigned_to: List[UUID]  # Submitter user ID

    # Metadata
    submitter_name: str
    submitted_at: datetime
    proposal_no: str

    # Auto-complete (always)
    auto_complete: bool = True
    status: Literal["completed"] = "completed"

    # Display
    icon: str = "📝"
    description: str = "Proposal submitted by {submitter_name}"
```

**Example:**
```json
{
  "id": "initiator_submit",
  "name": "Initiator: Submit Proposal",
  "type": "initiator",
  "assigned_to_type": "user",
  "assigned_to": ["3e737000-b486-4056-8e2f-b8c1a085d020"],
  "submitter_name": "Roja Rani",
  "submitted_at": "2025-11-04T09:32:16Z",
  "proposal_no": "CEO_OFFICE-2025-001",
  "auto_complete": true,
  "status": "completed",
  "icon": "📝",
  "description": "Proposal submitted by Roja Rani"
}
```

---

### 2. ApprovalStep

```python
class ApprovalStepConfig(BaseModel):
    """Step requiring approval from user/role/business_role."""

    id: str
    name: str  # e.g., "HOD Approval"
    type: Literal["approval"] = "approval"

    # Assignment (flexible)
    assigned_to_type: Literal["user", "role", "business_role"]

    # ONE of these will be populated based on assigned_to_type:
    assigned_to: Optional[List[UUID]] = None  # If type=user
    assigned_to_role: Optional[str] = None  # If type=role (e.g., "hod")
    assigned_to_business_role: Optional[str] = None  # If type=business_role (e.g., "CFO")

    # Approval level
    level: int
    level_order: int

    # SLA
    sla_hours: Optional[int] = 72

    # Status
    status: Literal["pending", "in_progress", "completed", "approved", "rejected"] = "pending"

    # Display
    icon: str = "✅"
    description: str
```

**Example 1: User Assignment**
```json
{
  "id": "hod_approval",
  "name": "HOD Approval",
  "type": "approval",
  "assigned_to_type": "user",
  "assigned_to": ["user-uuid-1", "user-uuid-2"],
  "level": 1,
  "status": "pending"
}
```

**Example 2: Role Assignment**
```json
{
  "id": "hod_approval",
  "name": "HOD Approval",
  "type": "approval",
  "assigned_to_type": "role",
  "assigned_to_role": "hod",
  "level": 1,
  "status": "pending"
}
```

**Example 3: Business Role Assignment**
```json
{
  "id": "cfo_approval",
  "name": "CFO Approval",
  "type": "approval",
  "assigned_to_type": "business_role",
  "assigned_to_business_role": "CFO",
  "level": 2,
  "status": "pending"
}
```

---

### 3. CrossUtilApprovalStep

```python
class CrossUtilApprovalStepConfig(BaseModel):
    """Cross-utilization specific approval step."""

    id: str
    name: str  # e.g., "SPG Coordinator Approval"
    type: Literal["cross_util_approval"] = "cross_util_approval"

    # Assignment (always business role for cross-util)
    assigned_to_type: Literal["business_role"] = "business_role"
    assigned_to_business_role: str  # "SPG_COORDINATOR", "DONOR_HOD", etc.

    # Cross-util context
    cross_util_type: Literal["internal", "external"]
    cross_util_request_id: UUID

    # Approval level
    level: int
    is_cross_util_step: bool = True

    # Status
    status: Literal["pending", "approved", "rejected"] = "pending"
```

**Example:**
```json
{
  "id": "spg_coordinator_approval",
  "name": "SPG Coordinator Approval",
  "type": "cross_util_approval",
  "assigned_to_type": "business_role",
  "assigned_to_business_role": "SPG_COORDINATOR",
  "cross_util_type": "internal",
  "cross_util_request_id": "uuid",
  "level": 0,
  "is_cross_util_step": true,
  "status": "pending"
}
```

---

### 4. EventStep

```python
class EventStepConfig(BaseModel):
    """Step that triggers events/notifications."""

    id: str
    name: str  # e.g., "Notify Finance Team"
    type: Literal["event"] = "event"

    # Event details
    event_type: str  # "notification", "email", "webhook"
    event_target: str  # Email address, webhook URL, etc.

    # No assignment needed
    assigned_to_type: Literal["none"] = "none"

    # Auto-execute
    auto_execute: bool = True
    status: Literal["completed"] = "completed"
```

---

## Implementation Plan

### Phase 1: Add Step Type Classes (Week 1)

**Files to Create:**
```
core_platform/entities/workflow/steps/
├─> __init__.py
├─> base_step.py (BaseStepConfig abstract class)
├─> initiator_step.py (InitiatorStepConfig)
├─> approval_step.py (ApprovalStepConfig)
├─> cross_util_approval_step.py (CrossUtilApprovalStepConfig)
├─> event_step.py (EventStepConfig)
└─> conditional_step.py (ConditionalStepConfig)
```

**Example: `initiator_step.py`**
```python
from pydantic import BaseModel, Field
from typing import Literal, List
from uuid import UUID
from datetime import datetime

class InitiatorStepConfig(BaseModel):
    """
    Initiator step configuration.

    Shows who submitted the proposal/entity.
    Always auto-completed with status='completed'.
    """

    id: str = Field(default="initiator_submit", frozen=True)
    name: str = "Initiator: Submit Proposal"
    type: Literal["initiator"] = "initiator"

    # Assignment (always user - the submitter)
    assigned_to_type: Literal["user"] = "user"
    assigned_to: List[UUID]  # Submitter user ID

    # User details (for display)
    submitter_name: str
    submitter_email: Optional[str] = None

    # Submission details
    submitted_at: datetime
    proposal_no: str

    # Auto-complete (always)
    auto_complete: bool = True
    status: Literal["completed"] = "completed"

    # Display
    icon: str = "📝"
    color: str = "green"

    # Description template
    @property
    def description(self) -> str:
        return f"Proposal {self.proposal_no} submitted by {self.submitter_name}"

    # UI helpers
    @property
    def display_name(self) -> str:
        return f"{self.icon} {self.name}"
```

---

### Phase 2: Update Resolution Service (Week 1)

**File:** `capex_workflow_resolution_service.py`

**Changes:**
```python
from core_platform.entities.workflow.steps import (
    InitiatorStepConfig,
    ApprovalStepConfig,
    CrossUtilApprovalStepConfig
)

def _generate_workflow_definition(...):
    steps = []

    # Create typed initiator step
    from core_platform.repositories.core.user import UserRepository
    user_repo = UserRepository(self.session)
    submitter = await user_repo.get_by_id(proposal.submitted_by)

    initiator_step = InitiatorStepConfig(
        assigned_to=[proposal.submitted_by],
        submitter_name=f"{submitter.first_name} {submitter.last_name}",
        submitter_email=submitter.email,
        submitted_at=proposal.submitted_at or datetime.now(),
        proposal_no=proposal.proposal_no
    )

    steps.append(initiator_step.dict())  # Convert to dict for JSON storage

    # Create typed approval steps
    for level in approval_levels:
        approval_step = ApprovalStepConfig(
            id=f"approval_level_{level['level']}",
            name=f"{level['role']} Approval",
            assigned_to_type="business_role",
            assigned_to_business_role=level['role'],
            level=level['level'],
            level_order=level['level']
        )

        steps.append(approval_step.dict())

    return {"step_groups": [{"steps": steps}]}
```

---

### Phase 3: Update Submission Service (Week 2)

**File:** `workflow_submission_service.py`

**Changes:**
```python
def _create_step_runs(...):
    for step in workflow_steps:
        # Parse step config based on type
        step_type = step.get('type')

        if step_type == 'initiator':
            # Initiator step - use assigned_to directly
            config = InitiatorStepConfig(**step)
            assigned_to = [str(uid) for uid in config.assigned_to]
            step_name_display = config.display_name

        elif step_type == 'approval':
            # Approval step - resolve based on assigned_to_type
            config = ApprovalStepConfig(**step)

            if config.assigned_to_type == "user":
                assigned_to = [str(uid) for uid in config.assigned_to]

            elif config.assigned_to_type == "role":
                # Resolve users with this role
                assigned_to = await self._resolve_users_by_role(
                    config.assigned_to_role
                )

            elif config.assigned_to_type == "business_role":
                # Resolve users with this business role
                assigned_to = await self._resolve_users_by_business_role(
                    config.assigned_to_business_role
                )

        # Create StepRun with resolved assignments
        step_run = StepRun(
            step_type=config.type,
            status=config.status,
            context={
                'step_config': config.dict(),  # Full typed config
                'assigned_to': assigned_to,
                'assigned_to_type': config.assigned_to_type
            }
        )
```

---

## Assignment Strategy

### Option 1: Store Type + Flexible Field

```python
# StepRun context:
{
  "assigned_to_type": "business_role",  # Type indicator
  "assigned_to_business_role": "CFO",   # Source
  "assigned_to": ["user-1", "user-2"]   # Resolved users
}
```

**Pros:**
- ✅ Shows original intent (business_role)
- ✅ Shows resolved users
- ✅ Can re-resolve if needed

**Cons:**
- ⚠️ Redundant data

---

### Option 2: Single assigned_to with Metadata

```python
# StepRun:
assigned_to = ["user-1", "user-2"]  # Resolved users

# StepRun context:
{
  "assignment_source": {
    "type": "business_role",
    "value": "CFO",
    "resolved_at": "2025-11-04T09:32:16Z"
  }
}
```

**Pros:**
- ✅ Clear assignment (always user IDs)
- ✅ Metadata preserves source
- ✅ No redundancy

**Cons:**
- ⚠️ Slightly more complex queries

---

## Recommended Approach (Hybrid)

### Step Definition (in WorkflowDefinition.definition)

```json
{
  "id": "initiator_submit",
  "type": "initiator",
  "assigned_to_type": "user",
  "assigned_to": ["3e737000-b486-4056-8e2f-b8c1a085d020"],
  "submitter_name": "Roja Rani",
  "submitter_email": "roja@example.com",
  "submitted_at": "2025-11-04T09:32:16Z",
  "proposal_no": "CEO_OFFICE-2025-001",
  "status": "completed"
}
```

### StepRun (in Database)

```python
StepRun(
    step_id="initiator_submit",
    step_name="Initiator: Submit Proposal",
    step_type="initiator",  # Typed
    status="completed",     # From definition

    # Assignment (resolved users)
    context={
        "step_config": {...},  # Full definition
        "assigned_to_type": "user",
        "assigned_to": ["3e737000-b486-4056-8e2f-b8c1a085d020"],
        "assigned_to_details": {
            "submitter_name": "Roja Rani",
            "submitter_email": "roja@example.com"
        }
    }
)
```

---

## Benefits

### For Backend

✅ **Type Safety:** Pydantic validation
✅ **Clear Schema:** Each step type has defined fields
✅ **Easier Testing:** Mock specific step types
✅ **Better Errors:** Validation fails early

### For Frontend

✅ **Predictable Data:** Know exactly what fields exist
✅ **Type Safety:** TypeScript types from schemas
✅ **Better UI:** Different renderers per step type
✅ **Icon/Color:** Consistent visual language

### For Operations

✅ **Clear Assignment:** Always know who's responsible
✅ **Audit Trail:** See original vs resolved
✅ **Re-resolution:** Can re-resolve roles if needed
✅ **Debugging:** Clear step intent

---

## Implementation Steps

### Step 1: Define Step Type Classes (This Sprint)

```bash
# Create:
core_platform/entities/workflow/steps/
├─> base_step.py
├─> initiator_step.py
├─> approval_step.py
└─> __init__.py
```

### Step 2: Update Resolution Service (This Sprint)

- Use `InitiatorStepConfig` for first step
- Use `ApprovalStepConfig` for approval steps
- Resolve submitter name upfront
- Include in step definition

### Step 3: Update Submission Service (This Sprint)

- Parse typed step configs
- Extract status from config (respect 'completed')
- Extract assigned_to based on type
- Store full config in context

### Step 4: Update Frontend (Next Sprint)

- Type-safe step interfaces
- Step type renderers
- Assignment display logic

---

## Quick Fix for Current Issue

For now, we can do a minimal fix:

```python
# In capex_workflow_resolution_service.py:
async def _generate_workflow_definition(...):
    # Get submitter name
    from core_platform.repositories.core.user import UserRepository
    user_repo = UserRepository(self.session)
    submitter = await user_repo.get_by_id(proposal.submitted_by)
    submitter_name = f"{submitter.first_name} {submitter.last_name}" if submitter else "Unknown"

    steps.append({
        "id": "initiator_submit",
        "name": "Initiator: Submit Proposal",
        "type": "system",  # Or change to "initiator"
        "assigned_to_type": "user",  # NEW
        "assigned_to": [str(proposal.submitted_by)],  # NEW
        "submitter_name": submitter_name,  # NEW
        "status": "completed",
        "metadata": {
            "auto_completed": True,
            "proposal_no": proposal.proposal_no,
            "amount": float(proposal.amount),
            "submitter_name": submitter_name  # NEW
        }
    })
```

---

## Decision Points

### 1. Do we implement full type system now or quick fix?

**Quick Fix (1 hour):**
- Add `assigned_to` to initiator step definition
- Add `submitter_name` to metadata
- Frontend displays name from metadata

**Full Type System (1 week):**
- Create Pydantic step type classes
- Update all services to use typed configs
- Generate TypeScript types for frontend
- Better long-term, more work upfront

### 2. What should assigned_to contain for initiator step?

**Option A: Submitter user ID**
```json
"assigned_to": ["3e737000-b486-4056-8e2f-b8c1a085d020"]
```

**Option B: Empty (no assignment needed)**
```json
"assigned_to": []  // Auto-completed, no action needed
```

**Recommendation:** Option A - Shows who submitted, consistent with approval steps

### 3. Should we change type from "system" to "initiator"?

**Pros of "initiator":**
- ✅ More descriptive
- ✅ Semantically correct
- ✅ Distinct from other system steps

**Pros of "system":**
- ✅ Already in valid types list
- ✅ No migration needed

**Recommendation:** Use "initiator" (add to valid types)

---

## Your Choice

What would you like to do?

1. **Quick fix (1 hour):** Add assigned_to + submitter_name to initiator step
2. **Full type system (1 week):** Implement proper step type classes
3. **Hybrid (2 days):** Add step type classes but don't refactor everything yet

I recommend starting with **Quick Fix** today, then plan **Full Type System** for next sprint. What do you think?

