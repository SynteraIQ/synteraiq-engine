"""
Example integration showing how to use the approval polling mechanism.

This demonstrates:
1. Setting up the polling service
2. Creating approval requests
3. Monitoring workflow execution
4. Handling approval decisions
"""
import asyncio
import os
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from flow.core.services.approval_polling_service import PollingConfig, ApprovalPollingService
from flow.core.repositories.approval_repository import ApprovalRepository, WorkflowExecutionRepository
from flow.core.background_tasks import BackgroundTaskManager


# Example 1: FastAPI Integration
def setup_fastapi_with_polling():
    """
    Example of integrating polling service with FastAPI.
    """
    from fastapi import FastAPI
    from flow.core.background_tasks import setup_background_tasks
    from api_gateway.routers.workflow import approval_router, monitoring_router
    
    # Create FastAPI app
    app = FastAPI(title="Workflow Engine with Approval Polling")
    
    # Setup background tasks (includes polling service)
    setup_background_tasks(app)
    
    # Include routers
    app.include_router(approval_router.router, prefix="/api/v1")
    app.include_router(monitoring_router.router, prefix="/api/v1")
    
    return app


# Example 2: Standalone Polling Service
async def run_standalone_polling_example():
    """
    Example of running the polling service standalone.
    """
    # Configure polling
    config = PollingConfig(
        poll_interval_seconds=5,
        batch_size=50,
        timeout_check_interval=30,
        database_url=os.getenv("DATABASE_URL", "postgresql+asyncpg://user:pass@localhost/db")
    )
    
    # Create and start manager
    manager = BackgroundTaskManager(config)
    
    try:
        await manager.start()
        print("Polling service started")
        
        # Run for demonstration (in production, use run_forever())
        await asyncio.sleep(60)  # Run for 1 minute
        
        # Check metrics
        metrics = manager.get_metrics()
        print(f"Metrics: {metrics}")
        
    finally:
        await manager.stop()
        print("Polling service stopped")


# Example 3: Manual Approval Processing
async def process_approval_manually():
    """
    Example of manually processing approvals without polling.
    """
    # Setup database
    engine = create_async_engine(
        os.getenv("DATABASE_URL", "postgresql+asyncpg://user:pass@localhost/db"),
        echo=False
    )
    async_session = async_sessionmaker(engine, class_=AsyncSession)
    
    async with async_session() as session:
        approval_repo = ApprovalRepository(session)
        execution_repo = WorkflowExecutionRepository(session)
        
        # 1. Create an approval request
        approval = await approval_repo.create_approval_request(
            workflow_run_id=str(uuid4()),
            step_id="approval_step_1",
            approver="manager@company.com",
            amount=50000,
            currency="USD",
            timeout_hours=24,
            context={
                "proposal_id": "PROP-001",
                "department": "Engineering",
                "project": "New Infrastructure"
            }
        )
        print(f"Created approval request: {approval.id}")
        
        # 2. Save workflow execution state
        execution = await execution_repo.save_execution_state(
            workflow_run_id=approval.workflow_run_id,
            workflow_name="Purchase Approval Workflow",
            state="paused",
            context={"amount": 50000, "currency": "USD"},
            pending_approval_ids=[str(approval.id)]
        )
        print(f"Saved workflow execution: {execution.id}")
        
        # 3. Simulate approval decision
        await asyncio.sleep(2)  # Simulate time passing
        
        success = await approval_repo.update_approval_decision(
            approval_id=approval.id,
            approved=True,
            decided_by="manager@company.com",
            comment="Approved for Q1 budget"
        )
        print(f"Approval decision updated: {success}")
        
        # 4. Check for workflows ready to resume
        ready_executions = await execution_repo.get_paused_executions_with_completed_approvals()
        print(f"Found {len(ready_executions)} workflows ready to resume")
        
        # 5. Resume workflow
        if ready_executions:
            from flow.core.workflow_resumption import resume_paused_workflow
            
            for execution in ready_executions:
                success = await resume_paused_workflow(execution, session)
                print(f"Resumed workflow {execution.id}: {success}")


# Example 4: Custom Polling Logic
class CustomApprovalPoller:
    """
    Example of implementing custom polling logic.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.approval_repo = ApprovalRepository(session)
        self.execution_repo = WorkflowExecutionRepository(session)
    
    async def poll_and_process(self):
        """
        Custom polling implementation with specific business logic.
        """
        # Get pending approvals with custom criteria
        pending = await self.approval_repo.get_pending_approvals_for_polling(
            batch_size=10,
            stale_after_seconds=60
        )
        
        for approval in pending:
            # Apply custom business rules
            if await self._should_auto_approve(approval):
                await self._auto_approve(approval)
            elif await self._should_escalate(approval):
                await self._escalate(approval)
    
    async def _should_auto_approve(self, approval) -> bool:
        """Check if approval can be auto-approved based on rules."""
        # Example: Auto-approve small amounts
        if approval.amount and approval.amount < 1000:
            return True
        
        # Example: Auto-approve if from trusted department
        if approval.context.get("department") in ["IT", "HR"]:
            return True
        
        return False
    
    async def _auto_approve(self, approval):
        """Auto-approve an approval request."""
        await self.approval_repo.update_approval_decision(
            approval_id=approval.id,
            approved=True,
            decided_by="system_auto_approval",
            comment="Auto-approved based on business rules"
        )
        print(f"Auto-approved {approval.id}")
    
    async def _should_escalate(self, approval) -> bool:
        """Check if approval should be escalated."""
        # Example: Escalate if pending for more than 12 hours
        hours_pending = (datetime.now(timezone.utc) - approval.created_at).total_seconds() / 3600
        return hours_pending > 12
    
    async def _escalate(self, approval):
        """Escalate an approval to next level."""
        new_approver = await self.approval_repo.escalate_approval(approval.id)
        if new_approver:
            print(f"Escalated {approval.id} to {new_approver}")


# Example 5: Integration with Temporal (if using Temporal workflows)
async def temporal_activity_check_approvals():
    """
    Temporal activity that checks for approval completion.
    
    This can be called from a Temporal workflow to check approval status.
    """
    from temporalio import activity
    
    @activity.defn
    async def check_approval_status(approval_id: str) -> dict:
        """
        Temporal activity to check approval status.
        
        Returns:
            Dict with approval status and decision details
        """
        async with get_session() as session:
            approval_repo = ApprovalRepository(session)
            approval = await approval_repo.get_approval_by_id(approval_id)
            
            if not approval:
                return {"status": "not_found"}
            
            return {
                "status": approval.status.value,
                "approved": approval.decision,
                "decided_by": approval.decision_by,
                "comment": approval.decision_comment
            }
    
    @activity.defn
    async def wait_for_approval(approval_id: str, max_wait_seconds: int = 3600) -> dict:
        """
        Temporal activity that polls for approval completion.
        
        Args:
            approval_id: The approval request ID
            max_wait_seconds: Maximum time to wait
            
        Returns:
            Dict with final approval status
        """
        start_time = datetime.now(timezone.utc)
        
        while True:
            # Check approval status
            status = await check_approval_status(approval_id)
            
            if status["status"] in ["approved", "rejected", "timeout"]:
                return status
            
            # Check timeout
            elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
            if elapsed > max_wait_seconds:
                return {"status": "timeout", "message": "Activity timeout"}
            
            # Wait before next check
            await asyncio.sleep(5)


# Main entry point for testing
async def main():
    """
    Main function to demonstrate the polling mechanism.
    """
    print("Approval Polling Mechanism Examples")
    print("=" * 50)
    
    # Choose which example to run
    examples = {
        "1": ("Standalone Polling", run_standalone_polling_example),
        "2": ("Manual Processing", process_approval_manually),
    }
    
    print("\nAvailable examples:")
    for key, (name, _) in examples.items():
        print(f"{key}. {name}")
    
    choice = input("\nSelect example (1-2): ").strip()
    
    if choice in examples:
        name, func = examples[choice]
        print(f"\nRunning: {name}")
        print("-" * 30)
        await func()
    else:
        print("Invalid choice")


if __name__ == "__main__":
    # For production, use proper configuration and error handling
    asyncio.run(main())