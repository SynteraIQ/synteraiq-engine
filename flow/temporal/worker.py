"""
Temporal Worker Configuration

Configures and runs Temporal workers for workflow execution.

Application policy: only CapEx proposal workflows are started from the API
(see entity_type_uses_temporal_workflow). This worker runs DefinitionExecutorWorkflow
and CapEx-related activities for those runs.

Worker Types:
- Fast worker: < 5s tasks (approvals, notifications)
- Standard worker: 5-60s tasks (validations, computations)
- Slow worker: 1-10min tasks (integrations, external APIs)
"""

import asyncio
import logging
import logging.handlers
import signal
from typing import Optional
from datetime import timedelta
from pathlib import Path
import sys

from temporalio.client import Client
from temporalio.worker import Worker

from flow.temporal.workflows.definition_executor_workflow import DefinitionExecutorWorkflow
from flow.temporal.activities import (
    execute_step_activity,
    send_approval_notification_activity,
    cleanup_workflow_resources_activity
)
from flow.temporal.activities.workflow_persistence import (
    create_workflow_run_activity,
    record_workflow_started,
    record_step_started,
    record_step_completed,
    record_workflow_completed,
    record_workflow_held,
    record_workflow_released,
    update_workflow_current_step_activity,
    get_workflow_step_statuses,
    get_step_runs_for_workflow_run,
    expand_approval_chain,  # Kept for backward compatibility (should not be called for new workflows)
    load_step_for_execution,
)
from flow.temporal.activities.notifications import (
    send_notification_activity,
    send_approval_timeout_notification_activity,
)
from flow.temporal.activities.approval_persistence import (
    create_approval_request_activity,
    update_approval_request_activity,
)
from flow.temporal.activities.workflow_tracking import (
    track_workflow_event_activity,
    update_step_status_activity,
    initialize_step_runs_activity
)
from flow.temporal.activities.capex_activities import (
    save_cross_util_allocations
)
from flow.temporal.models import WorkerConfig

logger = logging.getLogger(__name__)


class WorkflowWorker:
    """
    Temporal worker wrapper with graceful shutdown.

    Features:
    - Configurable concurrency
    - Graceful shutdown on SIGTERM/SIGINT
    - Auto-reconnection
    - Health checks
    """

    def __init__(
        self,
        temporal_host: str,
        namespace: str = "default",
        task_queue: str = "workflow-execution",
        max_concurrent_activities: int = 100,
        max_concurrent_workflows: int = 100,
        worker_identity: Optional[str] = None
    ):
        """
        Initialize worker.

        Args:
            temporal_host: Temporal server host:port
            namespace: Temporal namespace
            task_queue: Task queue name
            max_concurrent_activities: Max concurrent activities
            max_concurrent_workflows: Max concurrent workflows
            worker_identity: Worker identity (default: auto-generated)
        """
        self.temporal_host = temporal_host
        self.namespace = namespace
        self.task_queue = task_queue
        self.max_concurrent_activities = max_concurrent_activities
        self.max_concurrent_workflows = max_concurrent_workflows
        self.worker_identity = worker_identity or f"worker-{task_queue}"

        self.client: Optional[Client] = None
        self.worker: Optional[Worker] = None
        self._shutdown_event = asyncio.Event()

        logger.info(
            f"Worker initialized",
            extra={
                "temporal_host": temporal_host,
                "namespace": namespace,
                "task_queue": task_queue,
                "worker_identity": self.worker_identity
            }
        )

    async def start(self) -> None:
        """
        Start the worker.

        Connects to Temporal and starts polling for work.
        """
        logger.info("Starting Temporal worker")

        # Connect to Temporal
        self.client = await Client.connect(
            self.temporal_host,
            namespace=self.namespace
        )

        logger.info(
            f"Connected to Temporal",
            extra={
                "host": self.temporal_host,
                "namespace": self.namespace
            }
        )

        # Create worker
        self.worker = Worker(
            self.client,
            task_queue=self.task_queue,
            workflows=[DefinitionExecutorWorkflow],  # Database-driven workflow orchestrator
            activities=[
                # Step execution
                execute_step_activity,
                # Workflow persistence
                create_workflow_run_activity,
                record_workflow_started,
                record_step_started,
                record_step_completed,
                record_workflow_completed,
                record_workflow_held,
                record_workflow_released,
                update_workflow_current_step_activity,
                get_workflow_step_statuses,
                get_step_runs_for_workflow_run,
                expand_approval_chain,  # Kept for backward compatibility
                load_step_for_execution,
                # Workflow tracking
                track_workflow_event_activity,
                initialize_step_runs_activity,
                update_step_status_activity,
                # Notifications
                send_notification_activity,
                send_approval_notification_activity,
                send_approval_timeout_notification_activity,
                # Approval persistence
                create_approval_request_activity,
                update_approval_request_activity,
                # Cleanup
                cleanup_workflow_resources_activity,
                # CapEx-specific activities
                save_cross_util_allocations,
            ],
            max_concurrent_activities=self.max_concurrent_activities,
            max_concurrent_workflow_tasks=self.max_concurrent_workflows,
            identity=self.worker_identity,
            # Graceful shutdown timeout
            graceful_shutdown_timeout=timedelta(seconds=30)
        )

        logger.info(
            f"Worker created",
            extra={
                "task_queue": self.task_queue,
                "max_concurrent_activities": self.max_concurrent_activities,
                "max_concurrent_workflows": self.max_concurrent_workflows
            }
        )

        # Set up signal handlers for graceful shutdown
        loop = asyncio.get_event_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(
                sig,
                lambda: asyncio.create_task(self.shutdown())
            )

        logger.info(f"Worker started - polling for work")

        # Run worker (blocks until shutdown)
        try:
            await self.worker.run()
        except Exception as e:
            logger.error(
                f"Worker error",
                extra={"error": str(e)},
                exc_info=True
            )
            raise

    async def shutdown(self) -> None:
        """
        Gracefully shutdown the worker.

        Waits for running activities to complete before shutting down.
        """
        logger.info("Shutting down worker gracefully")

        if self.worker:
            await self.worker.shutdown()
            logger.info("Worker shutdown complete")

        logger.info("Temporal client cleanup complete")

        self._shutdown_event.set()

    async def health_check(self) -> bool:
        """
        Check worker health.

        Returns:
            True if healthy, False otherwise
        """
        try:
            # Check if client and worker are initialized
            if not self.client or not self.worker:
                return False

            return True

        except Exception as e:
            logger.error(
                f"Health check failed",
                extra={"error": str(e)}
            )
            return False


async def run_worker(config: WorkerConfig) -> None:
    """
    Run a single worker with the given configuration.

    Args:
        config: Worker configuration
    """
    import os

    temporal_host = os.getenv("TEMPORAL_HOST", "localhost:7233")

    worker = WorkflowWorker(
        temporal_host=temporal_host,
        namespace=config.namespace,
        task_queue=config.task_queue,
        max_concurrent_activities=config.max_concurrent_activities,
        max_concurrent_workflows=config.max_concurrent_workflows,
        worker_identity=config.worker_identity
    )

    await worker.start()


async def run_fast_worker() -> None:
    """Run fast worker for < 5s tasks"""
    config = WorkerConfig(
        task_queue="workflow-execution-queue",  # Match the queue used by workflow submission
        max_concurrent_activities=200,
        max_concurrent_workflows=100,
        worker_identity="fast-worker"
    )

    logger.info("Starting FAST worker (< 5s tasks)")
    logger.info("Task Queue: workflow-execution-queue")
    await run_worker(config)


async def run_standard_worker() -> None:
    """Run standard worker for 5-60s tasks"""
    config = WorkerConfig(
        task_queue="workflow-execution-standard",
        max_concurrent_activities=100,
        max_concurrent_workflows=50,
        worker_identity="standard-worker"
    )

    logger.info("Starting STANDARD worker (5-60s tasks)")
    await run_worker(config)


async def run_slow_worker() -> None:
    """Run slow worker for 1-10min tasks"""
    config = WorkerConfig(
        task_queue="workflow-execution-slow",
        max_concurrent_activities=50,
        max_concurrent_workflows=20,
        worker_identity="slow-worker"
    )

    logger.info("Starting SLOW worker (1-10min tasks)")
    await run_worker(config)


if __name__ == "__main__":
    # Configure logging with DEBUG level for temporal workflow debugging
    root_dir = Path(__file__).resolve().parent.parent.parent
    log_dir = root_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file_path = log_dir / "synteraiq-engine.log"

    handlers = [logging.StreamHandler(sys.stdout)]
    try:
        # Use RotatingFileHandler to keep only 5 backup files
        file_handler = logging.handlers.RotatingFileHandler(
            log_file_path,
            maxBytes=10 * 1024 * 1024,  # 10 MB per file
            backupCount=5,  # Keep 5 backup files
            encoding="utf-8"
        )
        handlers.append(file_handler)
    except OSError as file_error:
        sys.stderr.write(
            f"⚠️  Failed to create log file handler at {log_file_path}: {file_error}\n"
        )

    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=handlers,
        force=True
    )

    # Enable Temporal SDK debug logging
    logging.getLogger("temporalio").setLevel(logging.DEBUG)

    # Enable workflow debug logging
    logging.getLogger("flow.temporal.workflows").setLevel(logging.DEBUG)
    logging.getLogger("flow.temporal.activities").setLevel(logging.DEBUG)

    # Enable agent debug logging
    logging.getLogger("flow.agents").setLevel(logging.DEBUG)
    logging.getLogger("flow.agents.core.approval_agent").setLevel(logging.DEBUG)

    # Enable tools debug logging
    logging.getLogger("flow.tools").setLevel(logging.DEBUG)
    logging.getLogger("flow.tools.builtin").setLevel(logging.DEBUG)

    # Enable core platform service logging
    logging.getLogger("core_platform.services").setLevel(logging.INFO)

    logger.info("=" * 80)
    logger.info("TEMPORAL WORKER STARTING WITH DEBUG LOGGING ENABLED")
    logger.info("=" * 80)

    # Run fast worker by default
    # Use run_standard_worker() or run_slow_worker() for other types
    asyncio.run(run_fast_worker())
