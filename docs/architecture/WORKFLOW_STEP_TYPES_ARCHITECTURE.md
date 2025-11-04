# Workflow Step Types - Entity-Agnostic Architecture

**Date:** 2025-11-04  
**Status:** 🎨 Design Phase  
**Priority:** High  
**Scope:** All Playbooks (CapEx, Procurement, Contracts, HR, etc.)

---

## Design Principles

1. **Entity-Agnostic:** Works for any entity type (Proposal, PO, Contract, Leave Request, etc.)
2. **Type-Safe:** Pydantic models with validation
3. **Workflow Builder Compatible:** JSON-serializable, UI-friendly
4. **Assignment Flexible:** User, Role, Business Role, Dynamic Resolution
5. **Extensible:** Easy to add new step types
6. **Backward Compatible:** Works with existing workflows

---

## Core Step Type Hierarchy

```
BaseStepConfig (Abstract)
  ├─> Properties: id, name, type, status
  ├─> Assignment: assigned_to_type, assigned_to
  └─> Display: icon, color, description
  
├─> TriggerStep (Entity Submission)
│   ├─> Shows who initiated the workflow
│   ├─> Generic: Works for any entity
│   ├─> Auto-completed (status='completed')
│   └─> Examples: "Proposal Submitted", "PO Created", "Contract Submitted"
│
├─> ApprovalStep (Human Approval)
│   ├─> Requires human decision
│   ├─> Assignment types: user, role, business_role, dynamic
│   ├─> Status: pending → approved/rejected
│   └─> Examples: "HOD Approval", "CFO Approval", "Legal Review"
│
├─> AutomationStep (System Action)
│   ├─> Auto-executed by system
│   ├─> Examples: "Budget Check", "Validate Contract Terms", "Send Notification"
│   └─> No human assignment
│
├─> ConditionalStep (Branching)
│   ├─> Evaluates condition, routes to next steps
│   ├─> Examples: "Check Amount > 10L", "Priority = Critical?"
│   └─> No human assignment
│
└─> ParallelGroupStep (Concurrent Execution)
    ├─> Contains child steps executed in parallel
    └─> Examples: "Multi-department approvals", "Parallel reviews"
```

---

## 1. TriggerStep (Generic Entity Submission)

### Purpose
Shows who initiated the workflow, regardless of entity type.

### Schema

```python
from pydantic import BaseModel, Field
from typing import Literal, Optional, Dict, Any
from uuid import UUID
from datetime import datetime

class TriggerStepConfig(BaseModel):
    """
    Trigger step - Shows who initiated the workflow.
    
    Entity-agnostic: Works for any entity type.
    Always auto-completed with status='completed'.
    """
    
    # Step identification
    id: str = Field(default="trigger_submit", description="Step ID")
    name: str = Field(description="Display name (e.g., 'Proposal Submitted')")
    type: Literal["trigger"] = "trigger"
    
    # Assignment (always the submitter/initiator)
    assigned_to_type: Literal["user"] = "user"
    assigned_to: list[UUID] = Field(description="Initiator user ID(s)")
    
    # Entity context (generic)
    entity_type: str = Field(description="Entity type (e.g., 'CapExProposal', 'PurchaseOrder')")
    entity_id: UUID = Field(description="Entity ID")
    entity_number: str = Field(description="Entity number for display (e.g., 'CAPEX-2025-001')")
    
    # Initiator details
    initiator_name: str = Field(description="Full name of initiator")
    initiator_email: Optional[str] = None
    
    # Timing
    triggered_at: datetime = Field(description="When workflow was triggered")
    
    # Auto-complete (always)
    auto_complete: bool = True
    status: Literal["completed"] = "completed"
    
    # Display
    icon: str = "🚀"
    color: str = "green"
    
    # Metadata (extensible)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    @property
    def description(self) -> str:
        """Generate human-readable description."""
        return f"{self.entity_number} submitted by {self.initiator_name}"
    
    @property
    def display_name(self) -> str:
        """Display name with icon."""
        return f"{self.icon} {self.name}"
    
    class Config:
        json_schema_extra = {
            "examples": [
                {
                    "id": "trigger_submit",
                    "name": "Proposal Submitted",
                    "type": "trigger",
                    "entity_type": "CapExProposal",
                    "entity_id": "uuid",
                    "entity_number": "CAPEX-2025-001",
                    "initiator_name": "Roja Rani",
                    "initiator_email": "roja@example.com",
                    "triggered_at": "2025-11-04T09:32:16Z",
                    "assigned_to": ["user-uuid"]
                }
            ]
        }
```

### Usage Examples

**CapEx Proposal:**
```python
trigger_step = TriggerStepConfig(
    name="Proposal Submitted",
    entity_type="CapExProposal",
    entity_id=proposal.id,
    entity_number=proposal.proposal_no,  # "CAPEX-2025-001"
    initiator_name="Roja Rani",
    initiator_email="roja@example.com",
    triggered_at=proposal.submitted_at,
    assigned_to=[proposal.submitted_by]
)
```

**Purchase Order:**
```python
trigger_step = TriggerStepConfig(
    name="Purchase Order Created",
    entity_type="PurchaseOrder",
    entity_id=po.id,
    entity_number=po.po_number,  # "PO-2025-001"
    initiator_name="Roja Rani",
    triggered_at=po.created_at,
    assigned_to=[po.created_by]
)
```

**Contract:**
```python
trigger_step = TriggerStepConfig(
    name="Contract Submitted for Review",
    entity_type="Contract",
    entity_id=contract.id,
    entity_number=contract.contract_number,  # "CONT-2025-001"
    initiator_name="Roja Rani",
    triggered_at=contract.submitted_at,
    assigned_to=[contract.submitted_by]
)
```

---

## 2. ApprovalStep (Human Approval)

### Purpose
Requires human decision, supports multiple assignment strategies.

### Schema

```python
class AssignmentType(str, Enum):
    """How approvers are assigned."""
    USER = "user"  # Specific users by ID
    ROLE = "role"  # Users with system role (e.g., 'admin', 'hod')
    BUSINESS_ROLE = "business_role"  # Users with business role (e.g., 'CFO', 'Legal Head')
    DYNAMIC = "dynamic"  # Resolved at runtime (e.g., entity owner, department head)


class ApprovalStepConfig(BaseModel):
    """
    Approval step - Requires human decision.
    
    Supports multiple assignment strategies for flexibility.
    """
    
    # Step identification
    id: str
    name: str  # e.g., "HOD Approval", "CFO Approval"
    type: Literal["approval"] = "approval"
    
    # Assignment strategy
    assigned_to_type: AssignmentType
    
    # Assignment targets (ONE of these will be populated based on type)
    assigned_to_users: Optional[list[UUID]] = None  # If type=USER
    assigned_to_role: Optional[str] = None  # If type=ROLE (e.g., "hod")
    assigned_to_business_role: Optional[str] = None  # If type=BUSINESS_ROLE (e.g., "CFO")
    assigned_to_dynamic: Optional[str] = None  # If type=DYNAMIC (e.g., "entity.created_by", "entity.department.head")
    
    # Approval level (for ordering)
    level: int = Field(description="Approval level (1, 2, 3, ...)")
    level_order: int = Field(description="Order within level")
    
    # SLA
    sla_hours: Optional[int] = 72
    
    # Status
    status: Literal["pending", "in_progress", "completed", "approved", "rejected"] = "pending"
    
    # Decision logic
    decision_type: Literal["any", "all", "majority"] = "any"  # If multiple approvers
    
    # Display
    icon: str = "✅"
    color: str = "blue"
    
    # Metadata
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    @property
    def description(self) -> str:
        """Generate human-readable description."""
        if self.assigned_to_type == AssignmentType.BUSINESS_ROLE:
            return f"Approval required from {self.assigned_to_business_role}"
        elif self.assigned_to_type == AssignmentType.ROLE:
            return f"Approval required from {self.assigned_to_role}"
        else:
            return f"Approval required at level {self.level}"
```

### Assignment Resolution Flow

```python
# At workflow definition time (resolution service):
approval_step = ApprovalStepConfig(
    id="cfo_approval",
    name="CFO Approval",
    assigned_to_type=AssignmentType.BUSINESS_ROLE,
    assigned_to_business_role="CFO",
    level=2
)

# At workflow submission time (submission service):
if approval_step.assigned_to_type == AssignmentType.BUSINESS_ROLE:
    # Resolve users with this business role
    users = await business_role_repo.get_users_by_role(
        role=approval_step.assigned_to_business_role,
        workspace_id=workspace_id
    )
    assigned_to = [str(u.id) for u in users]

elif approval_step.assigned_to_type == AssignmentType.ROLE:
    # Resolve users with system role
    users = await user_repo.get_users_by_role_slug(
        role_slug=approval_step.assigned_to_role,
        workspace_id=workspace_id
    )
    assigned_to = [str(u.id) for u in users]

elif approval_step.assigned_to_type == AssignmentType.USER:
    # Direct user assignment
    assigned_to = [str(uid) for uid in approval_step.assigned_to_users]

elif approval_step.assigned_to_type == AssignmentType.DYNAMIC:
    # Resolve dynamically from entity
    assigned_to = await resolve_dynamic_assignment(
        entity, approval_step.assigned_to_dynamic
    )
    # Example: "entity.department.head" → Get department.head_id

# Store in StepRun
step_run.context = {
    'step_config': approval_step.dict(),
    'assignment_source': {
        'type': approval_step.assigned_to_type,
        'value': approval_step.assigned_to_business_role,  # Original
        'resolved_to': assigned_to,  # Resolved user IDs
        'resolved_at': datetime.now().isoformat()
    }
}
```

---

## 3. Generic Step Type Registry

To make it work with workflow builder, we need a registry:

```python
# core_platform/entities/workflow/steps/registry.py

from typing import Dict, Type, Union
from .base_step import BaseStepConfig
from .trigger_step import TriggerStepConfig
from .approval_step import ApprovalStepConfig
from .automation_step import AutomationStepConfig
from .conditional_step import ConditionalStepConfig

# Step type registry
STEP_TYPE_REGISTRY: Dict[str, Type[BaseStepConfig]] = {
    "trigger": TriggerStepConfig,
    "approval": ApprovalStepConfig,
    "automation": AutomationStepConfig,
    "conditional": ConditionalStepConfig,
    "notification": NotificationStepConfig,
    "parallel_group": ParallelGroupStepConfig,
}


def parse_step_config(step_dict: dict) -> BaseStepConfig:
    """
    Parse a step dict into appropriate typed config.
    
    Args:
        step_dict: Step configuration dict
        
    Returns:
        Typed step config (TriggerStepConfig, ApprovalStepConfig, etc.)
        
    Raises:
        ValueError: If step type is unknown or validation fails
    """
    step_type = step_dict.get("type")
    
    if step_type not in STEP_TYPE_REGISTRY:
        raise ValueError(f"Unknown step type: {step_type}")
    
    step_class = STEP_TYPE_REGISTRY[step_type]
    return step_class(**step_dict)


def validate_workflow_definition(definition: dict) -> list[BaseStepConfig]:
    """
    Validate entire workflow definition.
    
    Returns:
        List of validated, typed step configs
    """
    steps = []
    for group in definition.get("step_groups", []):
        for step_dict in group.get("steps", []):
            typed_step = parse_step_config(step_dict)
            steps.append(typed_step)
    
    return steps
```

---

## Entity-Agnostic Design

### Generic TriggerStep (Works for All Entities)

```python
class TriggerStepConfig(BaseModel):
    """
    Workflow trigger step - entity-agnostic.
    
    Shows who/what initiated the workflow for ANY entity type.
    
    Usage:
    - CapEx Proposal: "Proposal Submitted by Roja Rani"
    - Purchase Order: "PO Created by Procurement Team"
    - Contract: "Contract Submitted for Review by Legal"
    - Leave Request: "Leave Requested by Employee"
    - Invoice: "Invoice Submitted for Approval"
    """
    
    # Step meta
    id: str = "trigger_submit"
    name: str  # Entity-specific (set by playbook)
    type: Literal["trigger"] = "trigger"
    
    # Entity reference (generic)
    entity_type: str = Field(
        description="Entity type (CapExProposal, PurchaseOrder, Contract, etc.)"
    )
    entity_id: UUID
    entity_number: str = Field(
        description="Human-readable ID (CAPEX-2025-001, PO-2025-001, etc.)"
    )
    entity_name: Optional[str] = Field(
        default=None,
        description="Entity title/name if applicable"
    )
    
    # Initiator (generic)
    initiator_id: UUID = Field(description="User who initiated")
    initiator_name: str
    initiator_email: Optional[str] = None
    initiator_role: Optional[str] = None  # Their role at time of submission
    
    # Trigger context
    trigger_type: Literal["manual", "auto", "scheduled"] = "manual"
    triggered_at: datetime
    trigger_reason: Optional[str] = None  # Why workflow started
    
    # Assignment (for display/audit)
    assigned_to_type: Literal["user"] = "user"
    assigned_to: list[UUID]  # Same as initiator_id (for consistency)
    
    # Auto-complete
    auto_complete: bool = True
    status: Literal["completed"] = "completed"
    
    # Display (playbook can customize)
    icon: str = "🚀"
    color: str = "green"
    
    # Extensible metadata
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    @property
    def description(self) -> str:
        """Entity-specific description."""
        base = f"{self.entity_number}"
        if self.entity_name:
            base += f" ({self.entity_name})"
        return f"{base} submitted by {self.initiator_name}"
    
    class Config:
        json_schema_extra = {
            "examples": [
                {
                    "id": "trigger_submit",
                    "name": "Proposal Submitted",
                    "type": "trigger",
                    "entity_type": "CapExProposal",
                    "entity_id": "uuid",
                    "entity_number": "CAPEX-2025-001",
                    "entity_name": "Airport Expansion Project",
                    "initiator_id": "user-uuid",
                    "initiator_name": "Roja Rani",
                    "initiator_email": "roja@example.com",
                    "triggered_at": "2025-11-04T09:32:16Z",
                    "assigned_to": ["user-uuid"]
                }
            ]
        }
```

---

## Assignment Type Design (Flexible)

### Assignment Type Enum

```python
class AssignmentType(str, Enum):
    """How step assignees are determined."""
    
    USER = "user"
    """Direct user assignment by ID."""
    
    ROLE = "role"
    """System role (admin, hod, manager, etc.)."""
    
    BUSINESS_ROLE = "business_role"
    """Domain-specific role (CFO, Legal Head, CTO, etc.)."""
    
    DYNAMIC = "dynamic"
    """Resolved at runtime from entity properties."""
    
    NONE = "none"
    """No assignment (auto-executed steps)."""
```

### Dynamic Assignment Examples

```python
# Examples of dynamic assignment paths:
assigned_to_dynamic = "entity.created_by"  # Creator
assigned_to_dynamic = "entity.department.head"  # Department head
assigned_to_dynamic = "entity.project.owner"  # Project owner
assigned_to_dynamic = "entity.vendor.account_manager"  # Vendor AM

# Resolution at runtime:
def resolve_dynamic_assignment(entity, path: str) -> list[UUID]:
    """
    Resolve dynamic assignment from entity properties.
    
    Args:
        entity: The entity being processed
        path: Dot-notation path (e.g., "entity.department.head")
    
    Returns:
        List of user IDs
    """
    parts = path.split('.')
    current = entity
    
    for part in parts[1:]:  # Skip 'entity' prefix
        current = getattr(current, part)
        if current is None:
            return []
    
    # Handle both single user and list
    if isinstance(current, list):
        return [str(u.id) for u in current]
    else:
        return [str(current.id)] if hasattr(current, 'id') else [str(current)]
```

---

## Workflow Builder Integration

### Step Type Palette (UI)

```typescript
// Frontend: Step types available in workflow builder

const STEP_TYPE_PALETTE = [
  {
    type: "trigger",
    name: "Workflow Trigger",
    icon: "🚀",
    category: "System",
    description: "Shows who initiated the workflow",
    configurable: false,  // Auto-generated
    alwaysFirst: true
  },
  {
    type: "approval",
    name: "Approval Step",
    icon: "✅",
    category: "Human Tasks",
    description: "Requires human approval decision",
    configurable: true,
    assignmentTypes: ["user", "role", "business_role", "dynamic"]
  },
  {
    type: "automation",
    name: "Automation Step",
    icon: "⚙️",
    category: "System",
    description: "Auto-executed system action",
    configurable: true,
    assignmentTypes: ["none"]
  },
  {
    type: "conditional",
    name: "Conditional Branch",
    icon: "🔀",
    category: "Logic",
    description: "Branching based on conditions",
    configurable: true
  }
];
```

### Workflow Builder: Step Configuration Panel

```tsx
// When user adds an Approval Step:

<StepConfigPanel stepType="approval">
  <FormField>
    <Label>Step Name</Label>
    <Input value={config.name} onChange={...} />
  </FormField>
  
  <FormField>
    <Label>Assignment Type</Label>
    <Select value={config.assigned_to_type}>
      <Option value="user">Specific Users</Option>
      <Option value="role">System Role</Option>
      <Option value="business_role">Business Role</Option>
      <Option value="dynamic">Dynamic (from entity)</Option>
    </Select>
  </FormField>
  
  {config.assigned_to_type === "user" && (
    <FormField>
      <Label>Assign To Users</Label>
      <UserMultiSelect value={config.assigned_to_users} />
    </FormField>
  )}
  
  {config.assigned_to_type === "role" && (
    <FormField>
      <Label>System Role</Label>
      <Select value={config.assigned_to_role}>
        <Option value="admin">Admin</Option>
        <Option value="hod">Head of Department</Option>
        <Option value="manager">Manager</Option>
      </Select>
    </FormField>
  )}
  
  {config.assigned_to_type === "business_role" && (
    <FormField>
      <Label>Business Role</Label>
      <Select value={config.assigned_to_business_role}>
        <Option value="CFO">CFO</Option>
        <Option value="CTO">CTO</Option>
        <Option value="Legal_Head">Legal Head</Option>
      </Select>
    </FormField>
  )}
  
  {config.assigned_to_type === "dynamic" && (
    <FormField>
      <Label>Dynamic Path</Label>
      <Input 
        placeholder="entity.department.head"
        value={config.assigned_to_dynamic}
      />
      <HelpText>
        Use dot notation to reference entity properties.
        Examples: entity.created_by, entity.department.head
      </HelpText>
    </FormField>
  )}
</StepConfigPanel>
```

---

## Backend Integration

### Resolution Service (Playbook-Specific)

Each playbook has its own resolution service that creates typed steps:

```python
# CapExWorkflowResolutionService
from core_platform.entities.workflow.steps import TriggerStepConfig, ApprovalStepConfig

async def _generate_workflow_definition(self, proposal, matrix, ...):
    steps = []
    
    # 1. Create trigger step (entity-specific)
    submitter = await self._get_user(proposal.submitted_by)
    
    trigger_step = TriggerStepConfig(
        name="Proposal Submitted",  # CapEx-specific
        entity_type="CapExProposal",
        entity_id=proposal.id,
        entity_number=proposal.proposal_no,
        entity_name=proposal.name,
        initiator_id=proposal.submitted_by,
        initiator_name=f"{submitter.first_name} {submitter.last_name}",
        initiator_email=submitter.email,
        triggered_at=proposal.submitted_at or datetime.now(),
        assigned_to=[proposal.submitted_by],
        metadata={
            "amount": float(proposal.amount),
            "category": proposal.category,
            "department": proposal.department_id
        }
    )
    
    steps.append(trigger_step.dict())  # Pydantic → dict for JSON
    
    # 2. Create approval steps from matrix
    for level in approval_levels:
        approval_step = ApprovalStepConfig(
            id=f"approval_level_{level['level']}",
            name=f"{level['role']} Approval",
            assigned_to_type=AssignmentType.BUSINESS_ROLE,
            assigned_to_business_role=level['role'],  # "HOD", "CFO", etc.
            level=level['level'],
            level_order=level['level'],
            sla_hours=level.get('sla_hours', 72)
        )
        
        steps.append(approval_step.dict())
    
    return {"step_groups": [{"steps": steps}]}
```

---

### Submission Service (Generic)

```python
# workflow_submission_service.py
from core_platform.entities.workflow.steps import parse_step_config

async def _create_step_runs(self, workflow_def, workflow_run, proposal, ...):
    workflow_steps = workflow_def.definition['step_groups'][0]['steps']
    
    for step_dict in workflow_steps:
        # Parse to typed config
        try:
            step_config = parse_step_config(step_dict)
        except ValidationError as e:
            logger.error(f"Invalid step config: {e}")
            continue
        
        # Resolve assignment based on type
        if step_config.type == "trigger":
            # Trigger step - use assigned_to directly
            assigned_to = [str(uid) for uid in step_config.assigned_to]
            initial_status = "completed"
            
        elif step_config.type == "approval":
            # Approval step - resolve based on assignment type
            assigned_to = await self._resolve_approval_assignment(
                step_config, proposal, workspace_id
            )
            initial_status = "pending"
        
        # Create StepRun
        step_run = StepRun(
            step_id=step_config.id,
            step_name=step_config.name,
            step_type=step_config.type,
            status=initial_status,
            context={
                'step_config': step_config.dict(),  # Full typed config
                'assigned_to': assigned_to,
                'assignment_metadata': {
                    'type': step_config.assigned_to_type,
                    'source': getattr(step_config, f'assigned_to_{step_config.assigned_to_type}', None)
                }
            }
        )
        
        self.session.add(step_run)
```

---

## File Structure

```
core_platform/entities/workflow/steps/
├─> __init__.py
│   ├─> Exports all step types
│   └─> Exports registry + helpers
│
├─> base_step.py
│   └─> BaseStepConfig (abstract)
│       ├─> Common fields: id, name, type, status
│       ├─> Assignment fields: assigned_to_type, assigned_to
│       └─> Display fields: icon, color, description
│
├─> assignment_types.py
│   └─> AssignmentType enum
│   └─> Dynamic assignment resolver
│
├─> trigger_step.py
│   └─> TriggerStepConfig
│       ├─> Entity-agnostic trigger
│       └─> Always auto-completed
│
├─> approval_step.py
│   └─> ApprovalStepConfig
│       ├─> Flexible assignment (user/role/business_role/dynamic)
│       └─> Approval-specific fields
│
├─> automation_step.py
│   └─> AutomationStepConfig
│       ├─> System-executed steps
│       └─> Examples: budget_check, send_email, update_status
│
├─> conditional_step.py
│   └─> ConditionalStepConfig
│       ├─> Branching logic
│       └─> Condition expressions
│
├─> notification_step.py
│   └─> NotificationStepConfig
│       ├─> Send notifications
│       └─> Email/Slack/SMS
│
└─> registry.py
    └─> STEP_TYPE_REGISTRY
    └─> parse_step_config()
    └─> validate_workflow_definition()
```

---

## Implementation Plan (1 Week)

### Day 1: Foundation
- [ ] Create `base_step.py` with BaseStepConfig
- [ ] Create `assignment_types.py` with AssignmentType enum
- [ ] Create `registry.py` with step type registry
- [ ] Unit tests for base classes

### Day 2: Core Step Types
- [ ] Implement `TriggerStepConfig` (entity-agnostic)
- [ ] Implement `ApprovalStepConfig` (flexible assignment)
- [ ] Implement `AutomationStepConfig`
- [ ] Unit tests for each type

### Day 3: Update Resolution Service
- [ ] Update `CapExWorkflowResolutionService` to use typed steps
- [ ] Fetch user details for trigger step
- [ ] Create approval steps with business roles
- [ ] Integration tests

### Day 4: Update Submission Service
- [ ] Update `WorkflowSubmissionService` to parse typed steps
- [ ] Implement assignment resolution logic
- [ ] Handle each step type appropriately
- [ ] Integration tests

### Day 5: Workflow Builder Integration
- [ ] Update workflow builder to support step types
- [ ] Step type palette in UI
- [ ] Configuration panels per type
- [ ] Validation on save

### Day 6: Generate TypeScript Types
- [ ] Generate TS types from Pydantic models
- [ ] Update frontend contracts
- [ ] Update UI components

### Day 7: Testing & Documentation
- [ ] End-to-end testing
- [ ] Update all documentation
- [ ] Migration guide
- [ ] API documentation

---

## Benefits

### For All Playbooks

✅ **Reusable:** Same step types for CapEx, Procurement, Contracts, HR  
✅ **Consistent:** Uniform workflow experience across playbooks  
✅ **Maintainable:** Change once, applies everywhere  

### For Workflow Builder

✅ **Type-Safe:** Validation at design time  
✅ **User-Friendly:** Clear step type options  
✅ **Flexible:** Support all assignment strategies  

### For Runtime

✅ **Predictable:** Always know step structure  
✅ **Debuggable:** Clear step intent and assignment  
✅ **Auditable:** Complete trail with typed data  

---

## Example: Complete CapEx Approval Workflow

```python
{
  "step_groups": [{
    "steps": [
      {
        # Step 1: Trigger (auto-completed)
        "type": "trigger",
        "entity_type": "CapExProposal",
        "entity_number": "CAPEX-2025-001",
        "initiator_name": "Roja Rani",
        "assigned_to": ["user-uuid"],
        "status": "completed"
      },
      {
        # Step 2: HOD Approval
        "type": "approval",
        "name": "HOD Approval",
        "assigned_to_type": "business_role",
        "assigned_to_business_role": "HOD",
        "level": 1,
        "status": "pending"
      },
      {
        # Step 3: CFO Approval
        "type": "approval",
        "name": "CFO Approval",
        "assigned_to_type": "business_role",
        "assigned_to_business_role": "CFO",
        "level": 2,
        "status": "pending"
      },
      {
        # Step 4: Budget Allocation (automation)
        "type": "automation",
        "name": "Allocate Budget",
        "action": "budget.allocate",
        "assigned_to_type": "none",
        "auto_execute": true
      }
    ]
  }]
}
```

---

## Migration Strategy

### Backward Compatibility

```python
# Support both old and new formats:

def parse_step_config(step_dict: dict) -> BaseStepConfig:
    """Parse step with backward compatibility."""
    
    step_type = step_dict.get("type")
    
    # New format: Use registry
    if step_type in STEP_TYPE_REGISTRY:
        return STEP_TYPE_REGISTRY[step_type](**step_dict)
    
    # Old format: Convert to new format
    if step_type == "system" and step_dict.get("id") == "initiator_submit":
        # Convert old initiator to new trigger
        return TriggerStepConfig(
            entity_type=step_dict.get("entity_type", "CapExProposal"),
            entity_id=step_dict.get("entity_id"),
            # ... map old fields to new
        )
    
    # Fallback: Use generic step
    return GenericStepConfig(**step_dict)
```

---

## Open Questions

1. **Should trigger step be auto-added by system or user-defined?**
   - **Recommendation:** Auto-added by resolution service (always first)

2. **How to handle cross-util steps?**
   - **Option A:** Separate type (`cross_util_approval`)
   - **Option B:** Extend `ApprovalStep` with `is_cross_util` flag
   - **Recommendation:** Option A (clearer intent)

3. **Dynamic assignment - how flexible?**
   - **Simple:** Just dot notation (`entity.department.head`)
   - **Complex:** Support functions (`entity.department.head || entity.created_by`)
   - **Recommendation:** Start simple, add complexity later

4. **Should step types be extensible by playbooks?**
   - **Yes:** Allow custom step types via registry
   - **No:** Fixed set of core types
   - **Recommendation:** Yes, but require base class

---

## Decision Needed

What would you like to do?

1. **Review/refine this design** before implementation
2. **Start implementation** with this design
3. **Simplify** - fewer step types to start
4. **Add more** - what's missing?

Let me know your thoughts, and I'll proceed accordingly!

