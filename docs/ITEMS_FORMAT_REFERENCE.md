# Items Format - Developer Reference

**Quick reference guide for the new unified `items` format**

---

## TL;DR

**OLD**: Workflows had separate `step_groups` and `steps` fields
**NEW**: Workflows have a single `items` field that can contain Steps OR StepGroups

---

## Core Concept

```python
# items is a polymorphic list
items: List[Union[Step, StepGroup]]

# Each item can be:
# 1. A direct Step
# 2. A StepGroup (containing multiple steps)
```

---

## Data Model

### WorkflowDefinition (New)

```python
@dataclass
class WorkflowDefinition:
    name: str
    description: str
    version: str = "1.0.0"
    items: List[Union[Step, StepGroup]] = field(default_factory=list)

    def get_all_steps(self) -> List[Step]:
        """Flatten all steps from all items"""
        all_steps = []
        for item in self.items:
            if isinstance(item, Step):
                all_steps.append(item)
            elif isinstance(item, StepGroup):
                all_steps.extend(item.steps)
        return all_steps
```

### Example Workflow

```python
workflow = WorkflowDefinition(
    name="CapEx Approval",
    description="Multi-level approval workflow",
    items=[
        # Item 1: A StepGroup
        StepGroup(
            id="group-approvals",
            name="Approval Chain",
            steps=[
                Step(id="dept-hod", ...),
                Step(id="ceo", ...),
            ]
        ),
        # Item 2: A direct Step
        Step(id="final-notification", ...),
    ]
)
```

---

## JSON Format

### Workflow Definition

```json
{
  "name": "CapEx Approval Workflow",
  "description": "Standard approval process",
  "version": "1.0.0",
  "items": [
    {
      "id": "group-1",
      "name": "Department Approvals",
      "execution_type": "sequential",
      "steps": [
        {
          "id": "step-1",
          "name": "HOD Approval",
          "type": "approval",
          "agent_type": "approval_agent"
        }
      ]
    },
    {
      "id": "step-2",
      "name": "Notification",
      "type": "notification",
      "agent_type": "notification_agent"
    }
  ]
}
```

---

## Common Patterns

### Pattern 1: Iterate Over All Steps

```python
# ✅ CORRECT - Use get_all_steps()
for step in workflow.get_all_steps():
    print(f"Step: {step.name}")

# ❌ WRONG - Don't access step_groups
for group in workflow.step_groups:  # AttributeError!
    for step in group.steps:
        print(step.name)
```

### Pattern 2: Check Item Type

```python
for item in workflow.items:
    if isinstance(item, StepGroup):
        # It's a group
        print(f"Group: {item.name}, Steps: {len(item.steps)}")
        for step in item.steps:
            process_step(step)
    elif isinstance(item, Step):
        # It's a direct step
        print(f"Direct Step: {item.name}")
        process_step(item)
```

### Pattern 3: Find a Specific Step

```python
def find_step(workflow: WorkflowDefinition, step_id: str) -> Optional[Step]:
    """Find step by ID in workflow items"""
    for item in workflow.items:
        if isinstance(item, Step) and item.id == step_id:
            return item
        elif isinstance(item, StepGroup):
            for step in item.steps:
                if step.id == step_id:
                    return step
    return None
```

### Pattern 4: Count Steps

```python
# ✅ CORRECT - Use get_all_steps()
total_steps = len(workflow.get_all_steps())

# ❌ WRONG
total_steps = sum(len(group.steps) for group in workflow.step_groups)
```

### Pattern 5: Get First Steps

```python
def get_first_steps(workflow: WorkflowDefinition) -> List[Step]:
    """Get first executable steps"""
    if not workflow.items:
        return []

    first_item = workflow.items[0]

    if isinstance(first_item, StepGroup):
        return first_item.steps
    else:
        return [first_item]
```

---

## Migration Patterns

### From Old Code to New Code

#### Accessing Steps

```python
# OLD
for group in workflow.step_groups:
    for step in group.steps:
        process(step)

# NEW
for step in workflow.get_all_steps():
    process(step)
```

#### Creating Workflows

```python
# OLD
workflow = WorkflowDefinition(
    name="My Workflow",
    step_groups=[group1, group2],
    triggers=[...],
    metadata={...}
)

# NEW
workflow = WorkflowDefinition(
    name="My Workflow",
    items=[group1, group2]
)
```

#### Checking if Empty

```python
# OLD
if not workflow.step_groups:
    raise ValueError("No groups")

# NEW
if not workflow.items:
    raise ValueError("No items")
```

#### Counting Items

```python
# OLD
group_count = len(workflow.step_groups)

# NEW
item_count = len(workflow.items)
```

---

## API Contract Changes

### Request/Response

#### Old Format (Deprecated but still accepted)
```json
{
  "name": "Workflow",
  "step_groups": [...]
}
```

#### New Format (Preferred)
```json
{
  "name": "Workflow",
  "items": [...]
}
```

### Response Fields

```json
{
  "workflow_id": "...",
  "total_items": 2,     // ✅ NEW
  "total_steps": 5,
  "step_groups": 2      // ❌ DEPRECATED (still in some responses for backward compat)
}
```

---

## Database Schema

### workflow_runs.definition_snapshot

```sql
-- New format
{
  "name": "...",
  "description": "...",
  "version": "1.0.0",
  "items": [...]
}

-- Old format (still exists in database)
{
  "name": "...",
  "step_groups": [...],
  "steps": [...]
}
```

**Note**: Both formats work. Validator automatically converts old → new.

---

## Helper Functions Reference

### Workflow Model Methods

```python
class WorkflowDefinition:
    def get_all_steps(self) -> List[Step]:
        """Get flattened list of all steps"""

    def validate(self) -> List[str]:
        """Validate workflow structure"""

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dictionary"""

    @classmethod
    def from_dict(cls, data: Dict) -> 'WorkflowDefinition':
        """Parse from dictionary (handles both old and new formats)"""
```

### Common Helpers

```python
# Count steps in items (handles both Steps and StepGroups)
def count_steps_in_items(items: List[Dict]) -> int:
    total = 0
    for item in items:
        if 'steps' in item and isinstance(item['steps'], list):
            total += len(item['steps'])  # StepGroup
        else:
            total += 1  # Direct Step
    return total

# Extract steps from items
def extract_steps(items: List[Dict]) -> List[Dict]:
    steps = []
    for item in items:
        if 'steps' in item and isinstance(item['steps'], list):
            steps.extend(item['steps'])  # StepGroup
        else:
            steps.append(item)  # Direct Step
    return steps
```

---

## Validation

### Validator Behavior

```python
from flow.core.validator import WorkflowValidator

validator = WorkflowValidator()

# Accepts old format
old_workflow = {
    "name": "Legacy",
    "step_groups": [...]
}
result = validator.validate_and_normalize(old_workflow)
# ✅ Automatically converts to new format

# Accepts new format
new_workflow = {
    "name": "Modern",
    "items": [...]
}
result = validator.validate_and_normalize(new_workflow)
# ✅ Works directly
```

### Validation Rules

1. Must have at least one item
2. Must have at least one step
3. No duplicate step IDs
4. No empty StepGroups
5. All dependencies must exist

---

## Testing

### Unit Tests

```python
def test_workflow_with_items():
    workflow = WorkflowDefinition(
        name="Test",
        items=[
            StepGroup(id="g1", steps=[Step(id="s1")]),
            Step(id="s2")
        ]
    )

    assert len(workflow.items) == 2
    assert len(workflow.get_all_steps()) == 2
```

### Integration Tests

```python
async def test_workflow_execution():
    # Create workflow with items
    workflow = create_test_workflow()

    # Submit for execution
    run = await orchestration_service.start_workflow_run(
        definition=workflow.to_dict(),
        ...
    )

    # Verify items stored correctly
    assert 'items' in run.definition_snapshot
```

---

## Troubleshooting

### Error: AttributeError: 'WorkflowDefinition' object has no attribute 'step_groups'

**Cause**: Code trying to access old field
**Fix**: Use `workflow.items` instead

### Error: KeyError: 'step_groups'

**Cause**: Code expecting old JSON format
**Fix**: Access `data['items']` instead

### Error: Workflow must have at least one item

**Cause**: Empty items list
**Fix**: Ensure workflow has at least one Step or StepGroup

---

## Migration Checklist

When updating code:

- [ ] Replace `workflow.step_groups` with `workflow.items`
- [ ] Replace `workflow.steps` with `workflow.get_all_steps()`
- [ ] Add `isinstance()` checks for polymorphic items
- [ ] Update validation logic
- [ ] Update database queries
- [ ] Update API contracts
- [ ] Test with both old and new formats
- [ ] Update documentation

---

## Examples

### Example 1: Simple Sequential Workflow

```python
workflow = WorkflowDefinition(
    name="Simple Approval",
    items=[
        StepGroup(
            id="approvals",
            execution_type=ExecutionType.SEQUENTIAL,
            steps=[
                Step(id="hod", name="HOD Approval"),
                Step(id="ceo", name="CEO Approval"),
            ]
        )
    ]
)
```

### Example 2: Mixed Items

```python
workflow = WorkflowDefinition(
    name="Mixed Workflow",
    items=[
        Step(id="notification", name="Start Notification"),
        StepGroup(
            id="parallel-approvals",
            execution_type=ExecutionType.PARALLEL,
            steps=[
                Step(id="finance", name="Finance Approval"),
                Step(id="legal", name="Legal Approval"),
            ]
        ),
        Step(id="completion", name="Completion Task"),
    ]
)
```

### Example 3: Dynamic Workflow Resolution

```python
def resolve_workflow(proposal) -> WorkflowDefinition:
    items = []

    # Add initial approval group
    items.append(
        StepGroup(
            id="initial-approvals",
            steps=build_approval_steps(proposal)
        )
    )

    # Add cross-utility step if needed
    if proposal.amount > threshold:
        items.append(
            Step(id="cross-util", name="Cross-Utility Approval")
        )

    # Add notification
    items.append(
        Step(id="notify", name="Final Notification")
    )

    return WorkflowDefinition(
        name=f"{proposal.name} Workflow",
        items=items
    )
```

---

## Best Practices

1. **Always use `get_all_steps()`** when you need all steps flattened
2. **Use `isinstance()` checks** when iterating over items
3. **Don't assume item type** - items can be Steps OR StepGroups
4. **Prefer helper functions** over direct item manipulation
5. **Test with both formats** during migration period

---

## References

- `flow/core/models.py` - Core workflow models
- `flow/core/validator.py` - Validation logic
- `docs/ITEMS_FORMAT_MIGRATION_TESTING.md` - Testing guide
