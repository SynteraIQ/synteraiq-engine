"""
Temporal Workflow Configuration

Centralized configuration for Temporal workflows, activities, and workers.
"""

# Task Queue Names
ACTIVITY_TASK_QUEUE = "workflow-execution-queue"
STANDARD_TASK_QUEUE = "workflow-execution-standard"
SLOW_TASK_QUEUE = "workflow-execution-slow"

# Activity Timeouts (in seconds)
DEFAULT_ACTIVITY_TIMEOUT = 30
TRACKING_ACTIVITY_TIMEOUT = 10
LONG_RUNNING_ACTIVITY_TIMEOUT = 300

# Retry Configuration
DEFAULT_RETRY_INITIAL_INTERVAL = 1
DEFAULT_RETRY_MAXIMUM_INTERVAL = 10
DEFAULT_RETRY_BACKOFF_COEFFICIENT = 2.0

# Approval Configuration
DEFAULT_APPROVAL_TIMEOUT_HOURS = 72

# Worker Configuration
DEFAULT_WORKER_SHUTDOWN_TIMEOUT = 30
