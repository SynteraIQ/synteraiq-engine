"""
Workflow Query Service

Service for querying workflow runs and step runs.
Provides real workflow data for approval integration.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload

from core_platform.entities.workflow import WorkflowRun, StepRun
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.base_service import BaseService
from core_platform.utils.transaction import transactional
from core_platform.exceptions.business import ValidationException, BusinessException
from core_platform.utils.logging import get_logger, log_timing

# Configuration constants
VALID_DECISIONS = ['approved', 'rejected']
DEFAULT_REQUIRED_APPROVERS = 1
MAX_PENDING_STEPS_QUERY = 100
STEP_QUERY_TIMEOUT_SECONDS = 30

logger = get_logger(__name__)


class WorkflowQueryService(BaseService):
    """
    Service for querying workflow execution data.

    Provides methods to:
    - Get workflow runs by target entity
    - Get current step waiting for approval
    - Get step run details
    - Update step decisions
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)
    
    def get_service_name(self) -> str:
        """Required by BaseService"""
        return "WorkflowQueryService"

    # Read-only operations don't need transactions
    async def get_workflow_run_by_target(
        self,
        target_type: str,
        target_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[WorkflowRun]]:
        """
        Get the latest workflow run for a target entity.

        Args:
            target_type: Entity type (e.g., 'CapexProposal')
            target_id: Entity ID
            account_id: Account ID for security

        Returns:
            ServiceResult containing Latest WorkflowRun if found
        """
        try:
            stmt = select(WorkflowRun).where(
                and_(
                    WorkflowRun.target_type == target_type,
                    WorkflowRun.target_id == target_id,
                    WorkflowRun.account_id == account_id
                )
            ).options(
                selectinload(WorkflowRun.steps)
            ).order_by(
                WorkflowRun.created_at.desc()
            ).limit(1)

            result = await self.session.execute(stmt)
            workflow_run = result.scalar_one_or_none()
            
            return ServiceResult.success_result(
                message=f"Found workflow run for {target_type}" if workflow_run else f"No workflow run for {target_type}",
                data=workflow_run,
                metadata={
                    "target_type": target_type,
                    "target_id": str(target_id),
                    "found": workflow_run is not None
                }
            )
        except Exception as e:
            logger.error(f"Failed to get workflow run by target: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve workflow run",
                errors=[f"System error: {str(e)}"],
                metadata={"target_type": target_type, "target_id": str(target_id)}
            )

    # Read-only operations don't need transactions
    async def get_workflow_run(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[WorkflowRun]]:
        """
        Get workflow run by ID.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security

        Returns:
            ServiceResult containing WorkflowRun if found
        """
        try:
            stmt = select(WorkflowRun).where(
                and_(
                    WorkflowRun.id == workflow_run_id,
                    WorkflowRun.account_id == account_id
                )
            ).options(
                selectinload(WorkflowRun.steps)
            )

            result = await self.session.execute(stmt)
            workflow_run = result.scalar_one_or_none()
            
            return ServiceResult.success_result(
                message=f"Found workflow run" if workflow_run else "Workflow run not found",
                data=workflow_run,
                metadata={
                    "workflow_run_id": str(workflow_run_id),
                    "found": workflow_run is not None
                }
            )
        except Exception as e:
            logger.error(f"Failed to get workflow run: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve workflow run",
                errors=[f"System error: {str(e)}"],
                metadata={"workflow_run_id": str(workflow_run_id)}
            )

    async def _get_current_approval_step_internal(
        self,
        workflow_run_id: UUID,
        account_id: UUID,
        user_id: Optional[UUID] = None
    ) -> Optional[StepRun]:
        """
        Internal method: Get the current step waiting for approval.
        Returns entity directly for service-to-service calls.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security
            user_id: Optional user ID to filter by assignment

        Returns:
            Current StepRun waiting for approval or None
        """
        try:
            # Include 'waiting' for approval steps that are waiting for signals
            stmt = select(StepRun).where(
                and_(
                    StepRun.workflow_run_id == workflow_run_id,
                    StepRun.account_id == account_id,
                    StepRun.step_type == 'approval',
                    StepRun.status.in_(['pending', 'running', 'waiting'])
                )
            ).order_by(
                StepRun.created_at
            )

            result = await self.session.execute(stmt)
            step_runs = list(result.scalars().all())

            # Filter by assigned user if provided
            if user_id and step_runs:
                for step_run in step_runs:
                    assigned_to = step_run.context.get('assigned_to', []) if step_run.context else []
                    # If no assignment specified or user is in assigned list, return this step
                    if not assigned_to or str(user_id) in assigned_to:
                        return step_run
                return None  # No step assigned to this user

            # Return first step if no user filter
            return step_runs[0] if step_runs else None
            
        except Exception as e:
            logger.error(f"Failed to get current approval step: {e}", exc_info=True)
            raise BusinessException(f"Failed to retrieve current approval step: {str(e)}")

    # Read-only operations don't need transactions
    async def get_current_approval_step(
        self,
        workflow_run_id: UUID,
        account_id: UUID,
        user_id: Optional[UUID] = None
    ) -> ServiceResult[Optional[StepRun]]:
        """
        Router-facing method: Get the current step waiting for approval.
        Returns ServiceResult for API boundary.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security
            user_id: Optional user ID to filter by assignment

        Returns:
            ServiceResult containing Current StepRun waiting for approval
        """
        try:
            step_run = await self._get_current_approval_step_internal(workflow_run_id, account_id, user_id)
            return ServiceResult.success_result(
                message="Found current approval step" if step_run else "No pending approval step",
                data=step_run,
                metadata={
                    "workflow_run_id": str(workflow_run_id),
                    "has_pending_approval": step_run is not None
                }
            )
        except Exception as e:
            logger.error(f"Failed to get current approval step: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve current approval step",
                errors=[f"System error: {str(e)}"],
                metadata={"workflow_run_id": str(workflow_run_id)}
            )

    async def _get_step_run_internal(
        self,
        step_run_id: UUID,
        account_id: UUID
    ) -> Optional[StepRun]:
        """
        Internal method: Get step run by ID.
        Returns entity directly for service-to-service calls.

        Args:
            step_run_id: Step run ID
            account_id: Account ID for security

        Returns:
            StepRun if found, None otherwise
        """
        try:
            stmt = select(StepRun).where(
                and_(
                    StepRun.id == step_run_id,
                    StepRun.account_id == account_id
                )
            ).options(
                selectinload(StepRun.workflow_run)
            )

            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
            
        except Exception as e:
            logger.error(f"Failed to get step run: {e}", exc_info=True)
            raise BusinessException(f"Failed to retrieve step run: {str(e)}")

    # Read-only operations don't need transactions
    async def get_step_run(
        self,
        step_run_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[StepRun]]:
        """
        Router-facing method: Get step run by ID.
        Returns ServiceResult for API boundary.

        Args:
            step_run_id: Step run ID
            account_id: Account ID for security

        Returns:
            ServiceResult containing StepRun if found
        """
        try:
            step_run = await self._get_step_run_internal(step_run_id, account_id)
            return ServiceResult.success_result(
                message="Found step run" if step_run else "Step run not found",
                data=step_run,
                metadata={
                    "step_run_id": str(step_run_id),
                    "found": step_run is not None
                }
            )
        except Exception as e:
            logger.error(f"Failed to get step run: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve step run",
                errors=[f"System error: {str(e)}"],
                metadata={"step_run_id": str(step_run_id)}
            )

    async def _get_step_runs_for_workflow_internal(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> List[StepRun]:
        """
        Internal method: Get all step runs for a workflow.
        Returns entities directly for service-to-service calls.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security

        Returns:
            List of StepRuns
        """
        try:
            stmt = select(StepRun).where(
                and_(
                    StepRun.workflow_run_id == workflow_run_id,
                    StepRun.account_id == account_id
                )
            ).order_by(
                StepRun.created_at
            )

            result = await self.session.execute(stmt)
            return list(result.scalars().all())
            
        except Exception as e:
            logger.error(f"Failed to get step runs for workflow: {e}", exc_info=True)
            raise BusinessException(f"Failed to retrieve step runs: {str(e)}")

    # Read-only operations don't need transactions
    async def get_step_runs_for_workflow(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> ServiceResult[List[StepRun]]:
        """
        Router-facing method: Get all step runs for a workflow.
        Returns ServiceResult for API boundary.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security

        Returns:
            ServiceResult containing List of StepRuns
        """
        try:
            step_runs = await self._get_step_runs_for_workflow_internal(workflow_run_id, account_id)
            
            return ServiceResult.success_result(
                message=f"Found {len(step_runs)} step runs",
                data=step_runs,
                metadata={
                    "workflow_run_id": str(workflow_run_id),
                    "count": len(step_runs)
                }
            )
        except Exception as e:
            logger.error(f"Failed to get step runs for workflow: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve step runs",
                errors=[f"System error: {str(e)}"],
                metadata={"workflow_run_id": str(workflow_run_id)}
            )

    async def _update_step_decision_internal(
        self,
        step_run_id: UUID,
        account_id: UUID,
        user_id: UUID,
        decision: str,
        comment: Optional[str] = None,
        approved_amount: Optional[float] = None
    ) -> Optional[StepRun]:
        """
        Internal method: Update step run with approval decision.
        Returns entity directly for service-to-service calls.

        Args:
            step_run_id: Step run ID
            account_id: Account ID for security
            user_id: User making the decision
            decision: Decision (approved/rejected)
            comment: Optional comment
            approved_amount: Optional approved amount

        Returns:
            Updated StepRun if successful, None if step not found
        """
        try:
            # Validate decision
            if decision not in VALID_DECISIONS:
                raise ValidationException(f"Decision must be one of {VALID_DECISIONS}, got: {decision}")
            
            step_run = await self._get_step_run_internal(step_run_id, account_id)
            if not step_run:
                raise ValidationException("Step run not found")

            # Update decisions field in context
            if not step_run.context:
                step_run.context = {}
            
            if 'decisions' not in step_run.context:
                step_run.context['decisions'] = []

            # Add new decision
            decision_data = {
                'user_id': str(user_id),
                'decision': decision,
                'timestamp': datetime.utcnow().isoformat(),
                'comment': comment
            }

            if approved_amount is not None:
                decision_data['approved_amount'] = approved_amount

            step_run.context['decisions'].append(decision_data)

            # Update status based on decision
            if decision == 'approved':
                step_run.status = 'completed'
                step_run.completed_by = user_id
            elif decision == 'rejected':
                step_run.status = 'failed'
                step_run.error_message = f"Rejected: {comment or 'No reason provided'}"

            step_run.completed_at = datetime.utcnow()
            step_run.updated_at = datetime.utcnow()

            # Note: Transaction handled by calling method's @transactional decorator

            # Reload with workflow_run relationship
            stmt = select(StepRun).where(
                StepRun.id == step_run_id
            ).options(
                selectinload(StepRun.workflow_run)
            )
            result = await self.session.execute(stmt)
            updated_step_run = result.scalar_one_or_none()
            
            return updated_step_run
            
        except Exception as e:
            logger.error(f"Failed to update step decision: {e}", exc_info=True)
            raise BusinessException(f"Failed to update step decision: {str(e)}")

    @transactional()
    async def update_step_decision(
        self,
        step_run_id: UUID,
        account_id: UUID,
        user_id: UUID,
        decision: str,
        comment: Optional[str] = None,
        approved_amount: Optional[float] = None
    ) -> ServiceResult[Optional[StepRun]]:
        """
        Router-facing method: Update step run with approval decision.
        Returns ServiceResult for API boundary.

        Args:
            step_run_id: Step run ID
            account_id: Account ID for security
            user_id: User making the decision
            decision: Decision (approved/rejected)
            comment: Optional comment
            approved_amount: Optional approved amount

        Returns:
            ServiceResult containing Updated StepRun
        """
        try:
            updated_step_run = await self._update_step_decision_internal(
                step_run_id, account_id, user_id, decision, comment, approved_amount
            )
            return ServiceResult.success_result(
                message=f"Step {decision} successfully",
                data=updated_step_run,
                metadata={
                    "step_run_id": str(step_run_id),
                    "decision": decision,
                    "user_id": str(user_id),
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
        except Exception as e:
            logger.error(f"Failed to update step decision: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update step decision",
                errors=[f"System error: {str(e)}"],
                metadata={"step_run_id": str(step_run_id), "decision": decision}
            )

    # Read-only operations don't need transactions
    async def get_workflow_steps_display(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get workflow steps formatted for display.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security

        Returns:
            ServiceResult containing List of step display data
        """
        try:
            workflow_run_result = await self.get_workflow_run(workflow_run_id, account_id)
            if not workflow_run_result.success or not workflow_run_result.data:
                return ServiceResult.success_result(
                    message="No workflow run found",
                    data=[],
                    metadata={"workflow_run_id": str(workflow_run_id)}
                )

            step_runs_result = await self.get_step_runs_for_workflow(workflow_run_id, account_id)
            if not step_runs_result.success:
                return step_runs_result
            
            step_runs = step_runs_result.data

            steps_display = []
            for idx, step_run in enumerate(step_runs, 1):
                # Map step run to display format
                step_display = {
                    'step_number': idx,
                    'step_id': str(step_run.id),
                    'name': step_run.step_name,
                    'type': step_run.step_type,
                    'status': step_run.status,
                    'started_at': step_run.started_at.isoformat() if step_run.started_at else None,
                    'completed_at': step_run.completed_at.isoformat() if step_run.completed_at else None
                }

                # Add approval-specific fields
                if step_run.step_type == 'approval':
                    step_display['approval_level'] = f"Level {idx}"
                    step_display['required_approvers'] = DEFAULT_REQUIRED_APPROVERS

                    # Extract approvers from assigned_to or config
                    assigned_to = step_run.context.get('assigned_to', []) if step_run.context else []
                    if assigned_to:
                        step_display['approvers'] = [
                            {'id': approver, 'name': f"Approver {approver}"}
                            for approver in assigned_to
                        ]

                    # Add decisions if any
                    decisions = step_run.context.get('decisions', []) if step_run.context else []
                    if decisions:
                        step_display['decisions'] = decisions

                steps_display.append(step_display)

            return ServiceResult.success_result(
                message=f"Retrieved {len(steps_display)} workflow steps",
                data=steps_display,
                metadata={
                    "workflow_run_id": str(workflow_run_id),
                    "step_count": len(steps_display)
                }
            )
            
        except Exception as e:
            logger.error(f"Failed to get workflow steps display: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve workflow steps display",
                errors=[f"System error: {str(e)}"],
                metadata={"workflow_run_id": str(workflow_run_id)}
            )

    # Read-only operations don't need transactions
    async def get_pending_approval_steps(
        self,
        account_id: UUID,
        user_id: Optional[UUID] = None
    ) -> ServiceResult[List[StepRun]]:
        """
        Get all pending approval steps.

        Args:
            account_id: Account ID
            user_id: Optional user filter

        Returns:
            ServiceResult containing List of pending approval StepRuns
        """
        try:
            stmt = select(StepRun).where(
                and_(
                    StepRun.account_id == account_id,
                    StepRun.step_type == 'approval',
                    StepRun.status.in_(['pending', 'running'])
                )
            )

            # Filter by assigned user if provided
            if user_id:
                # Note: For JSON field filtering, we need to use JSON operators
                # For now, we'll filter in Python after loading
                pass

            stmt = stmt.options(
                selectinload(StepRun.workflow_run)
            ).order_by(
                StepRun.created_at.desc()
            ).limit(MAX_PENDING_STEPS_QUERY)

            result = await self.session.execute(stmt)
            step_runs = list(result.scalars().all())
            
            # Filter by assigned user if provided (done in Python since we're using JSON field)
            if user_id:
                filtered_steps = []
                for step_run in step_runs:
                    assigned_to = step_run.context.get('assigned_to', []) if step_run.context else []
                    if not assigned_to or str(user_id) in assigned_to:
                        filtered_steps.append(step_run)
                step_runs = filtered_steps
            
            return ServiceResult.success_result(
                message=f"Found {len(step_runs)} pending approval steps",
                data=step_runs,
                metadata={
                    "account_id": str(account_id),
                    "user_id": str(user_id) if user_id else None,
                    "count": len(step_runs)
                }
            )
            
        except Exception as e:
            logger.error(f"Failed to get pending approval steps: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve pending approval steps",
                errors=[f"System error: {str(e)}"],
                metadata={"account_id": str(account_id)}
            )
