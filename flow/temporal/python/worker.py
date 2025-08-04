"""
Temporal Worker for CapEx Approval Workflows

This worker runs the CapEx approval workflows and activities.
"""

import asyncio
import logging

from temporalio import activity, workflow
from temporalio.client import Client
from temporalio.worker import Worker

# Import our workflows and activities
from .workflows.capex_workflow import (
    CapExApprovalWorkflow,
    CapExApprovalWorkflowWithSignals,
    create_approval_audit_log,
    determine_approval_workflow,
    escalate_approval,
    notify_approvers,
    send_final_notification,
    update_request_status,
    validate_capex_request,
    wait_for_approval,
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main():
    """Main worker function"""
    logger.info("Starting CapEx Approval Workflow Worker")

    # Connect to Temporal server
    client = await Client.connect("localhost:7233")

    # Create worker
    worker = Worker(
        client,
        task_queue="capex-approval-queue",
        workflows=[CapExApprovalWorkflow, CapExApprovalWorkflowWithSignals],
        activities=[
            validate_capex_request,
            determine_approval_workflow,
            notify_approvers,
            wait_for_approval,
            escalate_approval,
            update_request_status,
            send_final_notification,
            create_approval_audit_log,
        ],
    )

    logger.info("Worker created, starting...")

    # Run the worker
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
