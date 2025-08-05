# Workflow System Cleanup Summary

## What Was Done

### 1. Implemented Generic Workflow System
- Created `api/entities/core/workflow.py` with generic workflow entities:
  - `Workflow` - Replaces `ApprovalRequest`
  - `Step` - Defines workflow steps
  - `StepAction` - Replaces `ApprovalDecision`
  - `WorkflowTemplate` - Replaces `ApprovalWorkflow`

### 2. Added Generic Reason System
- Created `workflow_generic_reasons.py` with universal reasons
- Added structured reason tracking with:
  - `action_reason` - Generic reason from enum
  - `specific_reason` - Workflow-specific reason
  - `reason_details` - Free-form explanation

### 3. Removed V2 Suffixes
- Changed all table names from `*_v2` to normal names
- Updated all indexes and constraints
- Renamed documentation files

### 4. Cleaned Up Old Approval System
- Removed `approval_workflow.py` entity file
- Updated imports in:
  - `temporal_capex.py` - Now uses generic `Workflow`
  - `capex_service.py` - Removed unused import
  - `capex_workflow_service.py` - Updated to use new entities
  - `__init__.py` files - Removed old entity exports
  - `main.py` - Added new workflow entities, removed old ones
- Created `drop_old_approval_tables.sql` to remove old tables

## New Workflow Usage

### Creating a Workflow
```python
from api.entities.core.workflow import Workflow, Step, StepType, WorkflowStatus

workflow = Workflow(
    name="CapEx Approval - Project X",
    workflow_type="capex_approval",
    reference_id=str(proposal_id),
    reference_type="capex_proposal",
    initiated_by_id=user.id,
    initiated_by_name=user.name,
    status=WorkflowStatus.PENDING
)
```

### Recording Actions with Reasons
```python
from api.entities.core.workflow import StepAction, ActionType
from api.entities.core.workflow_generic_reasons import GenericHoldReason

action = StepAction(
    step_id=current_step.id,
    action_type=ActionType.HOLD,
    actor_id=user.id,
    actor_name=user.name,
    action_reason=GenericHoldReason.SCHEDULED_PAUSE.value,
    specific_reason="BUDGET_COMMITTEE_MEETING",
    reason_details="Monthly budget meeting on Jan 23"
)
```

## Database Changes

### New Tables
- `workflows` - Generic workflow instances
- `steps` - Workflow steps
- `step_actions` - Actions taken on steps
- `workflow_templates` - Pre-defined workflows

### Removed Tables
- `approval_workflows`
- `approval_workflow_steps`
- `approval_requests`
- `approval_decisions`

## Benefits

1. **Generic System** - Works for any workflow type, not just approvals
2. **Better Tracking** - Structured reasons for all actions
3. **Flexible** - JSON configuration for workflow-specific needs
4. **Clean Architecture** - No duplicate or deprecated code
5. **Future Ready** - Supports user-defined workflows

## Next Steps

1. Run the workflow schema creation:
   ```bash
   psql -U postgres -d your_database -f scripts/db/create_workflow_schema.sql
   ```

2. Drop old tables:
   ```bash
   psql -U postgres -d your_database -f scripts/db/drop_old_approval_tables.sql
   ```

3. Test the new workflow system with CapEx approvals

4. Build UI for workflow visualization and management