# Workflow Approval Flow with PENDING State Handling

## Overview

This document describes the complete data flow for handling manual approvals in workflows, where the ApprovalAgent returns `StepStatus.PENDING` and the workflow executor pauses execution until approval is completed.

## Architecture Components

### 1. EnhancedApprovalAgent (`flow/agents/approval_enhanced.py`)
- **Purpose**: Handles approval logic with proper PENDING state support
- **Key Features**:
  - Returns `StepStatus.PENDING` for manual approvals
  - Auto-approves based on configurable thresholds
  - Stores approval requests for external processing
  - Supports timeout and escalation paths

### 2. Enhanced Workflow Executor (`flow/core/executor_enhanced.py`)
- **Purpose**: Orchestrates workflow execution with pause/resume capability
- **Key Features**:
  - Pauses execution when steps return PENDING status
  - Saves workflow state for later resumption
  - Supports resuming from specific points
  - Handles parallel and sequential step execution

### 3. Approval API Router (`api_gateway/routers/workflow/approval_router.py`)
- **Purpose**: REST API for managing approvals
- **Endpoints**:
  - `GET /approvals/pending` - Get pending approvals for user
  - `GET /approvals/{request_id}` - Get approval details
  - `POST /approvals/{request_id}/decide` - Submit approval decision
  - `POST /approvals/{request_id}/delegate` - Delegate approval
  - `POST /webhook/approval-update` - External system webhook

### 4. State Management
- **ApprovalStateManager**: Manages approval requests (in-memory/database)
- **WorkflowExecutionManager**: Tracks workflow execution state

## Complete Data Flow

### Phase 1: Workflow Execution & Approval Creation

```mermaid
sequenceDiagram
    participant Client
    participant Executor
    participant ApprovalAgent
    participant StateManager
    participant Database

    Client->>Executor: Start workflow
    Executor->>Executor: Execute steps
    Executor->>ApprovalAgent: Execute approval step
    
    alt Auto-approval (within threshold)
        ApprovalAgent->>Executor: Return SUCCESS
        Executor->>Executor: Continue workflow
    else Manual approval required
        ApprovalAgent->>StateManager: Create approval request
        StateManager->>Database: Store approval request
        ApprovalAgent->>Executor: Return PENDING
        Executor->>StateManager: Save workflow state
        Executor->>Client: Workflow PAUSED
    end
```

### Phase 2: Approval Processing

```mermaid
sequenceDiagram
    participant User
    participant API
    participant StateManager
    participant Notifier
    participant Database

    User->>API: GET /approvals/pending
    API->>StateManager: Get user's pending approvals
    StateManager->>Database: Query approvals
    API->>User: List of pending approvals

    User->>API: POST /approvals/{id}/decide
    API->>StateManager: Update approval decision
    StateManager->>Database: Update approval status
    StateManager->>Notifier: Trigger workflow resume
    API->>User: Decision recorded
```

### Phase 3: Workflow Resumption

```mermaid
sequenceDiagram
    participant Notifier
    participant Executor
    participant StateManager
    participant ApprovalAgent
    participant Database

    Notifier->>Executor: Resume workflow signal
    Executor->>StateManager: Get workflow state
    StateManager->>Database: Load saved state
    Executor->>ApprovalAgent: Check approval status
    
    alt Approved
        ApprovalAgent->>Executor: Return SUCCESS
        Executor->>Executor: Continue next steps
    else Rejected
        ApprovalAgent->>Executor: Return ERROR
        Executor->>Executor: Handle rejection flow
    end
    
    Executor->>Database: Update workflow status
```

## Detailed Step-by-Step Flow

### 1. Initial Workflow Execution

```python
# Client starts workflow
workflow_run, context, state = await execute_workflow_with_pause(
    workflow=workflow_definition,
    context={"account_id": "...", "amount": 100000}
)
```

### 2. Approval Step Execution

When the executor reaches an approval step:

```python
# ApprovalAgent.execute() is called
if amount > threshold:
    # Create approval request
    approval_request = await state_manager.create_approval_request(
        workflow_run_id=context.workflow_run_id,
        step_id=config.id,
        approver="finance_manager@company.com",
        amount=100000,
        currency="USD",
        timeout_hours=24
    )
    
    # Return PENDING status
    return StepResult(
        step_id=config.id,
        status=StepStatus.PENDING,
        outputs={
            "approval_request_id": approval_request.request_id,
            "approver": "finance_manager@company.com",
            "timeout_at": "2024-01-10T10:00:00Z",
            "check_status_url": "/api/v1/approvals/{id}"
        }
    )
```

### 3. Executor Handles PENDING Status

```python
# In executor_enhanced.py
if result.status == StepStatus.PENDING:
    # Save pending step info
    pending_info = PendingStepInfo(
        step_id=step.id,
        step_run=step_run,
        approval_request_id=result.outputs.get("approval_request_id")
    )
    pending_steps.append(pending_info)
    
    # Save workflow state
    await execution_manager.save_execution_state(
        workflow_run,
        WorkflowExecutionState.PAUSED,
        pending_steps
    )
    
    # Return paused state to client
    return workflow_run, context, WorkflowExecutionState.PAUSED
```

### 4. Approval Decision Submission

```python
# Via API endpoint
POST /api/v1/approvals/{request_id}/decide
{
    "approved": true,
    "comment": "Budget approved for Q1"
}

# API handler
async def submit_approval_decision(request_id, decision):
    # Update approval
    await approval_state_manager.update_approval_decision(
        request_id=request_id,
        approved=decision.approved,
        decided_by=current_user.email,
        comment=decision.comment
    )
    
    # Resume workflow
    if auto_resume:
        await resume_workflow_after_approval(
            workflow_run_id=approval.workflow_run_id,
            approval_request_id=request_id,
            approved=decision.approved
        )
```

### 5. Workflow Resumption

```python
# Resume from where it left off
workflow_run, context, state = await execute_workflow_with_pause(
    workflow=workflow_definition,
    context=saved_context,
    resume_from=workflow_run_id
)

# Executor checks approval status
approval = await state_manager.get_approval_request(approval_request_id)
if approval.status == ApprovalStatus.APPROVED:
    # Continue with next steps
    return StepResult.success(...)
else:
    # Handle rejection
    return StepResult.error(...)
```

## Key Features

### 1. Auto-Approval Logic
```python
# In approval step configuration
{
    "uses": "approval_enhanced",
    "inputs": {
        "threshold": 10000,  # Auto-approve if <= 10000
        "auto_approve": true,
        "approver": "manager@company.com"
    }
}
```

### 2. Timeout Handling
```python
# Approval request with timeout
{
    "timeout_hours": 24,  # Expires after 24 hours
    "escalation_path": ["manager", "director", "cfo"]
}

# Check for timeout
if await state_manager.check_for_timeout(request_id):
    # Escalate or fail
    new_approver = await state_manager.escalate_approval(request_id)
```

### 3. Delegation Support
```python
# Delegate approval to another user
POST /api/v1/approvals/{request_id}/delegate
{
    "delegate_to": "deputy@company.com",
    "reason": "Out of office"
}
```

### 4. Polling vs Push Mechanisms

#### Option 1: Polling (Background Task)
```python
# Background task polls for completed approvals
async def poll_and_resume_pending_workflows():
    while True:
        pending_workflows = await get_pending_workflows()
        for workflow in pending_workflows:
            approval = await check_approval_status(workflow.approval_id)
            if approval.is_complete:
                await resume_workflow(workflow.id)
        await asyncio.sleep(30)  # Poll every 30 seconds
```

#### Option 2: Push (Event-Driven)
```python
# Webhook or signal triggers immediate resumption
async def on_approval_complete(approval_id):
    workflow = await get_workflow_for_approval(approval_id)
    await resume_workflow(workflow.id)
```

## Database Schema (Conceptual)

### approval_requests Table
```sql
CREATE TABLE approval_requests (
    id UUID PRIMARY KEY,
    workflow_run_id UUID NOT NULL,
    step_id VARCHAR(255) NOT NULL,
    approver VARCHAR(255) NOT NULL,
    amount DECIMAL(15,2),
    currency VARCHAR(3),
    status VARCHAR(50) DEFAULT 'pending',
    decision BOOLEAN,
    decision_by VARCHAR(255),
    decision_at TIMESTAMP,
    decision_comment TEXT,
    context JSONB,
    created_at TIMESTAMP DEFAULT NOW(),
    timeout_at TIMESTAMP,
    escalation_path TEXT[],
    INDEX idx_workflow_run (workflow_run_id),
    INDEX idx_approver_status (approver, status),
    INDEX idx_timeout (timeout_at, status)
);
```

### workflow_executions Table
```sql
CREATE TABLE workflow_executions (
    id UUID PRIMARY KEY,
    workflow_name VARCHAR(255),
    state VARCHAR(50) DEFAULT 'running',
    context JSONB,
    pending_steps JSONB,
    started_at TIMESTAMP DEFAULT NOW(),
    completed_at TIMESTAMP,
    last_updated TIMESTAMP DEFAULT NOW(),
    INDEX idx_state (state),
    INDEX idx_dates (started_at, completed_at)
);
```

## Integration Points

### 1. External Approval Systems
- Webhook endpoint for receiving approval decisions
- API for querying approval status
- Support for OAuth/SAML for external authentication

### 2. Notification Systems
- Email notifications for new approvals
- Slack/Teams integration for real-time alerts
- SMS for urgent approvals

### 3. Monitoring & Analytics
- Metrics on approval response times
- Bottleneck identification
- SLA tracking

## Error Handling

### 1. Timeout Scenarios
```python
if approval.is_timeout:
    if approval.has_escalation_path:
        escalate_to_next_level()
    else:
        mark_workflow_failed("Approval timeout")
```

### 2. Network Failures
```python
try:
    await resume_workflow(workflow_id)
except NetworkError:
    # Retry with exponential backoff
    await retry_with_backoff(resume_workflow, workflow_id)
```

### 3. Concurrent Decisions
```python
# Use optimistic locking
async with state_manager.lock(approval_id):
    if approval.status != "pending":
        raise AlreadyDecidedError()
    approval.update_decision(...)
```

## Best Practices

1. **Idempotency**: Ensure approval decisions can be submitted multiple times safely
2. **Audit Trail**: Log all approval decisions and delegations
3. **Security**: Validate user permissions before allowing decisions
4. **Performance**: Use database indexes for efficient queries
5. **Reliability**: Implement retry mechanisms for critical operations
6. **Observability**: Add comprehensive logging and metrics

## Testing Scenarios

1. **Happy Path**: Workflow → Approval Required → Approve → Continue
2. **Rejection**: Workflow → Approval Required → Reject → Handle Rejection
3. **Timeout**: Workflow → Approval Required → Wait → Timeout → Escalate/Fail
4. **Delegation**: Approval Required → Delegate → New Approver → Decide
5. **Concurrent**: Multiple approvers → First decision wins
6. **Resume After Restart**: System restart → Reload state → Continue

## Future Enhancements

1. **Batch Approvals**: Approve multiple requests at once
2. **Conditional Approvals**: Approve with conditions/modifications
3. **Mobile App**: Native mobile approval interface
4. **AI Assistance**: ML-based approval recommendations
5. **Blockchain**: Immutable approval audit trail
6. **GraphQL API**: More flexible querying capabilities