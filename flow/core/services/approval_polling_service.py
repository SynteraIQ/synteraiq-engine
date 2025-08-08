"""
Polling service for checking and processing pending approvals.

This service runs as a background task and polls the database for:
1. Completed approvals that need workflow resumption
2. Timed out approvals that need escalation or failure
3. Health checks and monitoring
"""
import asyncio
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone, timedelta
from contextlib import asynccontextmanager
import logging
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

from flow.core.repositories.approval_repository import ApprovalRepository, WorkflowExecutionRepository
from flow.core.entities.approval import ApprovalRequest, ApprovalStatus

logger = logging.getLogger(__name__)


@dataclass
class PollingConfig:
    """Configuration for the polling service."""
    poll_interval_seconds: int = 5  # How often to poll
    batch_size: int = 100  # Number of approvals to process per batch
    stale_after_seconds: int = 30  # Consider approval stale after this time
    timeout_check_interval: int = 60  # How often to check for timeouts
    max_retries: int = 3  # Max retries for workflow resumption
    retry_delay_seconds: int = 5  # Delay between retries
    enable_metrics: bool = True  # Enable metrics collection
    enable_health_check: bool = True  # Enable health check endpoint
    database_url: Optional[str] = None  # Database connection string


@dataclass
class PollingMetrics:
    """Metrics for monitoring the polling service."""
    total_polls: int = 0
    approvals_processed: int = 0
    workflows_resumed: int = 0
    timeouts_processed: int = 0
    errors_count: int = 0
    last_poll_time: Optional[datetime] = None
    last_error: Optional[str] = None
    last_error_time: Optional[datetime] = None
    active_approvals: int = 0
    paused_workflows: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert metrics to dictionary."""
        return {
            "total_polls": self.total_polls,
            "approvals_processed": self.approvals_processed,
            "workflows_resumed": self.workflows_resumed,
            "timeouts_processed": self.timeouts_processed,
            "errors_count": self.errors_count,
            "last_poll_time": self.last_poll_time.isoformat() if self.last_poll_time else None,
            "last_error": self.last_error,
            "last_error_time": self.last_error_time.isoformat() if self.last_error_time else None,
            "active_approvals": self.active_approvals,
            "paused_workflows": self.paused_workflows,
            "health": "healthy" if self.is_healthy() else "unhealthy"
        }
    
    def is_healthy(self) -> bool:
        """Check if service is healthy."""
        if not self.last_poll_time:
            return False
        
        # Consider unhealthy if no poll in last 2 minutes
        time_since_poll = datetime.now(timezone.utc) - self.last_poll_time
        if time_since_poll > timedelta(minutes=2):
            return False
        
        # Consider unhealthy if error rate is too high
        if self.total_polls > 0:
            error_rate = self.errors_count / self.total_polls
            if error_rate > 0.1:  # More than 10% error rate
                return False
        
        return True


class ApprovalPollingService:
    """
    Service for polling and processing pending approvals.
    
    This service runs continuously and:
    1. Polls for completed approvals
    2. Resumes paused workflows
    3. Handles timeouts and escalations
    4. Provides health checks and metrics
    """
    
    def __init__(self, config: Optional[PollingConfig] = None):
        self.config = config or PollingConfig()
        self.metrics = PollingMetrics()
        self._running = False
        self._polling_task: Optional[asyncio.Task] = None
        self._timeout_task: Optional[asyncio.Task] = None
        self._session_factory: Optional[async_sessionmaker] = None
        
        # Initialize database connection if URL provided
        if self.config.database_url:
            engine = create_async_engine(
                self.config.database_url,
                poolclass=NullPool,  # Use NullPool for background tasks
                echo=False
            )
            self._session_factory = async_sessionmaker(
                engine,
                class_=AsyncSession,
                expire_on_commit=False
            )
    
    @asynccontextmanager
    async def get_session(self):
        """Get a database session."""
        if self._session_factory:
            async with self._session_factory() as session:
                yield session
        else:
            # Fallback to getting session from main app
            from core_platform.db.session import get_async_session
            async for session in get_async_session():
                yield session
    
    async def start(self):
        """Start the polling service."""
        if self._running:
            logger.warning("Polling service already running")
            return
        
        self._running = True
        logger.info("Starting approval polling service")
        
        # Start polling task
        self._polling_task = asyncio.create_task(self._poll_loop())
        
        # Start timeout check task
        self._timeout_task = asyncio.create_task(self._timeout_check_loop())
        
        logger.info("Approval polling service started")
    
    async def stop(self):
        """Stop the polling service."""
        if not self._running:
            return
        
        logger.info("Stopping approval polling service")
        self._running = False
        
        # Cancel tasks
        if self._polling_task:
            self._polling_task.cancel()
            try:
                await self._polling_task
            except asyncio.CancelledError:
                pass
        
        if self._timeout_task:
            self._timeout_task.cancel()
            try:
                await self._timeout_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Approval polling service stopped")
    
    async def _poll_loop(self):
        """Main polling loop."""
        while self._running:
            try:
                await self._poll_once()
                await asyncio.sleep(self.config.poll_interval_seconds)
            except Exception as e:
                logger.error(f"Error in polling loop: {str(e)}")
                self.metrics.errors_count += 1
                self.metrics.last_error = str(e)
                self.metrics.last_error_time = datetime.now(timezone.utc)
                
                # Wait a bit longer after error
                await asyncio.sleep(self.config.poll_interval_seconds * 2)
    
    async def _poll_once(self):
        """Single polling iteration."""
        start_time = datetime.now(timezone.utc)
        self.metrics.total_polls += 1
        self.metrics.last_poll_time = start_time
        
        logger.debug(f"Starting poll iteration {self.metrics.total_polls}")
        
        async with self.get_session() as session:
            approval_repo = ApprovalRepository(session)
            execution_repo = WorkflowExecutionRepository(session)
            
            # 1. Get pending approvals for polling
            pending_approvals = await approval_repo.get_pending_approvals_for_polling(
                batch_size=self.config.batch_size,
                stale_after_seconds=self.config.stale_after_seconds
            )
            
            self.metrics.active_approvals = len(pending_approvals)
            
            # 2. Check for recently completed approvals
            completed_approvals = await approval_repo.get_completed_approvals_for_resume()
            
            if completed_approvals:
                logger.info(f"Found {len(completed_approvals)} completed approvals")
                self.metrics.approvals_processed += len(completed_approvals)
                
                # Group by workflow for efficient resumption
                workflows_to_resume = {}
                for approval in completed_approvals:
                    if approval.workflow_run_id not in workflows_to_resume:
                        workflows_to_resume[approval.workflow_run_id] = []
                    workflows_to_resume[approval.workflow_run_id].append(approval)
                
                # Resume workflows
                for workflow_id, approvals in workflows_to_resume.items():
                    await self._resume_workflow(workflow_id, approvals, session)
            
            # 3. Check for paused workflows ready to resume
            ready_executions = await execution_repo.get_paused_executions_with_completed_approvals()
            
            if ready_executions:
                logger.info(f"Found {len(ready_executions)} workflows ready to resume")
                for execution in ready_executions:
                    await self._resume_workflow_execution(execution, session)
            
            self.metrics.paused_workflows = len(ready_executions)
        
        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        logger.debug(f"Poll iteration {self.metrics.total_polls} completed in {duration:.2f}s")
    
    async def _timeout_check_loop(self):
        """Loop for checking timeouts."""
        while self._running:
            try:
                await self._check_timeouts()
                await asyncio.sleep(self.config.timeout_check_interval)
            except Exception as e:
                logger.error(f"Error in timeout check loop: {str(e)}")
                await asyncio.sleep(self.config.timeout_check_interval)
    
    async def _check_timeouts(self):
        """Check for timed out approvals."""
        logger.debug("Checking for timed out approvals")
        
        async with self.get_session() as session:
            approval_repo = ApprovalRepository(session)
            
            # Check and update timed out approvals
            timed_out = await approval_repo.check_and_timeout_approvals()
            
            if timed_out:
                logger.info(f"Found {len(timed_out)} timed out approvals")
                self.metrics.timeouts_processed += len(timed_out)
                
                # Handle escalation or workflow failure
                for approval in timed_out:
                    if approval.escalation_path:
                        # Try to escalate
                        new_approver = await approval_repo.escalate_approval(approval.id)
                        if new_approver:
                            logger.info(f"Escalated approval {approval.id} to {new_approver}")
                        else:
                            # No more escalation levels, fail the workflow
                            await self._fail_workflow(approval.workflow_run_id, "Approval timeout", session)
                    else:
                        # No escalation path, fail the workflow
                        await self._fail_workflow(approval.workflow_run_id, "Approval timeout", session)
    
    async def _resume_workflow(
        self,
        workflow_id: str,
        approvals: List[ApprovalRequest],
        session: AsyncSession
    ):
        """Resume a workflow after approval completion."""
        try:
            logger.info(f"Resuming workflow {workflow_id}")
            
            # Import here to avoid circular dependency
            from flow.core.workflow_resumption import resume_workflow_with_approvals
            
            # Resume the workflow
            success = await resume_workflow_with_approvals(
                workflow_id=workflow_id,
                completed_approvals=approvals,
                session=session
            )
            
            if success:
                self.metrics.workflows_resumed += 1
                logger.info(f"Successfully resumed workflow {workflow_id}")
            else:
                logger.error(f"Failed to resume workflow {workflow_id}")
                
        except Exception as e:
            logger.error(f"Error resuming workflow {workflow_id}: {str(e)}")
            self.metrics.errors_count += 1
    
    async def _resume_workflow_execution(self, execution, session: AsyncSession):
        """Resume a workflow execution."""
        try:
            logger.info(f"Resuming workflow execution {execution.id}")
            
            # Import here to avoid circular dependency
            from flow.core.workflow_resumption import resume_paused_workflow
            
            # Resume the workflow
            success = await resume_paused_workflow(
                execution=execution,
                session=session
            )
            
            if success:
                self.metrics.workflows_resumed += 1
                logger.info(f"Successfully resumed workflow execution {execution.id}")
            else:
                logger.error(f"Failed to resume workflow execution {execution.id}")
                
        except Exception as e:
            logger.error(f"Error resuming workflow execution {execution.id}: {str(e)}")
            self.metrics.errors_count += 1
    
    async def _fail_workflow(self, workflow_id: str, reason: str, session: AsyncSession):
        """Mark a workflow as failed."""
        try:
            execution_repo = WorkflowExecutionRepository(session)
            
            # Update workflow state to failed
            await execution_repo.update_execution_state(
                workflow_run_id=workflow_id,
                state="failed",
                context={"failure_reason": reason}
            )
            
            logger.warning(f"Marked workflow {workflow_id} as failed: {reason}")
            
        except Exception as e:
            logger.error(f"Error failing workflow {workflow_id}: {str(e)}")
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get current metrics."""
        return self.metrics.to_dict()
    
    def is_healthy(self) -> bool:
        """Check if service is healthy."""
        return self._running and self.metrics.is_healthy()


# Global service instance
_polling_service: Optional[ApprovalPollingService] = None


def get_polling_service(config: Optional[PollingConfig] = None) -> ApprovalPollingService:
    """Get or create the global polling service instance."""
    global _polling_service
    if _polling_service is None:
        _polling_service = ApprovalPollingService(config)
    return _polling_service


async def start_polling_service(config: Optional[PollingConfig] = None):
    """Start the global polling service."""
    service = get_polling_service(config)
    await service.start()
    return service


async def stop_polling_service():
    """Stop the global polling service."""
    global _polling_service
    if _polling_service:
        await _polling_service.stop()
        _polling_service = None