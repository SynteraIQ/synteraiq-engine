# Workflow - CapEx Integration Guide

## Overview

This guide shows how to integrate the Workflow system with the existing CapEx approval process.

## Integration Approach

### 1. Update CapExProposal Model

```python
class CapExProposal(TenantScopedWithMetadata):
    # ... existing fields ...
    
    # Add workflow reference
    workflow_id = Column(UUID(as_uuid=True), ForeignKey("workflows_v2.id"), nullable=True)
    workflow = relationship("Workflow", backref="capex_proposal")
    
    # Keep existing approval_status for backward compatibility
    approval_status = Column(Enum(ApprovalStatus), default=ApprovalStatus.DRAFT)
```

### 2. Create CapEx Workflow on Proposal Submission

```python
from api.entities.core.workflow import Workflow, Step, StepType, WorkflowStatus, StepStatus

def create_capex_approval_workflow(proposal: CapExProposal, user: User, db: Session):
    """Create a workflow for CapEx approval based on amount and department"""
    
    # Create workflow
    workflow = Workflow(
        account_id=proposal.account_id,
        organization_id=proposal.organization_id,
        name=f"CapEx Approval - {proposal.project_name}",
        workflow_type="capex_approval",
        reference_id=str(proposal.id),
        reference_type="capex_proposal",
        initiated_by_id=user.id,
        initiated_by_name=f"{user.first_name} {user.last_name}",
        initiated_by_email=user.email,
        workflow_config={
            "amount": float(proposal.amount),
            "department": proposal.department,
            "risk_level": proposal.risk_level.value if proposal.risk_level else None
        }
    )
    
    # Create steps based on amount
    steps = []
    step_number = 1
    
    # Manager approval for all amounts
    if proposal.amount < 50000:
        steps.append(Step(
            step_number=step_number,
            name="Manager Approval",
            step_type=StepType.APPROVAL,
            config={
                "approval_level": "manager",
                "required_approvers": 1,
                "department": proposal.department
            },
            timeout_hours=48
        ))
        step_number += 1
    
    # Director approval for amounts >= 50000
    if proposal.amount >= 50000:
        steps.append(Step(
            step_number=step_number,
            name="Director Approval",
            step_type=StepType.APPROVAL,
            config={
                "approval_level": "director",
                "required_approvers": 1,
                "department": proposal.department
            },
            timeout_hours=72
        ))
        step_number += 1
    
    # VP approval for amounts >= 100000
    if proposal.amount >= 100000:
        steps.append(Step(
            step_number=step_number,
            name="VP Approval",
            step_type=StepType.APPROVAL,
            config={
                "approval_level": "vp",
                "required_approvers": 1
            },
            timeout_hours=72
        ))
        step_number += 1
    
    # CFO approval for amounts >= 500000
    if proposal.amount >= 500000:
        steps.append(Step(
            step_number=step_number,
            name="CFO Approval",
            step_type=StepType.APPROVAL,
            config={
                "approval_level": "cfo",
                "required_approvers": 1
            },
            timeout_hours=96
        ))
        step_number += 1
    
    # Add notification step at the end
    steps.append(Step(
        step_number=step_number,
        name="Notify Requester",
        step_type=StepType.NOTIFICATION,
        config={
            "recipients": [user.email],
            "template": "capex_approval_complete"
        }
    ))
    
    workflow.total_steps = len(steps)
    workflow.steps = steps
    
    db.add(workflow)
    db.commit()
    
    # Link proposal to workflow
    proposal.workflow_id = workflow.id
    db.commit()
    
    return workflow
```

### 3. Handle Workflow Actions

```python
from api.entities.core.workflow import StepAction, ActionType, StepStatus

def approve_capex_step(
    proposal_id: str,
    user: User,
    comments: str = None,
    conditions: str = None,
    db: Session
):
    """Approve current step in CapEx workflow"""
    
    # Get proposal and workflow
    proposal = db.query(CapExProposal).filter_by(id=proposal_id).first()
    workflow = proposal.workflow
    
    # Get current step
    current_step = db.query(Step).filter_by(
        workflow_id=workflow.id,
        step_number=workflow.current_step_number
    ).first()
    
    # Create approval action
    action = StepAction(
        step_id=current_step.id,
        action_type=ActionType.APPROVED,
        actor_id=user.id,
        actor_name=f"{user.first_name} {user.last_name}",
        actor_email=user.email,
        actor_role=user.role,
        comments=comments,
        data={
            "approved_amount": float(proposal.amount),
            "conditions": conditions
        }
    )
    
    # Update step status
    current_step.status = StepStatus.COMPLETED
    current_step.completed_at = datetime.utcnow()
    
    # Move to next step or complete workflow
    if workflow.current_step_number < workflow.total_steps:
        workflow.current_step_number += 1
        workflow.status = WorkflowStatus.IN_PROGRESS
        
        # Start next step
        next_step = db.query(Step).filter_by(
            workflow_id=workflow.id,
            step_number=workflow.current_step_number
        ).first()
        next_step.status = StepStatus.IN_PROGRESS
        next_step.started_at = datetime.utcnow()
    else:
        # All steps completed
        workflow.status = WorkflowStatus.APPROVED
        workflow.completed_at = datetime.utcnow()
        proposal.approval_status = ApprovalStatus.APPROVED
        proposal.approved_at = datetime.utcnow()
    
    db.add(action)
    db.commit()
    
    return action
```

### 4. Put Workflow on Hold

```python
def put_capex_on_hold(
    proposal_id: str,
    user: User,
    hold_reason: str,
    hold_notes: str = None,
    db: Session
):
    """Put CapEx workflow on hold"""
    
    proposal = db.query(CapExProposal).filter_by(id=proposal_id).first()
    workflow = proposal.workflow
    current_step = db.query(Step).filter_by(
        workflow_id=workflow.id,
        step_number=workflow.current_step_number
    ).first()
    
    # Create hold action
    action = StepAction(
        step_id=current_step.id,
        action_type=ActionType.HOLD,
        actor_id=user.id,
        actor_name=f"{user.first_name} {user.last_name}",
        actor_email=user.email,
        comments=hold_notes,
        data={
            "hold_reason": hold_reason
        }
    )
    
    # Update workflow status
    workflow.status = WorkflowStatus.ON_HOLD
    workflow.on_hold_reason = hold_reason
    workflow.on_hold_notes = hold_notes
    workflow.on_hold_since = datetime.utcnow()
    
    # Update proposal status
    proposal.approval_status = ApprovalStatus.HOLD
    proposal.hold_reason = HoldReason[hold_reason]
    proposal.hold_notes = hold_notes
    
    db.add(action)
    db.commit()
    
    return action
```

### 5. Query Workflows Efficiently

```python
# Get all pending approvals for a user
pending_approvals = db.query(Step).join(Workflow).filter(
    Step.assigned_to_id == user.id,
    Step.status == StepStatus.IN_PROGRESS,
    Workflow.is_active == True
).all()

# Get approval history for a proposal
history = db.query(StepAction).join(Step).join(Workflow).filter(
    Workflow.reference_id == str(proposal_id),
    Workflow.reference_type == "capex_proposal"
).order_by(StepAction.created_at).all()

# Get workflows by status
active_workflows = db.query(Workflow).filter(
    Workflow.workflow_type == "capex_approval",
    Workflow.status.in_([WorkflowStatus.IN_PROGRESS, WorkflowStatus.ON_HOLD])
).all()
```

## Benefits of This Approach

1. **Efficient Queries**: Direct JOINs without complex JSON parsing
2. **Flexibility**: Step configuration in JSON allows different approval rules
3. **Audit Trail**: Complete history in StepAction table
4. **Backward Compatible**: Keep existing approval_status field
5. **Extensible**: Easy to add new step types or workflow types

## Migration Strategy

1. **Phase 1**: Deploy Workflow tables alongside existing system
2. **Phase 2**: Create workflows for new proposals, keep old ones as-is
3. **Phase 3**: Gradually migrate historical data if needed
4. **Phase 4**: Switch fully to Workflow, deprecate old approval system

## Example Workflow Template

```python
capex_template = WorkflowTemplate(
    name="Standard CapEx Approval",
    workflow_type="capex_approval",
    template_config={
        "steps": [
            {
                "conditions": {"amount": {"lt": 50000}},
                "steps": [
                    {"type": "APPROVAL", "name": "Manager Approval", "config": {...}},
                    {"type": "NOTIFICATION", "name": "Notify Requester", "config": {...}}
                ]
            },
            {
                "conditions": {"amount": {"gte": 50000, "lt": 100000}},
                "steps": [
                    {"type": "APPROVAL", "name": "Manager Approval", "config": {...}},
                    {"type": "APPROVAL", "name": "Director Approval", "config": {...}},
                    {"type": "NOTIFICATION", "name": "Notify Requester", "config": {...}}
                ]
            }
        ]
    },
    is_system=True
)
```