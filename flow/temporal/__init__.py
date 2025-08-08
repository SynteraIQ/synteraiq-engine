"""
Temporal workflow orchestration module.

This module provides Temporal-based workflow execution for the SynteraIQ engine.

## Architecture Overview:

The Temporal integration has two distinct sides that work together:

1. **Client Side (client.py)** - Used by your application
   - Submits workflows for execution
   - Queries workflow status
   - Sends signals to running workflows
   - Does NOT execute workflow code

2. **Worker Side (worker.py)** - Runs as separate process(es)
   - Executes the actual workflow and activity code
   - Must be running for workflows to process
   - Can scale horizontally for more throughput

## Typical Deployment:

```
Application Servers          Worker Processes
[FastAPI/Django]            [Python Workers]
      |                           |
      v                           v
   client.py ----submits----> Temporal Server <---polls--- worker.py
                              [Orchestration]              [Execution]
```

## Quick Start:

1. Start a worker (in terminal or separate process):
   ```bash
   python -m flow.temporal.worker
   ```

2. Submit workflows from your application:
   ```python
   from flow.temporal import get_temporal_client
   
   client = await get_temporal_client()
   handle = await client.start_workflow(...)
   result = await handle.result()
   ```

## Key Components:
- Client: Connection to Temporal for workflow submission
- Worker: Process that executes workflows and activities
- Workflows: Orchestration logic (what to do and when)
- Activities: Individual task execution (the actual work)
"""

# Client
from flow.temporal.client import get_temporal_client

# Worker
from flow.temporal.worker import WorkflowWorker, start_worker, run_worker

# Workflows
from flow.temporal.workflows.conductor_workflow import (
    ConductorWorkflow,
    WorkflowInput,
    WorkflowResult
)

# Activities
from flow.temporal.activities.execution import (
    run_step_activity,
    validate_step_activity,
    get_agent_info_activity
)
from flow.temporal.activities.persistence import (
    create_workflow_run_activity,
    update_step_status_activity,
    complete_workflow_run_activity
)
from flow.temporal.activities.notifications import (
    send_notification_activity
)
from flow.temporal.activities.rules import (
    evaluate_step_rules_activity
)

__all__ = [
    # Client
    "get_temporal_client",
    
    # Worker
    "WorkflowWorker",
    "start_worker",
    "run_worker",
    
    # Workflows
    "ConductorWorkflow",
    "WorkflowInput",
    "WorkflowResult",
    
    # Activities
    "execute_step_activity",
    "validate_step_activity",
    "create_approval_request_activity",
    "check_approval_status_activity",
    "update_approval_activity",
    "send_notification_activity",
    "send_email_activity"
]