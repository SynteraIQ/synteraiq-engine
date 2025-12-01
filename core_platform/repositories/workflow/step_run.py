"""
Step Run Repository

Data access layer for StepRun entities.
"""
from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, update
from sqlalchemy import nullsfirst
from datetime import datetime

from core_platform.entities.workflow import StepRun
from core_platform.repositories.base_repository import BaseRepository

class StepRunRepository(BaseRepository[StepRun]):
    """Repository for StepRun entities."""

    def __init__(self, session: AsyncSession):
        super().__init__(StepRun, session)

    async def find_by_workflow_run(
        self,
        workflow_run_id: UUID,
        status: Optional[str] = None
    ) -> List[StepRun]:
        """
        Find all step runs for a workflow run.

        Args:
            workflow_run_id: Workflow run UUID
            status: Optional status filter

        Returns:
            List of StepRun entities
        """
        stmt = select(StepRun).where(
            StepRun.workflow_run_id == workflow_run_id
        )

        if status:
            stmt = stmt.where(StepRun.status == status)

        # Order by sequence, then by parent_group_id (NULL first for top-level steps),
        # then by created_at to maintain order within groups
        stmt = stmt.order_by(
            StepRun.sequence,
            nullsfirst(StepRun.parent_group_id),  # Top-level steps first, then children grouped by parent
            StepRun.created_at
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_by_workflow_run_id(
        self,
        workflow_run_id: UUID,
        status: Optional[str] = None
    ) -> List[StepRun]:
        """
        Alias for find_by_workflow_run (for naming consistency).

        Args:
            workflow_run_id: Workflow run UUID
            status: Optional status filter

        Returns:
            List of StepRun entities
        """
        return await self.find_by_workflow_run(workflow_run_id, status)

    async def find_by_workflow_run_ids(
        self,
        workflow_run_ids: List[UUID]
    ) -> List[StepRun]:
        """
        Batch fetch step runs for multiple workflow runs.

        Args:
            workflow_run_ids: List of workflow run UUIDs

        Returns:
            List of StepRun entities for all specified workflows
        """
        if not workflow_run_ids:
            return []

        stmt = select(StepRun).where(
            StepRun.workflow_run_id.in_(workflow_run_ids)
        ).order_by(
            StepRun.workflow_run_id,
            StepRun.sequence,
            StepRun.created_at
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_workflow_and_step_id(
        self,
        workflow_run_id: UUID,
        step_id: str
    ) -> Optional[StepRun]:
        """
        Get a specific step run by workflow run ID and step ID.

        Args:
            workflow_run_id: Workflow run UUID
            step_id: Step ID string

        Returns:
            StepRun entity or None if not found
        """
        stmt = select(StepRun).where(
            and_(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.step_definition_id == step_id
            )
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_workflow_run_and_step_id(
        self,
        workflow_run_id: UUID,
        step_id: str
    ) -> Optional[StepRun]:
        """
        Alias for get_by_workflow_and_step_id (for naming consistency).

        Args:
            workflow_run_id: Workflow run UUID
            step_id: Step ID string

        Returns:
            StepRun entity or None if not found
        """
        return await self.get_by_workflow_and_step_id(workflow_run_id, step_id)

    async def find_approval_steps(
        self,
        account_id: UUID,
        limit: int = 100,
        offset: int = 0
    ) -> List[StepRun]:
        """
        Find all approval step runs for an account.

        Args:
            account_id: Account UUID
            limit: Maximum results
            offset: Pagination offset

        Returns:
            List of approval StepRun entities
        """
        stmt = select(StepRun).where(
            and_(
                StepRun.account_id == account_id,
                StepRun.step_type == 'approval'
            )
        ).limit(limit).offset(offset).order_by(StepRun.created_at.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_approval_decision(
        self,
        step_run_id: UUID,
        approved: bool,
        user_id: UUID,
        comment: Optional[str] = None
    ) -> Optional[StepRun]:
        """
        Update a step run with approval decision.

        Args:
            step_run_id: Step run UUID
            approved: Whether approved or rejected
            user_id: User making the decision
            comment: Optional comment

        Returns:
            Updated StepRun entity
        """
        decisions = {
            "approved": approved,
            "decided_by": str(user_id),
            "decided_at": datetime.utcnow().isoformat(),
            "comment": comment
        }

        stmt = update(StepRun).where(
            StepRun.id == step_run_id
        ).values(
            status="COMPLETED",
            decisions=decisions,
            completed_by=user_id,
            end_time=datetime.utcnow(),
            updated_by=user_id,
            updated_at=datetime.utcnow()
        ).returning(StepRun)

        result = await self.session.execute(stmt)
        # Note: Caller handles commit via FastAPI dependency injection

        return result.scalar_one_or_none()

    async def get_current_step(self, workflow_run_id: UUID) -> Optional[StepRun]:
        """
        Get the current active step for a workflow run.

        Args:
            workflow_run_id: Workflow run UUID

        Returns:
            Current StepRun entity or None if no active step
        """
        stmt = select(StepRun).where(
            and_(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.status.in_(["pending", "running", "paused", "waiting"])
            )
        ).order_by(StepRun.created_at.asc()).limit(1)  # Get only the first/oldest active step

        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def find_pending_actions(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        user_id: Optional[UUID] = None,
        limit: int = 50
    ) -> List[tuple[StepRun, Any]]:
        """
        Find pending step runs requiring action with their workflow runs.

        Returns step runs with status pending/waiting_approval/in_progress
        that belong to active workflow runs.

        Args:
            account_id: Account UUID for tenant isolation
            workspace_id: Optional workspace filter
            entity_type: Optional entity type filter (e.g., 'capex_proposal')
            user_id: Optional user filter (checks assigned_to in context)
            limit: Maximum results

        Returns:
            List of tuples (StepRun, WorkflowRun)
        """
        from core_platform.entities.workflow import WorkflowRun

        # Build filters for step runs
        filters = [
            StepRun.account_id == account_id,
            StepRun.status.in_(['pending', 'waiting_approval', 'in_progress'])
        ]

        if workspace_id:
            filters.append(StepRun.workspace_id == workspace_id)

        # Join with workflow run
        stmt = select(StepRun, WorkflowRun).join(
            WorkflowRun, StepRun.workflow_run_id == WorkflowRun.id
        ).where(and_(*filters))

        # Filter by entity type if specified
        if entity_type:
            stmt = stmt.where(WorkflowRun.entity_type == entity_type)

        # Only include active workflow runs
        stmt = stmt.where(
            WorkflowRun.status.in_(['running', 'pending', 'waiting_approval'])
        )

        # Order by creation date (oldest first - FIFO)
        stmt = stmt.order_by(StepRun.created_at.asc()).limit(limit)

        result = await self.session.execute(stmt)
        return list(result.all())

    async def get_by_id_with_workflow(
        self,
        step_run_id: UUID
    ) -> Optional[StepRun]:
        """
        Get a step run by ID with workflow_run relationship preloaded.

        Args:
            step_run_id: Step run UUID

        Returns:
            StepRun with workflow_run loaded or None
        """
        from sqlalchemy.orm import selectinload

        stmt = select(StepRun).where(
            StepRun.id == step_run_id
        ).options(
            selectinload(StepRun.workflow_run)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
