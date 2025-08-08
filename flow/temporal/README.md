# Temporal Workflow Module

This module provides Temporal workflow orchestration for the SynteraIQ engine.

## Clean Directory Structure

```
flow/temporal/
├── README.md                    # This file
├── __init__.py                  # Module exports
├── client.py                    # Temporal client connection
├── worker.py                    # Temporal worker configuration
├── workflows/                   # Workflow definitions
│   ├── __init__.py
│   ├── conductor_workflow.py   # Main conductor workflow
│   ├── step_workflow.py        # Step execution child workflow
│   └── group_workflow.py       # Group execution abstraction
└── activities/                  # Activity definitions
    ├── __init__.py
    ├── step_execution.py       # Step execution activities
    ├── approval.py             # Approval-related activities
    ├── notification.py         # Notification activities
    ├── workflow_status.py      # Status tracking activities
    └── rule_evaluation.py      # Rule evaluation activities
```

**Note**: Tests are located in `/tests/flow/temporal/` at the project root, following standard Python project structure.

## Core Components

### 1. Client (`client.py`)
- Manages Temporal client connection
- Provides async client factory
- Handles connection configuration

### 2. Worker (`worker.py`)
- Configures and starts Temporal workers
- Registers workflows and activities
- Manages worker lifecycle

### 3. Workflows (`workflows/`)
- **conductor_workflow.py**: Main orchestration workflow that manages step groups and execution
- **step_workflow.py**: Child workflow for executing individual steps with retry and error handling
- **group_workflow.py**: Clean abstraction for executing step groups in parallel or sequential mode

### 4. Activities (`activities/`)
- **step_execution.py**: Executes workflow steps via agents
- **approval.py**: Handles approval requests and status checks
- **notification.py**: Sends notifications and alerts

## Usage

### Starting a Worker

```python
from flow.temporal.worker import start_worker
import asyncio

asyncio.run(start_worker())
```

### Running a Workflow

```python
from flow.temporal.client import get_temporal_client
from flow.temporal.workflows.conductor import ConductorWorkflow

async def run_workflow():
    client = await get_temporal_client()
    
    result = await client.execute_workflow(
        ConductorWorkflow.run,
        workflow_input,
        id="workflow-123",
        task_queue="workflow-queue"
    )
    
    return result
```

## Key Concepts

### Workflow Hierarchy
1. **ConductorWorkflow**: Top-level orchestrator that manages entire workflow execution
   - Processes workflow definitions with multiple groups
   - Delegates to GroupWorkflow for group execution
   
2. **GroupWorkflow**: Mid-level abstraction for step group execution
   - Executes a group of steps in parallel or sequential mode
   - Handles output accumulation between sequential steps
   - Delegates to StepWorkflow for individual steps
   
3. **StepWorkflow**: Low-level step executor
   - Executes individual steps using agents from registry
   - Handles retries, timeouts, and error capture
   - Evaluates rules for conditional execution

### Activity Types
1. **Step Activities**: Execute individual workflow steps
2. **Approval Activities**: Create and check approval requests
3. **Notification Activities**: Send notifications to users

### Signals & Queries
- **Signals**: Used to send events to running workflows (e.g., approval decisions)
- **Queries**: Used to get workflow state without affecting execution

## Configuration

Set these environment variables:

```bash
TEMPORAL_HOST=localhost:7233
TEMPORAL_NAMESPACE=default
TEMPORAL_TASK_QUEUE=workflow-queue
```

## Testing

Run tests with:

```bash
pytest flow/temporal/tests/
```