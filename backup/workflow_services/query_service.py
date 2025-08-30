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

logger = logging.getLogger(__name__)


class WorkflowQueryService:
    """
    Service for querying workflow execution data.

    Provides methods to:
    - Get workflow runs by target entity
    - Get current step waiting for approval
    - Get step run details
    - Update step decisions
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_workflow_run_by_target(
        self,
        target_type: str,
        target_id: UUID,
        account_id: UUID
    ) -> Optional[WorkflowRun]:
        """
        Get the latest workflow run for a target entity.

        Args:
            target_type: Entity type (e.g., 'CapexProposal')
            target_id: Entity ID
            account_id: Account ID for security

        Returns:
            Latest WorkflowRun if found
        """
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
        return result.scalar_one_or_none()

    async def get_workflow_run(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> Optional[WorkflowRun]:
        """
        Get workflow run by ID.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security

        Returns:
            WorkflowRun if found
        """
        stmt = select(WorkflowRun).where(
            and_(
                WorkflowRun.id == workflow_run_id,
                WorkflowRun.account_id == account_id
            )
        ).options(
            selectinload(WorkflowRun.steps)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_current_approval_step(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> Optional[StepRun]:
        """
        Get the current step waiting for approval.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security

        Returns:
            Current StepRun waiting for approval
        """
        stmt = select(StepRun).where(
            and_(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.account_id == account_id,
                StepRun.step_type == 'approval',
                StepRun.status.in_(['pending', 'running'])
            )
        ).order_by(
            StepRun.created_at
        ).limit(1)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_step_run(
        self,
        step_run_id: UUID,
        account_id: UUID
    ) -> Optional[StepRun]:
        """
        Get step run by ID.

        Args:
            step_run_id: Step run ID
            account_id: Account ID for security

        Returns:
            StepRun if found
        """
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

    async def get_step_runs_for_workflow(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> List[StepRun]:
        """
        Get all step runs for a workflow.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security

        Returns:
            List of StepRuns
        """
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

    async def update_step_decision(
        self,
        step_run_id: UUID,
        account_id: UUID,
        user_id: UUID,
        decision: str,
        comment: Optional[str] = None,
        approved_amount: Optional[float] = None
    ) -> Optional[StepRun]:
        """
        Update step run with approval decision.

        Args:
            step_run_id: Step run ID
            account_id: Account ID for security
            user_id: User making the decision
            decision: Decision (approved/rejected)
            comment: Optional comment
            approved_amount: Optional approved amount

        Returns:
            Updated StepRun
        """
        step_run = await self.get_step_run(step_run_id, account_id)
        if not step_run:
            return None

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

        await self.session.commit()

        # Reload with workflow_run relationship
        stmt = select(StepRun).where(
            StepRun.id == step_run_id
        ).options(
            selectinload(StepRun.workflow_run)
        )
        result = await self.session.execute(stmt)
        step_run = result.scalar_one_or_none()

        return step_run

    async def get_workflow_steps_display(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> List[Dict[str, Any]]:
        """
        Get workflow steps formatted for display.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security

        Returns:
            List of step display data
        """
        workflow_run = await self.get_workflow_run(workflow_run_id, account_id)
        if not workflow_run:
            return []

        step_runs = await self.get_step_runs_for_workflow(workflow_run_id, account_id)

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
                step_display['required_approvers'] = 1  # Can be from config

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

        return steps_display

    async def get_pending_approval_steps(
        self,
        account_id: UUID,
        user_id: Optional[UUID] = None
    ) -> List[StepRun]:
        """
        Get all pending approval steps.

        Args:
            account_id: Account ID
            user_id: Optional user filter

        Returns:
            List of pending approval StepRuns
        """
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
        )

        result = await self.session.execute(stmt)
        step_runs = list(result.scalars().all())
        
        # Filter by assigned user if provided (done in Python since we're using JSON field)
        if user_id:
            filtered_steps = []
            for step_run in step_runs:
                assigned_to = step_run.context.get('assigned_to', []) if step_run.context else []
                if not assigned_to or str(user_id) in assigned_to:
                    filtered_steps.append(step_run)
            return filtered_steps
        
        return step_runs
