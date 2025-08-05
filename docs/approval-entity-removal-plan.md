# Approval Entity Removal Plan

## Entities to Remove

From `api/entities/assistants/approval.py`:

1. **ApprovalStatus** → Already exists in `capex.py`
2. **Approval** → Replaced by `Step` + `StepAction` in workflow system
3. **ApprovalComment** → Replaced by `StepAction` with `action_type=COMMENTED`
4. **ApprovalTemplate** → Replaced by `WorkflowTemplate`
5. **ApprovalAudit** → Replaced by `StepAction` (tracks all actions)

## Entity Mapping

| Old Entity | New Entity | Location |
|------------|------------|----------|
| `ApprovalStatus` | `ApprovalStatus` | `capex.py` (already exists) |
| `Approval` | `Step` + `StepAction` | `workflow.py` |
| `ApprovalComment` | `StepAction` (type=COMMENTED) | `workflow.py` |
| `ApprovalTemplate` | `WorkflowTemplate` | `workflow.py` |
| `ApprovalAudit` | `StepAction` | `workflow.py` |

## Why These Are Redundant

1. **Approval**: The generic `Step` tracks approval steps, and `StepAction` records the approval decision
2. **ApprovalComment**: Comments are just another type of action on a step
3. **ApprovalTemplate**: `WorkflowTemplate` handles all workflow templates, not just approvals
4. **ApprovalAudit**: Every `StepAction` is an audit record with full tracking

## Files to Update

1. Remove imports from `approval.py`
2. Update `__init__.py` 
3. Check services that might use these entities
4. Update any routers using these entities