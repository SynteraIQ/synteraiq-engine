# Workflow - Action Reasons Guide

## Overview

The Workflow system supports structured reasons for different action types. This provides better tracking, reporting, and understanding of why specific actions were taken.

## Action Types and Their Reasons

### 1. HOLD Action
When putting a workflow on hold, you must specify a `HoldReason`:

```python
from api.entities.core.workflow import HoldReason, ActionType

# Put workflow on hold for meeting
action = StepAction(
    step_id=current_step.id,
    action_type=ActionType.HOLD,
    actor_id=user.id,
    actor_name=user.name,
    action_reason=HoldReason.SCHEDULE_MEETING.value,
    comments="Need to discuss with finance team next Tuesday",
    data={
        "expected_resume_date": "2024-01-23",
        "meeting_scheduled": True
    }
)
```

**Available Hold Reasons:**
- `SCHEDULE_MEETING` - Need to schedule a meeting to discuss
- `MORE_INFO_REQUIRED` - General request for additional information
- `BUDGET_CLARIFICATION` - Budget details need clarification
- `TECHNICAL_REVIEW` - Requires deeper technical evaluation
- `COMPLIANCE_REVIEW` - Compliance or regulatory review needed
- `EXECUTIVE_REVIEW` - Escalated for executive-level review
- `AWAITING_EXTERNAL_APPROVAL` - Waiting for external party approval
- `RESOURCE_UNAVAILABLE` - Required resource/person not available
- `PENDING_DOCUMENTATION` - Waiting for required documents
- `OTHER` - Other reason (specify in comments)

### 2. REJECTED Action
When rejecting a workflow, specify a `RejectReason`:

```python
from api.entities.core.workflow import RejectReason

action = StepAction(
    step_id=current_step.id,
    action_type=ActionType.REJECTED,
    actor_id=user.id,
    actor_name=user.name,
    action_reason=RejectReason.BUDGET_EXCEEDED.value,
    comments="Project cost exceeds departmental budget by 40%",
    data={
        "budget_limit": 100000,
        "requested_amount": 140000,
        "suggestions": ["Reduce scope", "Split into phases"]
    }
)
```

**Available Reject Reasons:**
- `BUDGET_EXCEEDED` - Request exceeds available budget
- `INSUFFICIENT_JUSTIFICATION` - Business case not compelling
- `NOT_ALIGNED_WITH_STRATEGY` - Doesn't align with strategic goals
- `DUPLICATE_REQUEST` - Similar request already exists
- `INCOMPLETE_INFORMATION` - Missing critical information
- `POLICY_VIOLATION` - Violates company policy
- `TIMING_ISSUE` - Bad timing (e.g., budget freeze)
- `ALTERNATIVE_SOLUTION_EXISTS` - Better alternative available
- `RISK_TOO_HIGH` - Unacceptable risk level
- `OTHER` - Other reason (specify in comments)

### 3. ESCALATED Action
When escalating to higher authority:

```python
from api.entities.core.workflow import EscalateReason

action = StepAction(
    step_id=current_step.id,
    action_type=ActionType.ESCALATED,
    actor_id=user.id,
    actor_name=user.name,
    action_reason=EscalateReason.EXCEEDS_AUTHORITY.value,
    comments="Amount exceeds my approval limit of $50,000",
    data={
        "escalated_to": "vp_finance",
        "original_approver": "dept_manager"
    }
)
```

**Available Escalate Reasons:**
- `EXCEEDS_AUTHORITY` - Beyond approver's authority limit
- `URGENT_DECISION_NEEDED` - Requires urgent higher-level decision
- `CONFLICT_OF_INTEREST` - Approver has conflict of interest
- `SPECIAL_APPROVAL_REQUIRED` - Needs special approval
- `POLICY_EXCEPTION_NEEDED` - Requires policy exception
- `RISK_ASSESSMENT_REQUIRED` - Needs risk assessment from leadership
- `OTHER` - Other reason (specify in comments)

### 4. CANCELLED Action
When cancelling a workflow:

```python
from api.entities.core.workflow import CancelReason

action = StepAction(
    step_id=current_step.id,
    action_type=ActionType.CANCELLED,
    actor_id=user.id,
    actor_name=user.name,
    action_reason=CancelReason.REQUESTER_WITHDREW.value,
    comments="Requester decided to postpone the project",
    data={
        "cancelled_by": "original_requester"
    }
)
```

**Available Cancel Reasons:**
- `REQUESTER_WITHDREW` - Original requester withdrew the request
- `DUPLICATE_REQUEST` - Duplicate of another request
- `NO_LONGER_NEEDED` - Requirement no longer exists
- `REPLACED_BY_OTHER` - Replaced by another request
- `BUDGET_FROZEN` - Budget has been frozen
- `PROJECT_CANCELLED` - Parent project cancelled
- `EXPIRED` - Request expired
- `OTHER` - Other reason (specify in comments)

### 5. RETURNED Action
When returning for revision:

```python
from api.entities.core.workflow import ReturnReason

action = StepAction(
    step_id=current_step.id,
    action_type=ActionType.RETURNED,
    actor_id=user.id,
    actor_name=user.name,
    action_reason=ReturnReason.MISSING_ATTACHMENTS.value,
    comments="Please attach vendor quotes and technical specifications",
    data={
        "required_documents": ["vendor_quotes.pdf", "technical_specs.pdf"],
        "return_to_step": 1
    }
)
```

**Available Return Reasons:**
- `INCOMPLETE_INFORMATION` - Information is incomplete
- `INCORRECT_AMOUNT` - Amount needs correction
- `MISSING_ATTACHMENTS` - Required attachments missing
- `NEEDS_CLARIFICATION` - Requires clarification
- `WRONG_CATEGORY` - Incorrect categorization
- `POLICY_ADJUSTMENTS` - Needs policy compliance adjustments
- `OTHER` - Other reason (specify in comments)

### 6. SKIPPED Action
When skipping a step:

```python
from api.entities.core.workflow import SkipReason

action = StepAction(
    step_id=current_step.id,
    action_type=ActionType.SKIPPED,
    actor_id=system_user.id,
    actor_name="System",
    action_reason=SkipReason.THRESHOLD_NOT_MET.value,
    comments="Amount below $10,000 threshold for director approval",
    data={
        "threshold": 10000,
        "actual_amount": 5000
    }
)
```

**Available Skip Reasons:**
- `AUTO_APPROVED` - Automatically approved based on rules
- `NOT_APPLICABLE` - Step not applicable for this case
- `ALREADY_APPROVED` - Already approved by authorized person
- `THRESHOLD_NOT_MET` - Doesn't meet threshold for this step
- `DELEGATED_AUTHORITY` - Covered by delegated authority
- `OTHER` - Other reason (specify in comments)

## Database Validation

The database includes a trigger that validates action reasons:

```sql
-- The trigger ensures:
-- 1. HOLD actions only use HoldReason values
-- 2. REJECTED actions only use RejectReason values
-- 3. Action types that don't support reasons have NULL action_reason
```

## Querying by Reason

```python
# Find all workflows on hold for meetings
meeting_holds = db.query(StepAction).filter(
    StepAction.action_type == ActionType.HOLD,
    StepAction.action_reason == HoldReason.SCHEDULE_MEETING.value
).all()

# Find rejections due to budget
budget_rejections = db.query(StepAction).filter(
    StepAction.action_type == ActionType.REJECTED,
    StepAction.action_reason == RejectReason.BUDGET_EXCEEDED.value
).all()

# Get reason statistics
reason_stats = db.query(
    StepAction.action_type,
    StepAction.action_reason,
    func.count(StepAction.id)
).group_by(
    StepAction.action_type,
    StepAction.action_reason
).all()
```

## Reporting Benefits

With structured reasons, you can:

1. **Identify Patterns**: See common reasons for holds/rejections
2. **Process Improvement**: Address frequent issues
3. **Compliance**: Track policy-related rejections
4. **Performance Metrics**: Measure approval efficiency
5. **Audit Trail**: Clear documentation of decisions

## Example: CapEx Approval with Reasons

```python
def handle_capex_decision(proposal_id, decision, reason, user, db):
    """Handle a CapEx approval decision with structured reasons"""
    
    workflow = get_workflow_for_proposal(proposal_id)
    current_step = get_current_step(workflow)
    
    if decision == "approve":
        action = StepAction(
            step_id=current_step.id,
            action_type=ActionType.APPROVED,
            actor_id=user.id,
            actor_name=user.name,
            comments="Approved within budget guidelines",
            data={"approved_amount": proposal.amount}
        )
    elif decision == "reject":
        action = StepAction(
            step_id=current_step.id,
            action_type=ActionType.REJECTED,
            actor_id=user.id,
            actor_name=user.name,
            action_reason=reason,  # e.g., RejectReason.BUDGET_EXCEEDED.value
            comments="See attached analysis",
            data={"budget_analysis": "..."}
        )
    elif decision == "hold":
        action = StepAction(
            step_id=current_step.id,
            action_type=ActionType.HOLD,
            actor_id=user.id,
            actor_name=user.name,
            action_reason=reason,  # e.g., HoldReason.SCHEDULE_MEETING.value
            comments="Will discuss in next week's budget meeting",
            data={"meeting_date": "2024-01-23"}
        )
    
    db.add(action)
    db.commit()
    
    # Update workflow status based on action
    update_workflow_status(workflow, action)
```

## Frontend Integration

```javascript
// Frontend can use the same enums
const HoldReasons = {
  SCHEDULE_MEETING: "Schedule Meeting",
  MORE_INFO_REQUIRED: "More Information Required",
  BUDGET_CLARIFICATION: "Budget Clarification Needed",
  // ... etc
};

// Dropdown for hold reason
<Select 
  value={holdReason} 
  onChange={setHoldReason}
  required={actionType === 'HOLD'}
>
  {Object.entries(HoldReasons).map(([value, label]) => (
    <Option key={value} value={value}>{label}</Option>
  ))}
</Select>
```