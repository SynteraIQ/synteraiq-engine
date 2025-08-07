"""
Temporal worker implementation.
"""
import asyncio
import logging
from typing import List, Optional
import signal
import sys

from temporalio import worker
from temporalio.client import Client

from flow.temporal.workflows.agent_workflow import AgentWorkflow
from flow.temporal.workflows.agent_workflow_with_signals import AgentWorkflowWithSignals
from flow.temporal.activities import (
    create_workflow_run,
    update_workflow_run,
    create_step_run,
    update_step_run,
    get_workflow_run,
    list_workflow_runs,
    send_email_notification,
    send_slack_notification,
    send_webhook_notification,
    create_approval_request,
    get_approval_status,
    submit_approval_decision
)
from flow.temporal.client_worker.client import get_temporal_client

logger = logging.getLogger(__name__)


class WorkflowWorker:
    """
    Temporal worker that processes workflows and activities.
    """
    
    def __init__(
        self,
        task_queue: str = "agent-workflow-queue",
        max_concurrent_workflows: int = 10,
        max_concurrent_activities: int = 20
    ):
        """
        Initialize the worker.
        
        Args:
            task_queue: Task queue name
            max_concurrent_workflows: Maximum concurrent workflows
            max_concurrent_activities: Maximum concurrent activities
        """
        self.task_queue = task_queue
        self.max_concurrent_workflows = max_concurrent_workflows
        self.max_concurrent_activities = max_concurrent_activities
        self.worker: Optional[worker.Worker] = None
        self.is_running = False
        
    async def start(self):
        """
        Start the Temporal worker.
        
        This will connect to Temporal and start processing workflows.
        """
        logger.info(f"Starting Temporal worker on task queue: {self.task_queue}")
        
        # Get Temporal client
        client = await get_temporal_client()
        
        # Create worker with workflows and activities
        self.worker = worker.Worker(
            client,
            task_queue=self.task_queue,
            workflows=[
                AgentWorkflow,
                AgentWorkflowWithSignals
            ],
            activities=[
                # Workflow activities
                create_workflow_run,
                update_workflow_run,
                create_step_run,
                update_step_run,
                get_workflow_run,
                list_workflow_runs,
                # Notification activities
                send_email_notification,
                send_slack_notification,
                send_webhook_notification,
                # Approval activities
                create_approval_request,
                get_approval_status,
                submit_approval_decision
            ],
            max_concurrent_workflow_task_executions=self.max_concurrent_workflows,
            max_concurrent_activity_task_executions=self.max_concurrent_activities
        )
        
        self.is_running = True
        logger.info("Temporal worker started successfully")
        
        # Run the worker
        await self.worker.run()
    
    async def stop(self):
        """
        Stop the Temporal worker gracefully.
        """
        logger.info("Stopping Temporal worker...")
        self.is_running = False
        
        if self.worker:
            # Worker will stop when run() returns
            logger.info("Worker stopped")
        
        logger.info("Temporal worker shutdown complete")


async def run_worker():
    """
    Run the Temporal worker with signal handling.
    
    This is the main entry point for running the worker as a service.
    """
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Create worker
    workflow_worker = WorkflowWorker()
    
    # Setup signal handlers for graceful shutdown
    def signal_handler(sig, frame):
        logger.info(f"Received signal {sig}, shutting down...")
        asyncio.create_task(workflow_worker.stop())
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # Start worker
        logger.info("Starting Temporal worker service...")
        await workflow_worker.start()
    except Exception as e:
        logger.error(f"Worker failed with error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    # Run the worker when executed directly
    asyncio.run(run_worker())