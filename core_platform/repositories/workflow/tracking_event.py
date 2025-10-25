"""
Workflow Tracking Event Repository

Repository for workflow tracking events - the complete audit trail
of workflow execution.

Features:
- Create tracking events
- Query events by workflow, type, actor, date range
- Generate timeline views
- Support analytics and reporting
- Optimized queries with proper indexing

This is the foundation of workflow observability.
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timedelta
from sqlalchemy import select, and_, or_, func, desc, asc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from core_platform.entities.workflow import WorkflowTrackingEvent, WorkflowRun
from core_platform.entities.workflow.workflow_tracking_event import TrackingEventType
from core_platform.entities import User
from core_platform.repositories.base_repository import BaseRepository


class WorkflowTrackingRepository(BaseRepository[WorkflowTrackingEvent]):
    """
    Repository for workflow tracking events.
    
    This repository provides the foundation for:
    - Complete audit trail
    - Timeline generation
    - Performance analytics
    - SLA monitoring
    - User activity tracking
    
    Every state change in a workflow is tracked as an event.
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(WorkflowTrackingEvent, session)
    
    async def create_event(
        self,
        workflow_run_id: UUID,
        event_type: TrackingEventType,
        workspace_id: Optional[UUID],
        account_id: UUID,
        actor_id: Optional[UUID] = None,
        actor_type: Optional[str] = None,
        step_id: Optional[str] = None,
        step_name: Optional[str] = None,
        previous_state: Optional[Dict[str, Any]] = None,
        new_state: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        timestamp: Optional[datetime] = None
    ) -> WorkflowTrackingEvent:
        """
        Create a tracking event for a workflow run.
        
        Args:
            workflow_run_id: ID of the workflow run
            event_type: Type of event (from TrackingEventType enum)
            workspace_id: Workspace ID (for filtering, optional - can be None for account-level workflows)
            account_id: Account ID (for multi-tenancy)
            actor_id: User who triggered the event (optional)
            actor_type: Type of actor ('user', 'system', 'integration')
            step_id: Step ID if this is a step event
            step_name: Step name for display
            previous_state: State before the event (JSON)
            new_state: State after the event (JSON)
            metadata: Additional event-specific data
            timestamp: Event timestamp (defaults to now)
            
        Returns:
            Created WorkflowTrackingEvent
            
        Example:
            # Track workflow start
            event = await repo.create_event(
                workflow_run_id=run_id,
                event_type=TrackingEventType.WORKFLOW_STARTED,
                workspace_id=workspace_id,
                account_id=account_id,
                actor_id=user_id,
                actor_type='user',
                metadata={'workflow_name': 'CapEx Approval'}
            )
            
            # Track step completion
            event = await repo.create_event(
                workflow_run_id=run_id,
                event_type=TrackingEventType.STEP_COMPLETED,
                workspace_id=workspace_id,
                account_id=account_id,
                step_id='budget_check',
                step_name='Budget Check',
                actor_type='system',
                previous_state={'status': 'running'},
                new_state={'status': 'completed'},
                metadata={'duration_ms': 1500, 'result': 'approved'}
            )
        """
        event = WorkflowTrackingEvent(
            workflow_run_id=workflow_run_id,
            event_type=event_type,
            timestamp=timestamp or datetime.utcnow(),
            actor_id=actor_id,
            actor_type=actor_type,
            step_id=step_id,
            step_name=step_name,
            previous_state=previous_state or {},
            new_state=new_state or {},
            event_metadata=metadata or {},
            workspace_id=workspace_id,
            account_id=account_id
        )
        
        self.session.add(event)
        await self.session.flush()
        
        return event
    
    async def get_workflow_timeline(
        self,
        workflow_run_id: UUID,
        include_actor: bool = True
    ) -> List[WorkflowTrackingEvent]:
        """
        Get complete timeline of events for a workflow run.
        
        Returns events in chronological order (oldest first).
        
        Args:
            workflow_run_id: Workflow run ID
            include_actor: Whether to load actor relationship
            
        Returns:
            List of tracking events in chronological order
            
        Example:
            events = await repo.get_workflow_timeline(run_id)
            
            for event in events:
                print(f"{event.timestamp}: {event.event_type}")
                # 2025-10-20 10:00:00: workflow_started
                # 2025-10-20 10:00:05: step_started
                # 2025-10-20 10:01:30: step_completed
                # ...
        """
        stmt = select(WorkflowTrackingEvent).where(
            WorkflowTrackingEvent.workflow_run_id == workflow_run_id
        ).order_by(asc(WorkflowTrackingEvent.timestamp))
        
        if include_actor:
            stmt = stmt.options(joinedload(WorkflowTrackingEvent.actor))
        
        result = await self.session.execute(stmt)
        return result.scalars().unique().all()
    
    async def get_events_by_type(
        self,
        workflow_run_id: UUID,
        event_types: List[TrackingEventType],
        limit: Optional[int] = None
    ) -> List[WorkflowTrackingEvent]:
        """
        Get events of specific types for a workflow run.
        
        Args:
            workflow_run_id: Workflow run ID
            event_types: List of event types to filter
            limit: Maximum number of events to return
            
        Returns:
            List of matching events
            
        Example:
            # Get all approval events
            approval_events = await repo.get_events_by_type(
                run_id,
                [
                    TrackingEventType.APPROVAL_REQUESTED,
                    TrackingEventType.APPROVAL_APPROVED,
                    TrackingEventType.APPROVAL_REJECTED
                ]
            )
        """
        stmt = select(WorkflowTrackingEvent).where(
            and_(
                WorkflowTrackingEvent.workflow_run_id == workflow_run_id,
                WorkflowTrackingEvent.event_type.in_(event_types)
            )
        ).order_by(asc(WorkflowTrackingEvent.timestamp))
        
        if limit:
            stmt = stmt.limit(limit)
        
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def get_events_by_step(
        self,
        workflow_run_id: UUID,
        step_id: str
    ) -> List[WorkflowTrackingEvent]:
        """
        Get all events for a specific step.
        
        Args:
            workflow_run_id: Workflow run ID
            step_id: Step ID
            
        Returns:
            List of events for the step
            
        Example:
            # Get all events for budget check step
            step_events = await repo.get_events_by_step(
                run_id,
                'budget_check'
            )
        """
        stmt = select(WorkflowTrackingEvent).where(
            and_(
                WorkflowTrackingEvent.workflow_run_id == workflow_run_id,
                WorkflowTrackingEvent.step_id == step_id
            )
        ).order_by(asc(WorkflowTrackingEvent.timestamp))
        
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def get_recent_events_by_workspace(
        self,
        workspace_id: UUID,
        event_types: Optional[List[TrackingEventType]] = None,
        hours: int = 24,
        limit: int = 100
    ) -> List[WorkflowTrackingEvent]:
        """
        Get recent events for a workspace.
        
        Useful for:
        - Dashboard activity feed
        - Recent workflow activity
        - Real-time monitoring
        
        Args:
            workspace_id: Workspace ID
            event_types: Optional filter by event types
            hours: Look back this many hours (default 24)
            limit: Max events to return (default 100)
            
        Returns:
            List of recent events (newest first)
            
        Example:
            # Get recent workflow completions
            recent_completions = await repo.get_recent_events_by_workspace(
                workspace_id,
                event_types=[TrackingEventType.WORKFLOW_COMPLETED],
                hours=24,
                limit=50
            )
        """
        cutoff_time = datetime.utcnow() - timedelta(hours=hours)
        
        stmt = select(WorkflowTrackingEvent).where(
            and_(
                WorkflowTrackingEvent.workspace_id == workspace_id,
                WorkflowTrackingEvent.timestamp >= cutoff_time
            )
        )
        
        if event_types:
            stmt = stmt.where(WorkflowTrackingEvent.event_type.in_(event_types))
        
        stmt = stmt.order_by(desc(WorkflowTrackingEvent.timestamp)).limit(limit)
        stmt = stmt.options(
            joinedload(WorkflowTrackingEvent.actor),
            joinedload(WorkflowTrackingEvent.workflow_run)
        )
        
        result = await self.session.execute(stmt)
        return result.scalars().unique().all()
    
    async def get_events_by_actor(
        self,
        actor_id: UUID,
        workspace_id: UUID,
        event_types: Optional[List[TrackingEventType]] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100
    ) -> List[WorkflowTrackingEvent]:
        """
        Get events triggered by a specific user.
        
        Useful for:
        - User activity tracking
        - Performance analytics
        - Audit logs
        
        Args:
            actor_id: User ID
            workspace_id: Workspace ID
            event_types: Optional filter by event types
            start_date: Filter events after this date
            end_date: Filter events before this date
            limit: Max events to return
            
        Returns:
            List of events by actor
            
        Example:
            # Get all approvals by a user
            user_approvals = await repo.get_events_by_actor(
                user_id,
                workspace_id,
                event_types=[
                    TrackingEventType.APPROVAL_APPROVED,
                    TrackingEventType.APPROVAL_REJECTED
                ]
            )
        """
        conditions = [
            WorkflowTrackingEvent.actor_id == actor_id,
            WorkflowTrackingEvent.workspace_id == workspace_id
        ]
        
        if event_types:
            conditions.append(WorkflowTrackingEvent.event_type.in_(event_types))
        
        if start_date:
            conditions.append(WorkflowTrackingEvent.timestamp >= start_date)
        
        if end_date:
            conditions.append(WorkflowTrackingEvent.timestamp <= end_date)
        
        stmt = select(WorkflowTrackingEvent).where(
            and_(*conditions)
        ).order_by(desc(WorkflowTrackingEvent.timestamp)).limit(limit)
        
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def get_sla_events(
        self,
        workspace_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> List[WorkflowTrackingEvent]:
        """
        Get all SLA-related events (warnings and breaches).
        
        Args:
            workspace_id: Workspace ID
            start_date: Filter events after this date
            end_date: Filter events before this date
            
        Returns:
            List of SLA events
            
        Example:
            # Get SLA breaches in last 7 days
            breaches = await repo.get_sla_events(
                workspace_id,
                start_date=datetime.utcnow() - timedelta(days=7)
            )
        """
        return await self.get_recent_events_by_workspace(
            workspace_id=workspace_id,
            event_types=[
                TrackingEventType.SLA_WARNING,
                TrackingEventType.SLA_BREACHED
            ],
            hours=(end_date - start_date).total_seconds() / 3600 if start_date and end_date else 24 * 7,
            limit=1000
        )
    
    async def get_event_counts_by_type(
        self,
        workspace_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> Dict[str, int]:
        """
        Get counts of events grouped by type.
        
        Useful for:
        - Analytics dashboards
        - Performance metrics
        - Activity monitoring
        
        Args:
            workspace_id: Workspace ID
            start_date: Filter events after this date
            end_date: Filter events before this date
            
        Returns:
            Dict mapping event type to count
            
        Example:
            counts = await repo.get_event_counts_by_type(workspace_id)
            # {
            #     'workflow_started': 150,
            #     'workflow_completed': 145,
            #     'workflow_failed': 5,
            #     'step_completed': 1234,
            #     ...
            # }
        """
        conditions = [WorkflowTrackingEvent.workspace_id == workspace_id]
        
        if start_date:
            conditions.append(WorkflowTrackingEvent.timestamp >= start_date)
        
        if end_date:
            conditions.append(WorkflowTrackingEvent.timestamp <= end_date)
        
        stmt = select(
            WorkflowTrackingEvent.event_type,
            func.count(WorkflowTrackingEvent.id).label('count')
        ).where(
            and_(*conditions)
        ).group_by(
            WorkflowTrackingEvent.event_type
        )
        
        result = await self.session.execute(stmt)
        rows = result.all()
        
        return {row.event_type.value: row.count for row in rows}
    
    async def get_step_performance_stats(
        self,
        workspace_id: UUID,
        step_name: str,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Get performance statistics for a specific step type.
        
        Calculates:
        - Average duration
        - Success rate
        - Failure rate
        - Total executions
        
        Args:
            workspace_id: Workspace ID
            step_name: Name of the step
            days: Number of days to analyze
            
        Returns:
            Dict with statistics
            
        Example:
            stats = await repo.get_step_performance_stats(
                workspace_id,
                'Budget Check',
                days=30
            )
            # {
            #     'total_executions': 150,
            #     'completed': 145,
            #     'failed': 5,
            #     'success_rate': 96.7,
            #     'avg_duration_ms': 1250
            # }
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        # Get all step events for this step
        stmt = select(WorkflowTrackingEvent).where(
            and_(
                WorkflowTrackingEvent.workspace_id == workspace_id,
                WorkflowTrackingEvent.step_name == step_name,
                WorkflowTrackingEvent.timestamp >= cutoff_date,
                WorkflowTrackingEvent.event_type.in_([
                    TrackingEventType.STEP_STARTED,
                    TrackingEventType.STEP_COMPLETED,
                    TrackingEventType.STEP_FAILED
                ])
            )
        )
        
        result = await self.session.execute(stmt)
        events = result.scalars().all()
        
        # Calculate stats
        completed = sum(1 for e in events if e.event_type == TrackingEventType.STEP_COMPLETED)
        failed = sum(1 for e in events if e.event_type == TrackingEventType.STEP_FAILED)
        total = completed + failed
        
        # Extract durations from metadata
        durations = [
            e.event_metadata.get('duration_ms', 0)
            for e in events
            if e.event_type == TrackingEventType.STEP_COMPLETED
            and 'duration_ms' in e.event_metadata
        ]
        
        avg_duration = sum(durations) / len(durations) if durations else 0
        
        return {
            'step_name': step_name,
            'total_executions': total,
            'completed': completed,
            'failed': failed,
            'success_rate': (completed / total * 100) if total > 0 else 0,
            'avg_duration_ms': avg_duration,
            'period_days': days
        }
    
    async def delete_old_events(
        self,
        workspace_id: UUID,
        days_to_keep: int = 90
    ) -> int:
        """
        Delete tracking events older than specified days.
        
        Use for data retention policies.
        
        Args:
            workspace_id: Workspace ID
            days_to_keep: Keep events from last N days
            
        Returns:
            Number of events deleted
            
        Example:
            # Keep only last 90 days of events
            deleted_count = await repo.delete_old_events(
                workspace_id,
                days_to_keep=90
            )
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days_to_keep)
        
        stmt = select(WorkflowTrackingEvent).where(
            and_(
                WorkflowTrackingEvent.workspace_id == workspace_id,
                WorkflowTrackingEvent.timestamp < cutoff_date
            )
        )
        
        result = await self.session.execute(stmt)
        events_to_delete = result.scalars().all()
        
        count = len(events_to_delete)
        
        for event in events_to_delete:
            await self.session.delete(event)
        
        return count

