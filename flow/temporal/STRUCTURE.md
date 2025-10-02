# Temporal Module - Clean Structure

## Final Structure

```
flow/temporal/
├── README.md              # Documentation
├── STRUCTURE.md           # This file
├── __init__.py            # Module exports
├── client.py              # Temporal client connection
├── worker.py              # Worker configuration
├── workflows/
│   ├── __init__.py
│   ├── conductor_workflow.py  # Main orchestration workflow
│   ├── group_workflow.py      # Group execution abstraction
│   └── step_workflow.py       # Step execution child workflow
└── activities/
    ├── __init__.py
    ├── step_execution.py      # Execute & validate steps
    ├── approval.py            # Handle approvals
    ├── notification.py        # Send notifications
    ├── workflow_status.py     # Track workflow/step status
    └── rule_evaluation.py     # Evaluate rules for steps
```

## What Was Removed

✅ **27 files removed** including:
- 3 duplicate workflow runners
- 3 duplicate activity files  
- 3 old workflow versions
- 1 unnecessary client_worker folder
- 2 test files (moved to /tests/flow/temporal/)
- Various other duplicates

## Simple Usage

```python
from flow.temporal import (
    get_temporal_client,
    ConductorWorkflow,
    start_worker
)

# That's it! Clean and simple.
```

## Key Benefits

1. **Organized**: Clean structure with descriptive names
2. **Clear**: Each file has a single, clear purpose
3. **No Duplicates**: Every functionality exists once
4. **Standard Structure**: Tests in /tests/, code in /flow/
5. **Production Ready**: Enhanced with retries, timeouts, and error handling

## File Purposes

| File | Purpose |
|------|---------|
| **Workflows** | |
| conductor_workflow.py | Main orchestrator for workflow execution with step groups |
| group_workflow.py | Clean abstraction for parallel/sequential group execution |
| step_workflow.py | Child workflow for individual step execution |
| **Activities** | |
| step_execution.py | Execute steps using agents from registry |
| approval.py | Manage approval requests and status |
| notification.py | Send notifications (email, SMS, Slack) |
| workflow_status.py | Track workflow and step status in database |
| rule_evaluation.py | Evaluate rules for conditional execution |
| **Infrastructure** | |
| client.py | Connect to Temporal server |
| worker.py | Run workflows and activities |

This is the clean, production-ready structure for the Temporal module!