# Generic Workflow System Design

## Overview

This design provides a flexible workflow system that supports both user-defined and system-created workflows while integrating with Temporal for orchestration.

## Key Concepts

### 1. Workflow Definition
The blueprint that defines what a workflow does:
- **System Workflows**: Pre-built by the platform (e.g., CapEx approval)
- **User-Defined Workflows**: Created by users through UI/API
- Stored as JSON for flexibility
- Versioned for change management

### 2. Workflow Template
Pre-configured workflow definitions that users can instantiate:
- "CapEx Approval - Standard"
- "Purchase Order Approval"
- "Employee Onboarding"
- Users can customize templates for their needs

### 3. Workflow Instance
An execution of a workflow definition:
- Tracks runtime state
- Integrates with Temporal for orchestration
- Maintains full audit trail

## How It Works with CapEx

### Current CapEx Flow (Simplified Approval Status)
```python
# In CapExProposal
approval_status = Column(Enum(ApprovalStatus))  # DRAFT, SUBMITTED, etc.
workflow_id = Column(String(255))  # Temporal workflow ID
```

### With Generic Workflow System

1. **Create System Workflow Definition**:
```json
{
  "name": "CapEx Standard Approval",
  "type": "APPROVAL",
  "definition": {
    "steps": [
      {
        "name": "Manager Approval",
        "type": "approval",
        "assignee": "${proposal.department}_manager",
        "conditions": {
          "amount": {"less_than": 50000}
        }
      },
      {
        "name": "Director Approval",
        "type": "approval",
        "assignee": "${proposal.department}_director",
        "conditions": {
          "amount": {"less_than": 100000}
        }
      }
    ],
    "transitions": {
      "on_hold": {
        "reasons": ["SCHEDULE_MEETING", "MORE_INFO_REQUIRED", ...]
      }
    }
  }
}
```

2. **Link CapEx Proposal to Workflow Instance**:
```python
class CapExProposal:
    # Keep existing status for quick queries
    approval_status = Column(Enum(ApprovalStatus))
    
    # Link to generic workflow
    workflow_instance_id = Column(UUID, ForeignKey("workflow_instances.id"))
    workflow_instance = relationship("WorkflowInstance")
```

3. **Workflow Execution**:
```python
# When submitting a CapEx proposal
workflow_def = get_capex_workflow_for_amount(proposal.amount)
workflow_instance = WorkflowInstance(
    definition_id=workflow_def.id,
    triggered_by=TriggerType.MANUAL,
    triggered_by_user_id=current_user.id,
    input_data={
        "proposal_id": str(proposal.id),
        "amount": float(proposal.amount),
        "department": proposal.department
    }
)
```

## Benefits

### 1. Flexibility
- Different CapEx workflows for different departments
- Custom approval chains based on amount thresholds
- Easy to add new workflow types beyond approvals

### 2. User-Defined Workflows
- Business users can create workflows without coding
- Visual workflow builder can read/write the JSON definition
- Templates provide starting points

### 3. Unified System
- All workflows (approval, automation, integration) in one system
- Consistent audit trail and monitoring
- Single integration point with Temporal

### 4. Backwards Compatible
- Keep existing `approval_status` for simple queries
- Workflow instance provides detailed state
- Can migrate gradually

## Example User-Defined Workflow

A user could create a "CapEx Post-Approval Setup" workflow:

```json
{
  "name": "CapEx Post-Approval Setup",
  "type": "AUTOMATION",
  "trigger_types": ["EVENT"],
  "trigger_config": {
    "event": "capex.approved"
  },
  "definition": {
    "steps": [
      {
        "name": "Create Project in PM System",
        "type": "integration",
        "system": "jira",
        "action": "create_project"
      },
      {
        "name": "Setup Budget Tracking",
        "type": "integration",
        "system": "finance",
        "action": "create_budget_code"
      },
      {
        "name": "Notify Stakeholders",
        "type": "notification",
        "template": "capex_approved",
        "recipients": ["${proposal.requester}", "${proposal.department}_team"]
      }
    ]
  }
}
```

## Migration Path

1. **Phase 1**: Create workflow definitions for existing CapEx approval logic
2. **Phase 2**: Link CapEx proposals to workflow instances
3. **Phase 3**: Enable workflow templates for common patterns
4. **Phase 4**: Open workflow builder UI for user-defined workflows

## Integration with Temporal

The generic workflow system acts as a layer above Temporal:

1. **Workflow Definition** → Temporal Workflow Type
2. **Workflow Instance** → Temporal Workflow Execution
3. **Workflow Steps** → Temporal Activities
4. **JSON Definition** → Temporal Workflow Code (generated or interpreted)

This allows business users to define workflows without writing Temporal code, while still leveraging Temporal's robust orchestration capabilities.