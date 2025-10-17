"""
Temporal worker process management.

This module runs the actual workflow and activity executions. A worker process
must be running for workflows to execute. The worker:
- Polls Temporal server for work
- Executes workflow and activity code
- Reports results back to Temporal server
- Manages concurrency and threading

The worker is a separate process from your application. Typical deployment:
1. Application servers use client.py to submit workflows
2. Worker processes (using this module) execute the workflows

To run a worker:
    # From command line:
    python -m flow.temporal.worker
    
    # Or programmatically:
    from flow.temporal.worker import start_worker
    await start_worker()

Note: At least one worker must be running for workflows to execute.
Without workers, submitted workflows will queue but never run.
"""
import asyncio
import logging
from typing import Optional, List, Type
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker
from temporalio.worker.workflow_sandbox import SandboxedWorkflowRunner, SandboxRestrictions
from temporalio import workflow, activity

# Import workflows
from flow.temporal.workflows.conductor_workflow import ConductorWorkflow, StepWorkflow

# Import activities
from flow.temporal.activities.execution import (
    run_step_activity,
    execute_step_activity,
    validate_step_activity,
    get_agent_info_activity
)
from flow.temporal.activities.persistence import (
    create_workflow_run_activity,
    # update_step_status_activity,
    # complete_workflow_run_activity
)
from flow.temporal.activities.notifications import (
    send_notification_activity
)
from flow.temporal.activities.rules import (
    evaluate_step_rules_activity
)
from flow.temporal.activities.approval_persistence import (
    update_approval_request_activity
)
from flow.temporal.activities.entity_updates import (
    update_entity_status_activity
)

logger = logging.getLogger(__name__)


class WorkflowWorker:
    """
    Manages Temporal worker lifecycle for executing workflows and activities.
    
    The WorkflowWorker is responsible for:
    - Registering available workflows and activities with Temporal
    - Polling the task queue for work
    - Executing workflow and activity code when work is available
    - Managing concurrency and resource limits
    - Graceful shutdown and cleanup
    
    This is the execution side of Temporal - it runs the actual workflow code.
    Compare with client.py which only submits workflows for execution.
    
    Deployment note: You typically run multiple worker instances for:
    - High availability (if one crashes, others continue)
    - Scalability (handle more concurrent workflows)
    - Different task queues (route specific work to specific workers)
    """
    
    def __init__(
        self,
        client: Client,
        task_queue: str = "workflow-queue",
        max_concurrent_activities: int = 10,
        max_concurrent_workflows: int = 10
    ):
        """
        Initialize workflow worker.
        
        Args:
            client: Temporal client instance
            task_queue: Task queue name
            max_concurrent_activities: Max concurrent activity executions
            max_concurrent_workflows: Max concurrent workflow executions
        """
        self.client = client
        self.task_queue = task_queue
        self.max_concurrent_activities = max_concurrent_activities
        self.max_concurrent_workflows = max_concurrent_workflows
        self.worker: Optional[Worker] = None
        self.executor = ThreadPoolExecutor(max_workers=max_concurrent_activities)
    
    async def start(self):
        """Start the worker."""
        logger.info(f"Starting Temporal worker on task queue: {self.task_queue}")
        
        # Configure workflow sandbox to passthrough database modules
        # This prevents SQLAlchemy entities from being sandboxed
        workflow_runner = SandboxedWorkflowRunner(
            restrictions=SandboxRestrictions.default.with_passthrough_modules(
                "sqlalchemy",
                "sqlalchemy.orm",
                "sqlalchemy.sql",
                "sqlalchemy.ext",
                "core_platform",
                "core_platform.entities",
                "core_platform.repositories",
                "core_platform.db",
                "core_platform.constants",
                "core_platform.services",
                "flow",
                "flow.agents",
                "flow.core",
                "psycopg2",
                "asyncpg",
                "uuid",
                "decimal",
                "datetime",
            )
        )
        
        # Create worker with all workflows and activities
        self.worker = Worker(
            self.client,
            task_queue=self.task_queue,
            workflows=[
                ConductorWorkflow,
                StepWorkflow,  # Child workflow for step execution
            ],
            activities=[
                # Execution activities
                run_step_activity,
                execute_step_activity,
                validate_step_activity,
                get_agent_info_activity,
                # Persistence activities
                create_workflow_run_activity,
                # update_step_status_activity,
                # complete_workflow_run_activity,
                # Notification activities
                send_notification_activity,
                # Rules activities
                evaluate_step_rules_activity,
                # TODO: Add these when implemented:
                # - create_approval_request_activity
                # - check_approval_status_activity
                # - update_approval_activity
                # - send_email_activity
                # Rule activities
                evaluate_step_rules_activity,
                # Approval persistence
                update_approval_request_activity,
                # Entity updates
                update_entity_status_activity,
            ],
            activity_executor=self.executor,
            max_concurrent_activities=self.max_concurrent_activities,
            max_concurrent_workflow_tasks=self.max_concurrent_workflows,
            workflow_runner=workflow_runner
        )
        
        logger.info("Worker started successfully")
        await self.worker.run()
    
    async def stop(self):
        """Stop the worker gracefully."""
        if self.worker:
            logger.info("Stopping Temporal worker...")
            await self.worker.shutdown()
            self.executor.shutdown(wait=True)
            logger.info("Worker stopped")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        asyncio.create_task(self.stop())


async def start_worker(
    temporal_host: str = "localhost:7233",
    namespace: str = "default",
    task_queue: str = "workflow-queue"
) -> None:
    """
    Start a Temporal worker process to execute workflows.
    
    This is the main entry point for running a worker process that will:
    1. Connect to the Temporal server
    2. Register all workflows and activities
    3. Start polling for work on the specified task queue
    4. Execute workflows/activities as they are assigned
    5. Run until interrupted (Ctrl+C)
    
    IMPORTANT: At least one worker must be running for workflows to execute.
    Without workers, submitted workflows will be queued but never processed.
    
    Args:
        temporal_host: Temporal server address (default: localhost:7233)
        namespace: Temporal namespace (default: default)
        task_queue: Task queue to listen on (default: workflow-queue)
    
    Example:
        # Run directly
        await start_worker()
        
        # Or from command line
        python -m flow.temporal.worker
    """
    # Connect to Temporal
    client = await Client.connect(temporal_host, namespace=namespace)
    
    # Create and start worker
    worker = WorkflowWorker(
        client=client,
        task_queue=task_queue
    )
    
    try:
        await worker.start()
    except KeyboardInterrupt:
        logger.info("Worker interrupted by user")
    finally:
        await worker.stop()
        logger.info("Worker shutdown complete")


def run_worker():
    """
    Run worker in asyncio event loop (synchronous entry point).
    
    This is a convenience function for running a worker from the command line
    or from synchronous code. It:
    1. Reads configuration from environment variables
    2. Sets up logging
    3. Creates an event loop
    4. Runs the async start_worker function
    
    Usage:
        # From command line:
        python -m flow.temporal.worker
        
        # From Python script:
        from flow.temporal.worker import run_worker
        run_worker()
    
    Environment variables:
        TEMPORAL_HOST: Temporal server (default: localhost:7233)
        TEMPORAL_NAMESPACE: Namespace (default: default)
        TEMPORAL_TASK_QUEUE: Task queue (default: workflow-queue)
    """
    import os
    
    # Get configuration from environment
    temporal_host = os.getenv("TEMPORAL_HOST", "localhost:7233")
    namespace = os.getenv("TEMPORAL_NAMESPACE", "default")
    task_queue = os.getenv("TEMPORAL_TASK_QUEUE", "workflow-queue")
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    
    # Run worker
    asyncio.run(start_worker(temporal_host, namespace, task_queue))


if __name__ == "__main__":
    run_worker()