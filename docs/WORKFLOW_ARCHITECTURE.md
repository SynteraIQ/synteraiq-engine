# Workflow Architecture Decision

## Problem
We currently have two parallel workflow representations:
1. **Entities** - SQLAlchemy ORM models for persistence
2. **Models** - Python dataclasses for runtime execution

This creates unnecessary duplication and confusion.

## Solution: Single Source of Truth

### Option 1: **Entities as Primary (RECOMMENDED)**
Use SQLAlchemy entities as the single source of truth, with lightweight DTOs for runtime.

```python
# core_platform/entities/core/workflow.py
class Workflow(BaseEntity):
    """Database entity - source of truth"""
    steps = Column(JSON)  # Stored as JSON
    groups = Column(JSON)
    flow = Column(JSON)
    
    def to_execution_plan(self) -> 'WorkflowExecutionPlan':
        """Convert to runtime representation"""
        return WorkflowExecutionPlan.from_entity(self)

# flow/framework/execution.py  
@dataclass
class WorkflowExecutionPlan:
    """Lightweight runtime DTO - derived from entity"""
    steps: List[Dict]
    groups: List[Dict]
    flow: List[str]
    
    @classmethod
    def from_entity(cls, workflow: Workflow):
        """Create from database entity"""
        return cls(
            steps=workflow.steps,
            groups=workflow.groups,
            flow=workflow.flow
        )
```

**Pros:**
- Single source of truth in database
- Clear separation: persistence vs runtime
- Entities handle storage, DTOs handle execution
- No duplication of business logic

**Cons:**
- Need conversion step
- DTOs are transient

### Option 2: **Models as Primary**
Use dataclasses as primary, with repository pattern for persistence.

```python
# flow/framework/models.py
@dataclass
class WorkflowDefinition:
    """Primary workflow representation"""
    steps: List[Step]
    groups: List[StepGroup]
    flow: List[str]

# core_platform/data_layer/workflow_repository.py
class WorkflowRepository:
    async def save(self, workflow: WorkflowDefinition) -> UUID:
        """Persist workflow definition"""
        entity = Workflow(
            steps=workflow.to_dict()["steps"],
            groups=workflow.to_dict()["groups"],
            flow=workflow.flow
        )
        # Save to database
    
    async def load(self, workflow_id: UUID) -> WorkflowDefinition:
        """Load workflow definition"""
        entity = await self.get_by_id(workflow_id)
        return WorkflowDefinition.from_dict(entity.to_dict())
```

**Pros:**
- Clean domain models
- Database-agnostic business logic
- Easier testing

**Cons:**
- Need mapping layer
- Two representations still exist

### Option 3: **Hybrid Approach**
Keep both but with clear boundaries:

```python
# Entities: For persistence state (WorkflowRun, StepRun)
# Models: For workflow definitions only

# Clear naming convention:
WorkflowDefinition  # Runtime model (no database)
WorkflowRun         # Database entity (execution state)
StepDefinition      # Runtime model (no database)  
StepRun            # Database entity (execution state)
```

## Recommendation

**Go with Option 1: Entities as Primary**

1. **Keep entities** for everything that needs persistence:
   - `Workflow` (definition stored as JSON)
   - `WorkflowRun` (execution state)
   - `StepRun` (step execution state)

2. **Use lightweight DTOs** for runtime execution:
   - `WorkflowExecutionPlan` (derived from Workflow entity)
   - `StepContext` (runtime context)

3. **Delete the models.py** file to avoid confusion

## Implementation Plan

```python
# Single source of truth: core_platform/entities/core/workflow.py
class Workflow(BaseEntity):
    """Stores workflow definition"""
    steps = Column(JSON)
    groups = Column(JSON) 
    flow = Column(JSON)
    
    def get_execution_plan(self) -> List[Dict]:
        """Get ready-to-execute plan"""
        plan = []
        for group_id in self.flow:
            group = next(g for g in self.groups if g["id"] == group_id)
            resolved_steps = [
                next(s for s in self.steps if s["id"] == sid)
                for sid in group["steps"]
            ]
            plan.append({
                "group": group,
                "steps": resolved_steps
            })
        return plan

# Runtime execution uses the entity directly
async def execute_workflow(workflow_id: UUID):
    workflow = await workflow_repository.get_by_id(workflow_id)
    plan = workflow.get_execution_plan()
    # Execute the plan...
```

This approach:
- ✅ Eliminates duplication
- ✅ Single source of truth
- ✅ Clear responsibilities
- ✅ Simpler to maintain