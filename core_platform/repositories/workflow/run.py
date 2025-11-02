"""
Repository layer for Workflow Run operations.

Handles workflow execution tracking, including creating runs with
immutable definition snapshots and managing step execution state.
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4
from datetime import datetime, timedelta
from sqlalchemy import select, and_, or_, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.workflow import WorkflowRun, StepRun
from core_platform.constants import (
    RUN_STATUS_PENDING,
    RUN_STATUS_RUNNING,
    RUN_STATUS_COMPLETED,
    RUN_STATUS_FAILED,
    STEP_STATUS_PENDING,
    STEP_STATUS_RUNNING,
    STEP_STATUS_COMPLETED,
    STEP_STATUS_FAILED,
    RunStatus,
    StepStatus
)
from core_platform.repositories.base_repository import BaseRepository

class WorkflowRunRepository(BaseRepository[WorkflowRun]):
    """Repository for workflow run operations."""

    def __init__(self, session: AsyncSession):
        super().__init__(WorkflowRun, session)

    async def create_run_with_snapshot(
        self,
        workflow_id: UUID,
        definition_id: Optional[UUID],
        definition_version: Optional[str],
        definition_snapshot: Dict[str, Any],
        target_entity_type: str,
        target_entity_id: UUID,
        context: Dict[str, Any],
        timeout_minutes: Optional[int] = 1440,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        started_by: Optional[UUID] = None
    ) -> WorkflowRun:
        """
        Create a new workflow run with immutable definition snapshot.

        Args:
            workflow_id: ID of the Workflow entity (legacy)
            definition_id: ID of WorkflowDefinition (canonical)
            definition_version: Version of the definition
            definition_snapshot: Complete workflow definition at execution time
            target_entity_type: Type of entity (e.g., "CapExProposal")
            target_entity_id: ID of the target entity
            context: Runtime context data
            timeout_minutes: Timeout in minutes (default 24 hours)

        Returns:
            Created WorkflowRun with initial state
        """
        # Calculate timeout and due_at
        now = datetime.utcnow()
        timeout_at = None
        due_at = None
        if timeout_minutes:
            timeout_at = now + timedelta(minutes=timeout_minutes)
            due_at = timeout_at  # Use same value for SLA tracking

        # Enhance context with audit metadata
        enhanced_context = context or {}
        enhanced_context['audit'] = {
            'run_started_at': now.isoformat(),
            'initiated_from': 'workflow_execution_service',
            'definition_version': definition_version,
            'snapshot_taken': True,
            'timeout_minutes': timeout_minutes,
            'target': {
                'type': target_entity_type,
                'id': str(target_entity_id)
            }
        }

        # Store definition snapshot, version, and timeout info in context since entity doesn't have these fields
        enhanced_context['definition_snapshot'] = definition_snapshot
        enhanced_context['definition_version'] = definition_version
        if timeout_at:
            enhanced_context['timeout_at'] = timeout_at.isoformat()
        if due_at:
            enhanced_context['due_at'] = due_at.isoformat()

        # Generate a unique run number
        run_id = uuid4()
        run_number = f"WR-{now.strftime('%Y%m%d')}-{str(run_id)[:8].upper()}"

        # Create the run with only the fields that exist on the entity
        # Valid statuses: running, completed, failed, cancelled, paused
        workflow_run = WorkflowRun(
            id=run_id,
            workflow_definition_id=definition_id or workflow_id,  # Use definition_id if available, fallback to workflow_id
            entity_type=target_entity_type,
            entity_id=target_entity_id,
            status="running",  # Use "running" instead of "pending" (which is not a valid status)
            context=enhanced_context,
            started_at=now,
            account_id=account_id,
            workspace_id=workspace_id,
            run_number=run_number,
            started_by=started_by
        )

        self.session.add(workflow_run)
        await self.session.flush()

        return workflow_run

    async def seed_initial_step_runs(
        self,
        workflow_run_id: UUID,
        first_group_steps: List[Dict[str, Any]]
    ) -> List[StepRun]:
        """
        Create initial StepRun records for the first executable group.

        Args:
            workflow_run_id: ID of the workflow run
            first_group_steps: List of step definitions from first group

        Returns:
            List of created StepRun records
        """
        step_runs = []

        # Load parent workflow run to inherit tenant/workspace scope
        result = await self.session.execute(
            select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
        )
        parent_run = result.scalar_one_or_none()
        account_id = getattr(parent_run, 'account_id', None)
        workspace_id = getattr(parent_run, 'workspace_id', None)

        for step_def in first_group_steps:
            step_run = StepRun(
                id=uuid4(),
                workflow_run_id=workflow_run_id,
                step_id=step_def.get('id'),
                step_name=step_def.get('name', 'Step'),
                step_type=step_def.get('type', 'action'),
                status=STEP_STATUS_PENDING,
                context={
                    'step_config': step_def.get('config', {})
                },
                account_id=account_id,
                workspace_id=workspace_id
            )

            self.session.add(step_run)
            step_runs.append(step_run)

        await self.session.flush()
        return step_runs

    async def update_run_status(
        self,
        workflow_run_id: UUID,
        status: str,
        completed_at: Optional[datetime] = None
    ) -> Optional[WorkflowRun]:
        """
        Update the status of a workflow run.

        Args:
            workflow_run_id: ID of the workflow run
            status: New status
            completed_at: Completion timestamp (for terminal states)

        Returns:
            Updated WorkflowRun or None if not found
        """
        workflow_run = await self.get(workflow_run_id)
        if not workflow_run:
            return None

        workflow_run.status = status
        workflow_run.updated_at = datetime.utcnow()

        # Set completion time for terminal states
        if status in ['approved', 'rejected',
                      RUN_STATUS_COMPLETED, RUN_STATUS_FAILED]:
            workflow_run.completed_at = completed_at or datetime.utcnow()

        await self.session.flush()
        return workflow_run

    async def list_runs_by_target(
        self,
        target_entity_type: str,
        target_entity_id: UUID,
        account_id: Optional[UUID] = None,
        include_step_runs: bool = False,
        skip: int = 0,
        limit: int = 100
    ) -> Tuple[List[WorkflowRun], int]:
        """
        List workflow runs for a specific target entity.

        Args:
            target_entity_type: Type of entity
            target_entity_id: ID of the target entity
            account_id: Optional account ID for tenant isolation
            include_step_runs: Whether to eager load step runs
            skip: Pagination offset
            limit: Pagination limit

        Returns:
            Tuple of (runs list, total count)
        """
        # Base query
        filters = [
            WorkflowRun.target_entity_type == target_entity_type,
            WorkflowRun.target_entity_id == target_entity_id
        ]

        if account_id:
            filters.append(WorkflowRun.account_id == account_id)

        query = select(WorkflowRun).where(and_(*filters))

        # Optionally include step runs
        if include_step_runs:
            query = query.options(selectinload(WorkflowRun.step_runs))

        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar() or 0

        # Apply pagination and ordering
        query = query.order_by(WorkflowRun.created_at.desc())
        query = query.offset(skip).limit(limit)

        # Execute query
        result = await self.session.execute(query)
        runs = list(result.scalars().all())

        return runs, total

    async def get_run_with_steps(
        self,
        workflow_run_id: UUID
    ) -> Optional[WorkflowRun]:
        """
        Get a workflow run with all its step runs.

        Args:
            workflow_run_id: ID of the workflow run

        Returns:
            WorkflowRun with step_runs loaded or None
        """
        query = (
            select(WorkflowRun)
            .where(WorkflowRun.id == workflow_run_id)
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_id_with_steps(
        self,
        workflow_run_id: UUID
    ) -> Optional[WorkflowRun]:
        """
        Get a workflow run by ID with steps preloaded.

        Args:
            workflow_run_id: ID of the workflow run

        Returns:
            WorkflowRun with steps relationship loaded or None
        """
        query = (
            select(WorkflowRun)
            .where(WorkflowRun.id == workflow_run_id)
            .options(selectinload(WorkflowRun.steps))
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def count_by_workspace_and_year(
        self,
        workspace_id: Optional[UUID],
        year: int
    ) -> int:
        """
        Count workflow runs for a specific workspace and year.

        Used for generating sequential run numbers (e.g., WF-2025-000001).

        Args:
            workspace_id: Workspace ID (None for account-level workflows)
            year: Year to filter by

        Returns:
            Count of existing workflow runs matching the criteria
        """
        # Build run number pattern for the year (e.g., "WF-2025-%")
        pattern = f"WF-{year}-%"

        if workspace_id:
            # Count runs for specific workspace
            stmt = select(func.count(WorkflowRun.id)).where(
                WorkflowRun.workspace_id == workspace_id,
                WorkflowRun.run_number.like(pattern)
            )
        else:
            # Count account-level runs (workspace_id is NULL)
            stmt = select(func.count(WorkflowRun.id)).where(
                WorkflowRun.workspace_id.is_(None),
                WorkflowRun.run_number.like(pattern)
            )

        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def update_step_run(
        self,
        step_run_id: UUID,
        status: Optional[str] = None,
        assigned_to: Optional[List[str]] = None,
        approvals_received: Optional[List[str]] = None,
        started_at: Optional[datetime] = None,
        completed_at: Optional[datetime] = None
    ) -> Optional[StepRun]:
        """
        Update a step run record.

        Args:
            step_run_id: ID of the step run
            status: New status
            assigned_to: List of assigned users
            approvals_received: List of users who approved
            started_at: Start timestamp
            completed_at: Completion timestamp

        Returns:
            Updated StepRun or None if not found
        """
        query = select(StepRun).where(StepRun.id == step_run_id)
        result = await self.session.execute(query)
        step_run = result.scalar_one_or_none()

        if not step_run:
            return None

        if status is not None:
            step_run.status = status

        if assigned_to is not None:
            step_run.assigned_to = assigned_to

        if approvals_received is not None:
            step_run.approvals_received = approvals_received

        if started_at is not None:
            step_run.started_at = started_at

        if completed_at is not None:
            step_run.completed_at = completed_at

        step_run.updated_at = datetime.utcnow()

        await self.session.flush()
        return step_run

    async def create_step_run(
        self,
        workflow_run_id: UUID,
        step_id: str,
        status: str = STEP_STATUS_PENDING,
        assigned_to: Optional[List[str]] = None
    ) -> StepRun:
        """
        Create a new step run record.

        Args:
            workflow_run_id: ID of the workflow run
            step_id: ID of the step definition
            status: Initial status
            assigned_to: Initial assignees

        Returns:
            Created StepRun
        """
        step_run = StepRun(
            id=uuid4(),
            workflow_run_id=workflow_run_id,
            step_id=step_id,
            status=status,
            assigned_to=assigned_to or [],
            approvals_received=[],
            created_at=datetime.utcnow()
        )

        self.session.add(step_run)
        await self.session.flush()

        return step_run

    async def get_step_run(
        self,
        workflow_run_id: UUID,
        step_id: str
    ) -> Optional[StepRun]:
        """
        Get a specific step run by workflow run ID and step ID.

        Args:
            workflow_run_id: ID of the workflow run
            step_id: ID of the step

        Returns:
            StepRun or None if not found
        """
        query = select(StepRun).where(
            and_(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.step_id == step_id
            )
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def create_resubmission(
        self,
        original_run_id: UUID,
        revision_comment: str,
        updated_context: Dict[str, Any]
    ) -> WorkflowRun:
        """
        Create a resubmission of a workflow run.

        Args:
            original_run_id: ID of the original run
            revision_comment: Comment explaining the resubmission
            updated_context: Updated context data

        Returns:
            New WorkflowRun for the resubmission

        Raises:
            ValueError: If original run not found
        """
        # Get original run
        original_run = await self.get(original_run_id)
        if not original_run:
            raise ValueError(f"Original run {original_run_id} not found")

        # Create new run with same definition snapshot
        resubmission = WorkflowRun(
            id=uuid4(),
            workflow_id=original_run.workflow_id,
            definition_id=original_run.definition_id,
            definition_version=original_run.definition_version,
            definition_snapshot=original_run.definition_snapshot,
            target_entity_type=original_run.target_entity_type,
            target_entity_id=original_run.target_entity_id,
            status=RUN_STATUS_PENDING,
            context=updated_context,
            created_at=datetime.utcnow(),
            timeout_at=original_run.timeout_at,
            parent_run_id=original_run_id,
            revision_number=(original_run.revision_number or 0) + 1,
            revision_comment=revision_comment
        )

        self.session.add(resubmission)
        await self.session.flush()

        return resubmission

    async def get_active_runs_for_timeout_check(
        self,
        batch_size: int = 100
    ) -> List[WorkflowRun]:
        """
        Get active workflow runs that might need timeout checking.

        Args:
            batch_size: Number of runs to fetch

        Returns:
            List of active WorkflowRun records
        """
        query = select(WorkflowRun).where(
            and_(
                WorkflowRun.status.in_([
                    RUN_STATUS_PENDING,
                    RUN_STATUS_RUNNING
                ]),
                WorkflowRun.timeout_at.isnot(None),
                WorkflowRun.timeout_at <= datetime.utcnow()
            )
        ).limit(batch_size)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def list_runs_by_definition(
        self,
        definition_id: UUID,
        skip: int = 0,
        limit: int = 100
    ) -> Tuple[List[WorkflowRun], int]:
        """
        List workflow runs for a specific definition.

        Args:
            definition_id: ID of the workflow definition
            skip: Pagination offset
            limit: Pagination limit

        Returns:
            Tuple of (runs list, total count)
        """
        # Base query
        query = select(WorkflowRun).where(
            WorkflowRun.definition_id == definition_id
        )

        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar() or 0

        # Apply pagination and ordering
        query = query.order_by(WorkflowRun.created_at.desc())

        if limit > 0:
            query = query.offset(skip).limit(limit)

        # Execute query
        result = await self.session.execute(query)
        runs = list(result.scalars().all())

        return runs, total

    async def get_runs_by_entity_ids(
        self,
        entity_ids: List[UUID],
        entity_type: str
    ) -> List[WorkflowRun]:
        """
        Get workflow runs for multiple entities in a single query.

        Args:
            entity_ids: List of entity IDs
            entity_type: Type of entity

        Returns:
            List of WorkflowRun objects
        """
        if not entity_ids:
            return []

        query = select(WorkflowRun).where(
            and_(
                WorkflowRun.entity_id.in_(entity_ids),
                WorkflowRun.entity_type == entity_type
            )
        ).options(
            selectinload(WorkflowRun.steps)
        )

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def create_resubmission(
        self,
        original_run_id: UUID,
        revision_comment: str,
        updated_context: Dict[str, Any]
    ) -> WorkflowRun:
        """
        Create a new workflow run as a resubmission of a previous run.

        Args:
            original_run_id: ID of the original run
            revision_comment: Comment explaining the changes
            updated_context: Updated context for resubmission

        Returns:
            New WorkflowRun linked to original

        Raises:
            ValueError: If original run not found
        """
        original_run = await self.get(original_run_id)
        if not original_run:
            raise ValueError(f"Original workflow run {original_run_id} not found")

        # Create new run with same snapshot but updated context
        resubmitted_run = WorkflowRun(
            id=uuid4(),
            workflow_id=original_run.workflow_id,
            definition_id=original_run.definition_id,
            definition_version=original_run.definition_version,
            definition_snapshot=original_run.definition_snapshot,  # Same snapshot
            target_entity_type=original_run.target_entity_type,
            target_entity_id=original_run.target_entity_id,
            status='resubmitted',
            context=updated_context,
            resubmitted_from=original_run_id,
            revision_comment=revision_comment,
            created_at=datetime.utcnow(),
            timeout_at=original_run.timeout_at
        )

        self.session.add(resubmitted_run)

        # Update original run status
        original_run.status = 'resubmitted'

        await self.session.flush()
        return resubmitted_run

    async def search_workflow_runs(
        self,
        account_id: UUID,
        entity_type: Optional[str] = None,
        workspace_id: Optional[UUID] = None,
        entity_id: Optional[UUID] = None,
        status: Optional[str] = None,
        search_term: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        sort_by: str = "started_at",
        sort_order: str = "desc",
        limit: int = 20,
        offset: int = 0
    ) -> Tuple[List[WorkflowRun], int]:
        """
        Search workflow runs with flexible filtering.

        Args:
            account_id: Account ID (required)
            entity_type: Filter by entity type (e.g., 'capex_proposal')
            workspace_id: Filter by workspace
            entity_id: Filter by specific entity ID
            status: Filter by workflow status
            search_term: Text search in workflow fields
            date_from: Filter runs started after this date
            date_to: Filter runs started before this date
            sort_by: Field to sort by
            sort_order: Sort direction ('asc' or 'desc')
            limit: Page size
            offset: Page offset

        Returns:
            Tuple of (workflow_runs list, total count)
        """
        # Build filters
        filters = [WorkflowRun.account_id == account_id]

        if entity_type:
            filters.append(WorkflowRun.entity_type == entity_type)
        if workspace_id:
            filters.append(WorkflowRun.workspace_id == workspace_id)
        if status:
            filters.append(WorkflowRun.status == status)
        if entity_id:
            filters.append(WorkflowRun.entity_id == entity_id)
        if date_from:
            filters.append(WorkflowRun.started_at >= date_from)
        if date_to:
            filters.append(WorkflowRun.started_at <= date_to)

        # Build base query
        stmt = select(WorkflowRun).where(and_(*filters))

        # Text search
        if search_term:
            stmt = stmt.where(
                or_(
                    WorkflowRun.current_step.ilike(f"%{search_term}%"),
                    WorkflowRun.status.ilike(f"%{search_term}%")
                )
            )

        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.session.execute(count_stmt)
        total = total_result.scalar() or 0

        # Sorting
        if hasattr(WorkflowRun, sort_by):
            sort_column = getattr(WorkflowRun, sort_by)
            stmt = stmt.order_by(sort_column.asc() if sort_order.lower() == "asc" else sort_column.desc())
        else:
            stmt = stmt.order_by(WorkflowRun.started_at.desc())

        # Pagination
        stmt = stmt.limit(limit).offset(offset)

        # Execute
        result = await self.session.execute(stmt)
        runs = list(result.scalars().all())

        return runs, total
