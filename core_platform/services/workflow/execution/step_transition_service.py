"""
Workflow Step Transition Service

Handles step run queries and transitions.
Simple service for retrieving step run information.
"""

from typing import Any, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.workflow.step_run import StepRunRepository
from core_platform.utils.logging import get_logger


class WorkflowStepTransitionService:
    """Service for step run queries."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self._step_repo = StepRunRepository(session)
        self.logger = get_logger(__name__)

    def get_service_name(self) -> str:
        """Required by BaseService"""
        return "WorkflowStepTransitionService"

    async def get_steps_for_run(self, run_id: UUID) -> List[Any]:
        """
        Get all steps for a workflow run.

        Args:
            run_id: The workflow run ID

        Returns:
            List of step runs
        """
        return await self._step_repo.find_by_workflow_run(run_id)

    async def get_step_run_by_id(self, step_run_id: UUID) -> Optional[Any]:
        """
        Get a step run by ID.

        Args:
            step_run_id: The step run ID

        Returns:
            Step run entity or None
        """
        return await self._step_repo.get_by_id(step_run_id)
