"""
Workflow Analytics Service

Provides comprehensive analytics and insights for workflows:
- Performance metrics
- SLA compliance tracking
- Success/failure rates
- Bottleneck detection
- Trends and patterns

This service powers dashboards and reports.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_, case, cast, Integer
from sqlalchemy.sql import text

from core_platform.entities.workflow import (
    WorkflowRun,
    WorkflowDefinition,
    WorkflowTrackingEvent,
    StepRun
)
from core_platform.entities.workflow.workflow_tracking_event import TrackingEventType
from core_platform.repositories import WorkflowTrackingRepository
from core_platform.constants import RUN_STATUS_COMPLETED, RUN_STATUS_FAILED, RUN_STATUS_RUNNING
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkflowAnalyticsService:
    """
    Service for workflow analytics and insights.
    
    Provides metrics for:
    - Dashboard overviews
    - Performance monitoring
    - SLA tracking
    - Bottleneck identification
    - Trend analysis
    
    Usage:
        service = WorkflowAnalyticsService(session)
        
        # Get overview metrics
        overview = await service.get_overview_metrics(workspace_id)
        
        # Get performance by domain
        performance = await service.get_performance_by_domain(workspace_id)
        
        # Get SLA compliance
        sla = await service.get_sla_metrics(workspace_id)
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.tracking_repo = WorkflowTrackingRepository(session)
    
    async def get_overview_metrics(
        self,
        workspace_id: UUID,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Get high-level overview metrics.
        
        Args:
            workspace_id: Workspace ID
            days: Number of days to analyze (default 30)
            
        Returns:
            Dictionary with overview metrics
            
        Example:
            metrics = await service.get_overview_metrics(workspace_id)
            # {
            #     "total_workflows": 150,
            #     "active_workflows": 12,
            #     "completed_total": 125,
            #     "completed_today": 45,
            #     "failed_total": 5,
            #     "failed_today": 2,
            #     "success_rate": 96.2,
            #     "avg_completion_time_hours": 2.3,
            #     "total_runtime_hours": 287.5
            # }
        """
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
            
            # Total workflows in period
            total_stmt = select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.created_at >= cutoff_date
                )
            )
            total_result = await self.session.execute(total_stmt)
            total_workflows = total_result.scalar() or 0
            
            # Active workflows (running or paused)
            active_stmt = select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.status.in_([RUN_STATUS_RUNNING, 'paused'])
                )
            )
            active_result = await self.session.execute(active_stmt)
            active_workflows = active_result.scalar() or 0
            
            # Completed workflows (total and today)
            completed_stmt = select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.status == RUN_STATUS_COMPLETED,
                    WorkflowRun.created_at >= cutoff_date
                )
            )
            completed_result = await self.session.execute(completed_stmt)
            completed_total = completed_result.scalar() or 0
            
            completed_today_stmt = select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.status == RUN_STATUS_COMPLETED,
                    WorkflowRun.completed_at >= today_start
                )
            )
            completed_today_result = await self.session.execute(completed_today_stmt)
            completed_today = completed_today_result.scalar() or 0
            
            # Failed workflows (total and today)
            failed_stmt = select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.status == RUN_STATUS_FAILED,
                    WorkflowRun.created_at >= cutoff_date
                )
            )
            failed_result = await self.session.execute(failed_stmt)
            failed_total = failed_result.scalar() or 0
            
            failed_today_stmt = select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.status == RUN_STATUS_FAILED,
                    WorkflowRun.completed_at >= today_start
                )
            )
            failed_today_result = await self.session.execute(failed_today_stmt)
            failed_today = failed_today_result.scalar() or 0
            
            # Success rate
            finished_workflows = completed_total + failed_total
            success_rate = (completed_total / finished_workflows * 100) if finished_workflows > 0 else 0
            
            # Average completion time (for completed workflows)
            duration_stmt = select(
                func.avg(
                    func.extract('epoch', WorkflowRun.completed_at - WorkflowRun.started_at) / 3600
                )
            ).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.status == RUN_STATUS_COMPLETED,
                    WorkflowRun.started_at.isnot(None),
                    WorkflowRun.completed_at.isnot(None),
                    WorkflowRun.created_at >= cutoff_date
                )
            )
            duration_result = await self.session.execute(duration_stmt)
            avg_completion_time_hours = round(duration_result.scalar() or 0, 2)
            
            # Total runtime
            runtime_stmt = select(
                func.sum(
                    func.extract('epoch', WorkflowRun.completed_at - WorkflowRun.started_at) / 3600
                )
            ).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.status == RUN_STATUS_COMPLETED,
                    WorkflowRun.started_at.isnot(None),
                    WorkflowRun.completed_at.isnot(None),
                    WorkflowRun.created_at >= cutoff_date
                )
            )
            runtime_result = await self.session.execute(runtime_stmt)
            total_runtime_hours = round(runtime_result.scalar() or 0, 2)
            
            return {
                "period_days": days,
                "total_workflows": total_workflows,
                "active_workflows": active_workflows,
                "completed_total": completed_total,
                "completed_today": completed_today,
                "failed_total": failed_total,
                "failed_today": failed_today,
                "success_rate": round(success_rate, 2),
                "avg_completion_time_hours": avg_completion_time_hours,
                "total_runtime_hours": total_runtime_hours
            }
            
        except Exception as e:
            logger.error(f"Error getting overview metrics: {e}", exc_info=True)
            raise
    
    async def get_performance_by_domain(
        self,
        workspace_id: UUID,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Get performance metrics grouped by domain.
        
        Args:
            workspace_id: Workspace ID
            days: Number of days to analyze
            
        Returns:
            Performance metrics by domain
            
        Example:
            metrics = await service.get_performance_by_domain(workspace_id)
            # {
            #     "domains": {
            #         "finance": {
            #             "total": 80,
            #             "completed": 75,
            #             "failed": 5,
            #             "success_rate": 93.8,
            #             "avg_duration_hours": 1.8
            #         }
            #     }
            # }
        """
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            
            # Get workflow runs with their definitions
            stmt = select(
                WorkflowDefinition.domain,
                func.count(WorkflowRun.id).label('total'),
                func.sum(case((WorkflowRun.status == RUN_STATUS_COMPLETED, 1), else_=0)).label('completed'),
                func.sum(case((WorkflowRun.status == RUN_STATUS_FAILED, 1), else_=0)).label('failed'),
                func.avg(
                    func.extract('epoch', WorkflowRun.completed_at - WorkflowRun.started_at) / 3600
                ).label('avg_duration_hours')
            ).join(
                WorkflowDefinition,
                WorkflowRun.workflow_definition_id == WorkflowDefinition.id
            ).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.created_at >= cutoff_date,
                    WorkflowDefinition.domain.isnot(None)
                )
            ).group_by(WorkflowDefinition.domain)
            
            result = await self.session.execute(stmt)
            rows = result.all()
            
            domains = {}
            for row in rows:
                domain = row.domain or 'unknown'
                total = row.total or 0
                completed = row.completed or 0
                failed = row.failed or 0
                
                success_rate = (completed / total * 100) if total > 0 else 0
                
                domains[domain] = {
                    "total": total,
                    "completed": completed,
                    "failed": failed,
                    "success_rate": round(success_rate, 2),
                    "avg_duration_hours": round(row.avg_duration_hours or 0, 2)
                }
            
            return {
                "period_days": days,
                "domains": domains
            }
            
        except Exception as e:
            logger.error(f"Error getting performance by domain: {e}", exc_info=True)
            raise
    
    async def get_sla_metrics(
        self,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Get SLA compliance metrics.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            SLA metrics
            
        Example:
            metrics = await service.get_sla_metrics(workspace_id)
            # {
            #     "total_with_sla": 120,
            #     "on_track": 115,
            #     "at_risk": 3,
            #     "breached": 2,
            #     "compliance_rate": 95.8,
            #     "avg_sla_margin_hours": 6.2
            # }
        """
        try:
            # Workflows with SLA deadlines
            total_stmt = select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.sla_deadline.isnot(None),
                    WorkflowRun.status.in_([RUN_STATUS_RUNNING, 'paused', RUN_STATUS_COMPLETED])
                )
            )
            total_result = await self.session.execute(total_stmt)
            total_with_sla = total_result.scalar() or 0
            
            # On track
            on_track_stmt = select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.sla_status == 'on_track'
                )
            )
            on_track_result = await self.session.execute(on_track_stmt)
            on_track = on_track_result.scalar() or 0
            
            # At risk
            at_risk_stmt = select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.sla_status == 'at_risk'
                )
            )
            at_risk_result = await self.session.execute(at_risk_stmt)
            at_risk = at_risk_result.scalar() or 0
            
            # Breached
            breached_stmt = select(func.count(WorkflowRun.id)).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.sla_status == 'breached'
                )
            )
            breached_result = await self.session.execute(breached_stmt)
            breached = breached_result.scalar() or 0
            
            # Compliance rate (on_track + completed within SLA / total)
            compliance_rate = ((on_track / total_with_sla) * 100) if total_with_sla > 0 else 100
            
            # Average SLA margin (for active workflows)
            margin_stmt = select(
                func.avg(
                    func.extract('epoch', WorkflowRun.sla_deadline - func.now()) / 3600
                )
            ).where(
                and_(
                    WorkflowRun.workspace_id == workspace_id,
                    WorkflowRun.sla_deadline.isnot(None),
                    WorkflowRun.status.in_([RUN_STATUS_RUNNING, 'paused']),
                    WorkflowRun.sla_deadline > func.now()
                )
            )
            margin_result = await self.session.execute(margin_stmt)
            avg_sla_margin_hours = round(margin_result.scalar() or 0, 2)
            
            return {
                "total_with_sla": total_with_sla,
                "on_track": on_track,
                "at_risk": at_risk,
                "breached": breached,
                "compliance_rate": round(compliance_rate, 2),
                "avg_sla_margin_hours": avg_sla_margin_hours
            }
            
        except Exception as e:
            logger.error(f"Error getting SLA metrics: {e}", exc_info=True)
            raise
    
    async def get_step_performance(
        self,
        workspace_id: UUID,
        days: int = 30,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Get performance metrics for workflow steps.
        
        Args:
            workspace_id: Workspace ID
            days: Number of days to analyze
            limit: Max number of steps to return
            
        Returns:
            List of step performance metrics
            
        Example:
            steps = await service.get_step_performance(workspace_id)
            # [
            #     {
            #         "step_name": "Budget Check",
            #         "executions": 150,
            #         "success_rate": 99.3,
            #         "avg_duration_ms": 1250,
            #         "failure_rate": 0.7
            #     }
            # ]
        """
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            
            # Get events for completed and failed steps
            events = await self.tracking_repo.get_recent_events_by_workspace(
                workspace_id=workspace_id,
                event_types=[
                    TrackingEventType.STEP_COMPLETED,
                    TrackingEventType.STEP_FAILED
                ],
                hours=days * 24,
                limit=10000  # Get all events
            )
            
            # Group by step name
            step_stats = {}
            for event in events:
                if not event.step_name:
                    continue
                
                if event.step_name not in step_stats:
                    step_stats[event.step_name] = {
                        "step_name": event.step_name,
                        "executions": 0,
                        "completed": 0,
                        "failed": 0,
                        "durations": []
                    }
                
                step_stats[event.step_name]["executions"] += 1
                
                if event.event_type == TrackingEventType.STEP_COMPLETED:
                    step_stats[event.step_name]["completed"] += 1
                    if event.event_metadata and "duration_ms" in event.event_metadata:
                        step_stats[event.step_name]["durations"].append(event.event_metadata["duration_ms"])
                elif event.event_type == TrackingEventType.STEP_FAILED:
                    step_stats[event.step_name]["failed"] += 1
            
            # Calculate rates and averages
            result = []
            for step_name, stats in step_stats.items():
                executions = stats["executions"]
                completed = stats["completed"]
                failed = stats["failed"]
                durations = stats["durations"]
                
                success_rate = (completed / executions * 100) if executions > 0 else 0
                failure_rate = (failed / executions * 100) if executions > 0 else 0
                avg_duration_ms = sum(durations) / len(durations) if durations else 0
                
                result.append({
                    "step_name": step_name,
                    "executions": executions,
                    "completed": completed,
                    "failed": failed,
                    "success_rate": round(success_rate, 2),
                    "failure_rate": round(failure_rate, 2),
                    "avg_duration_ms": round(avg_duration_ms, 0)
                })
            
            # Sort by executions (most used first)
            result.sort(key=lambda x: x["executions"], reverse=True)
            
            return result[:limit]
            
        except Exception as e:
            logger.error(f"Error getting step performance: {e}", exc_info=True)
            raise
    
    async def identify_bottlenecks(
        self,
        workspace_id: UUID,
        days: int = 30,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Identify workflow bottlenecks.
        
        Bottlenecks are steps that:
        - Take longest to complete
        - Have high failure rates
        - Are frequently retried
        
        Args:
            workspace_id: Workspace ID
            days: Number of days to analyze
            limit: Max number of bottlenecks to return
            
        Returns:
            List of bottlenecks
            
        Example:
            bottlenecks = await service.identify_bottlenecks(workspace_id)
            # [
            #     {
            #         "step_name": "Manager Approval",
            #         "issue": "long_duration",
            #         "avg_duration_hours": 12.3,
            #         "severity": "high",
            #         "recommendation": "Consider increasing approver pool"
            #     }
            # ]
        """
        try:
            step_performance = await self.get_step_performance(workspace_id, days, limit=100)
            
            bottlenecks = []
            
            for step in step_performance:
                step_name = step["step_name"]
                avg_duration_ms = step["avg_duration_ms"]
                avg_duration_hours = avg_duration_ms / 1000 / 3600
                failure_rate = step["failure_rate"]
                
                # Long duration bottleneck (> 6 hours)
                if avg_duration_hours > 6:
                    bottlenecks.append({
                        "step_name": step_name,
                        "issue": "long_duration",
                        "avg_duration_hours": round(avg_duration_hours, 2),
                        "severity": "high" if avg_duration_hours > 24 else "medium",
                        "recommendation": "Consider parallelization or automation"
                    })
                
                # High failure rate (> 5%)
                if failure_rate > 5:
                    bottlenecks.append({
                        "step_name": step_name,
                        "issue": "high_failure_rate",
                        "failure_rate": failure_rate,
                        "severity": "high" if failure_rate > 10 else "medium",
                        "recommendation": "Review error logs and improve error handling"
                    })
            
            # Sort by severity
            bottlenecks.sort(key=lambda x: 1 if x["severity"] == "high" else 2)
            
            return bottlenecks[:limit]
            
        except Exception as e:
            logger.error(f"Error identifying bottlenecks: {e}", exc_info=True)
            raise

