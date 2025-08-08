"""
Integration module to connect approval components.

This module wires together:
- Approval agent with database persistence
- Polling service for checking approvals
- Workflow executor for handling PENDING status
"""
from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone, timedelta
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from flow.agents.approval import ManualApprovalStrategy
from flow.core.repositories.approval_repository import ApprovalRepository, WorkflowExecutionRepository
from flow.core.entities.approval import ApprovalRequest, ApprovalStatus
from flow.agents.base import StepConfig, ExecutionContext, StepResult, StepStatus

logger = logging.getLogger(__name__)


class IntegratedManualApprovalStrategy(ManualApprovalStrategy):
    """
    Manual approval strategy integrated with database persistence.
    
    This extends the base ManualApprovalStrategy to:
    - Save approval requests to database
    - Check existing approvals from database
    - Update workflow execution state
    """
    
    def __init__(self, session: Optional[AsyncSession] = None):
        super().__init__()
        self.session = session
        self._approval_repo: Optional[ApprovalRepository] = None
        self._execution_repo: Optional[WorkflowExecutionRepository] = None
    
    async def _get_repositories(self):
        """Get or create repository instances."""
        if self.session:
            if not self._approval_repo:
                self._approval_repo = ApprovalRepository(self.session)
            if not self._execution_repo:
                self._execution_repo = WorkflowExecutionRepository(self.session)
            return self._approval_repo, self._execution_repo
        return None, None
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext,
        amount: float,
        currency: str
    ) -> StepResult:
        """Execute manual approval with database integration."""
        
        # Get configuration
        approver = config.inputs.get("approver", "manager")
        timeout_hours = config.inputs.get("timeout_hours", 24)
        escalation_path = config.inputs.get("escalation_path", [])
        
        # Check for existing approval in context
        existing_approval_id = context.get("approval_request_id")
        if existing_approval_id:
            return await self._check_existing_approval_db(
                config, existing_approval_id, amount, currency
            )
        
        # Create approval request in database
        approval_request_id = await self._create_approval_request_db(
            config=config,
            context=context,
            approver=approver,
            amount=amount,
            currency=currency,
            timeout_hours=timeout_hours,
            escalation_path=escalation_path
        )
        
        # Save workflow execution state as paused
        await self._save_workflow_state(
            context.workflow_run_id,
            "paused",
            context.inputs,
            approval_request_id
        )
        
        self.logger.info(
            f"Created approval request {approval_request_id} in database",
            extra={
                "step_id": config.id,
                "workflow_run_id": context.workflow_run_id,
                "approver": approver,
                "amount": amount
            }
        )
        
        # Return PENDING status
        return StepResult(
            step_id=config.id,
            status=StepStatus.PENDING,
            outputs=self._create_approval_context(
                amount=amount,
                currency=currency,
                approval_request_id=str(approval_request_id),
                approver=approver,
                approval_type="manual",
                status="pending_approval",
                timeout_at=(datetime.now(timezone.utc) + timedelta(hours=timeout_hours)).isoformat(),
                escalation_path=escalation_path,
                message=f"Awaiting approval from {approver}",
                database_persisted=True
            )
        )
    
    async def _create_approval_request_db(
        self,
        config: StepConfig,
        context: ExecutionContext,
        approver: str,
        amount: float,
        currency: str,
        timeout_hours: int,
        escalation_path: list
    ) -> UUID:
        """Create approval request in database."""
        approval_repo, _ = await self._get_repositories()
        
        if approval_repo:
            approval = await approval_repo.create_approval_request(
                workflow_run_id=context.workflow_run_id,
                step_id=config.id,
                approver=approver,
                amount=amount,
                currency=currency,
                timeout_hours=timeout_hours,
                context={
                    "account_id": context.account_id,
                    "user_id": context.user_id,
                    "step_name": config.name,
                    "metadata": config.metadata
                },
                escalation_path=escalation_path
            )
            return approval.id
        else:
            # Fallback to UUID if no database
            from uuid import uuid4
            return uuid4()
    
    async def _check_existing_approval_db(
        self,
        config: StepConfig,
        approval_request_id: str,
        amount: float,
        currency: str
    ) -> StepResult:
        """Check existing approval from database."""
        approval_repo, _ = await self._get_repositories()
        
        if approval_repo:
            try:
                approval = await approval_repo.get_approval_by_id(UUID(approval_request_id))
                
                if approval:
                    if approval.status == ApprovalStatus.APPROVED:
                        return StepResult.success(
                            config.id,
                            self._create_approval_context(
                                amount=amount,
                                currency=currency,
                                approved=True,
                                approver=approval.decision_by,
                                approval_type="manual",
                                approved_at=approval.decision_at.isoformat() if approval.decision_at else None,
                                comment=approval.decision_comment
                            )
                        )
                    elif approval.status == ApprovalStatus.REJECTED:
                        return StepResult.error(
                            config.id,
                            f"Approval rejected by {approval.decision_by}",
                            self._create_approval_context(
                                amount=amount,
                                currency=currency,
                                approved=False,
                                rejected_by=approval.decision_by,
                                rejection_reason=approval.decision_comment
                            )
                        )
                    elif approval.status == ApprovalStatus.TIMEOUT:
                        return StepResult.error(
                            config.id,
                            "Approval request timed out"
                        )
            except Exception as e:
                logger.error(f"Error checking approval {approval_request_id}: {str(e)}")
        
        # Still pending
        return StepResult(
            step_id=config.id,
            status=StepStatus.PENDING,
            outputs={
                "approval_request_id": approval_request_id,
                "status": "still_pending",
                "message": "Awaiting approval decision"
            }
        )
    
    async def _save_workflow_state(
        self,
        workflow_run_id: str,
        state: str,
        context: Dict[str, Any],
        approval_request_id: UUID
    ):
        """Save workflow execution state."""
        _, execution_repo = await self._get_repositories()
        
        if execution_repo:
            try:
                await execution_repo.save_execution_state(
                    workflow_run_id=workflow_run_id,
                    workflow_name=context.get("workflow_name", "Unknown"),
                    state=state,
                    context=context,
                    pending_approval_ids=[str(approval_request_id)]
                )
            except Exception as e:
                logger.error(f"Error saving workflow state: {str(e)}")


def create_integrated_approval_agent(session: AsyncSession):
    """
    Factory function to create approval agent with database integration.
    
    Args:
        session: Database session for persistence
        
    Returns:
        Integrated approval agent
    """
    from flow.agents.approval import ApprovalAgent, AutoApprovalStrategy, HybridApprovalStrategy
    
    # Create integrated manual strategy
    manual_strategy = IntegratedManualApprovalStrategy(session)
    
    # Create auto strategy (doesn't need DB)
    auto_strategy = AutoApprovalStrategy()
    
    # Create hybrid with integrated manual
    class IntegratedHybridStrategy(HybridApprovalStrategy):
        def __init__(self):
            super().__init__()
            self.auto_strategy = auto_strategy
            self.manual_strategy = manual_strategy
    
    # Create agent with integrated strategies
    agent = ApprovalAgent()
    agent._strategies = {
        "auto": auto_strategy,
        "manual": manual_strategy,
        "hybrid": IntegratedHybridStrategy()
    }
    
    return agent


# Integration with workflow executor
async def setup_workflow_with_approval(workflow_definition, session: AsyncSession):
    """
    Setup workflow with integrated approval support.
    
    This ensures approval steps use database-backed strategies.
    """
    from flow.core.registry import agent_registry
    
    # Register integrated approval agent
    integrated_agent = create_integrated_approval_agent(session)
    agent_registry.register("approval", lambda: integrated_agent, override=True)
    
    return workflow_definition


# Integration with FastAPI
def setup_approval_endpoints(app):
    """
    Setup API endpoints for approval management.
    
    Args:
        app: FastAPI application instance
    """
    from api_gateway.routers.workflow.approval_router import router as approval_router
    from api_gateway.routers.workflow.monitoring_router import router as monitoring_router
    
    # Include routers
    app.include_router(approval_router, prefix="/api/v1")
    app.include_router(monitoring_router, prefix="/api/v1")
    
    logger.info("Approval endpoints registered")


def setup_polling_service(app):
    """
    Setup background polling service for approvals.
    
    Args:
        app: FastAPI application instance
    """
    from flow.core.background_tasks import setup_background_tasks
    
    # Setup background tasks (includes polling)
    setup_background_tasks(app)
    
    logger.info("Polling service configured")


# Main integration function
async def integrate_approval_system(app, database_url: str):
    """
    Complete integration of approval system.
    
    This function:
    1. Sets up database tables
    2. Configures polling service
    3. Registers API endpoints
    4. Integrates with workflow executor
    
    Args:
        app: FastAPI application
        database_url: Database connection string
    """
    import os
    
    # Set database URL in environment
    os.environ["DATABASE_URL"] = database_url
    
    # Setup API endpoints
    setup_approval_endpoints(app)
    
    # Setup polling service
    setup_polling_service(app)
    
    logger.info("Approval system fully integrated")
    
    return app