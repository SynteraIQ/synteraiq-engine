"""
TAT (Total Approval Time) Calculation Service

Service layer for calculating and tracking Total Approval Time
in multi-stage CapEx approval workflows.
"""

from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime, timedelta
from uuid import UUID
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func, case
from sqlalchemy.orm import selectinload

from core_platform.entities.workflow import WorkflowRun, StepRun
from core_platform.entities.finance.capex import CapExProposal
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

class TATCalculationService:
    """Service for calculating Total Approval Time metrics"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        
        # Business hours configuration (Mon-Fri, 9 AM - 6 PM)
        self.business_start_hour = 9
        self.business_end_hour = 18
        self.business_days = [0, 1, 2, 3, 4]  # Monday to Friday
    
    async def calculate_proposal_tat(
        self,
        proposal_id: UUID,
        account_id: UUID,
        as_of: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Calculate complete TAT metrics for a proposal.
        
        Returns:
            Dict containing:
            - total_elapsed_days: Total days from submission
            - business_days: Business days only
            - current_stage: Current approval stage
            - days_at_current_stage: Days pending at current stage
            - stage_metrics: List of stage-level metrics
            - sla_status: Overall SLA compliance
        """
        if not as_of:
            as_of = datetime.utcnow()
        
        # Get proposal with workflow
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.id == proposal_id,
                CapExProposal.account_id == account_id
            )
        )
        result = await self.session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            return {}
        
        # Calculate base metrics
        submission_time = proposal.submitted_at or proposal.created_at
        total_elapsed = as_of - submission_time
        total_elapsed_days = total_elapsed.total_seconds() / 86400
        
        # Calculate business days
        business_days = self._calculate_business_days(submission_time, as_of)
        
        # Get stage metrics if workflow exists
        stage_metrics = []
        current_stage_info = {}
        
        if proposal.workflow_run_id:
            stage_metrics = await self._calculate_stage_metrics(
                proposal.workflow_run_id, 
                account_id
            )
            current_stage_info = await self._get_current_stage_info(
                proposal.workflow_run_id,
                account_id
            )
        
        # Calculate SLA status
        sla_status = self._calculate_sla_status(
            total_elapsed_days,
            proposal.priority
        )
        
        return {
            "proposal_id": str(proposal_id),
            "proposal_no": proposal.proposal_no,
            "submission_timestamp": submission_time.isoformat(),
            "total_elapsed_days": round(total_elapsed_days, 2),
            "business_days": business_days,
            "current_stage": current_stage_info.get("stage_name", "Pending Submission"),
            "days_at_current_stage": current_stage_info.get("days_pending", 0),
            "stage_metrics": stage_metrics,
            "sla_status": sla_status,
            "is_completed": proposal.status in ["approved", "rejected"],
            "final_approval_date": proposal.approved_at.isoformat() if proposal.approved_at else None
        }
    
    async def _calculate_stage_metrics(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> List[Dict[str, Any]]:
        """Calculate metrics for each stage in the workflow"""
        # Get all step runs for the workflow
        stmt = select(StepRun).where(
            and_(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.account_id == account_id
            )
        ).order_by(StepRun.created_at)
        
        result = await self.session.execute(stmt)
        steps = result.scalars().all()
        
        stage_metrics = []
        for step in steps:
            # Calculate time at this stage
            start_time = step.started_at or step.created_at
            end_time = step.completed_at or datetime.utcnow()
            
            # Handle hold time
            hold_time = 0
            if step.context and isinstance(step.context, dict):
                holds = step.context.get("hold_periods", [])
                for hold in holds:
                    if hold.get("start") and hold.get("end"):
                        hold_start = datetime.fromisoformat(hold["start"])
                        hold_end = datetime.fromisoformat(hold["end"])
                        hold_time += (hold_end - hold_start).total_seconds() / 3600
            
            # Calculate metrics
            total_time = (end_time - start_time).total_seconds() / 3600  # in hours
            active_time = total_time - hold_time
            
            stage_metrics.append({
                "stage_id": str(step.id),
                "stage_name": step.step_name,
                "status": step.status,
                "action": step.action,
                "received_at": start_time.isoformat(),
                "acted_at": end_time.isoformat() if step.completed_at else None,
                "total_hours": round(total_time, 2),
                "active_hours": round(active_time, 2),
                "hold_hours": round(hold_time, 2),
                "days_elapsed": round(total_time / 24, 2),
                "business_days": self._calculate_business_days(start_time, end_time)
            })
        
        return stage_metrics
    
    async def _get_current_stage_info(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> Dict[str, Any]:
        """Get information about the current active stage"""
        stmt = select(StepRun).where(
            and_(
                StepRun.workflow_run_id == workflow_run_id,
                StepRun.account_id == account_id,
                StepRun.status.in_(["pending", "running", "waiting"])
            )
        ).order_by(StepRun.created_at.desc()).limit(1)
        
        result = await self.session.execute(stmt)
        current_step = result.scalar_one_or_none()
        
        if not current_step:
            return {}
        
        start_time = current_step.started_at or current_step.created_at
        days_pending = (datetime.utcnow() - start_time).total_seconds() / 86400
        
        return {
            "stage_name": current_step.step_name,
            "stage_id": str(current_step.id),
            "days_pending": round(days_pending, 2),
            "status": current_step.status
        }
    
    def _calculate_business_days(
        self,
        start_date: datetime,
        end_date: datetime
    ) -> int:
        """Calculate number of business days between two dates"""
        business_days = 0
        current = start_date.date()
        end = end_date.date()
        
        while current <= end:
            if current.weekday() in self.business_days:
                business_days += 1
            current += timedelta(days=1)
        
        return business_days
    
    def _calculate_sla_status(
        self,
        elapsed_days: float,
        priority: str
    ) -> Dict[str, Any]:
        """Calculate SLA compliance status based on priority"""
        # Define SLA targets by priority
        sla_targets = {
            "critical": 3,
            "high": 5,
            "medium": 7,
            "low": 10
        }
        
        target_days = sla_targets.get(priority.lower(), 7)
        
        # Calculate percentage and status
        percentage = (elapsed_days / target_days) * 100
        
        if percentage <= 70:
            status = "on_track"
            status_color = "green"
        elif percentage <= 100:
            status = "at_risk"
            status_color = "yellow"
        else:
            status = "breached"
            status_color = "red"
        
        return {
            "target_days": target_days,
            "elapsed_days": round(elapsed_days, 2),
            "percentage": round(percentage, 1),
            "status": status,
            "status_color": status_color
        }
    
    async def get_stage_performance_metrics(
        self,
        account_id: UUID,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """
        Get performance metrics aggregated by stage.
        
        Returns metrics like average approval time per stage,
        bottlenecks, and SLA compliance.
        """
        if not date_from:
            date_from = datetime.utcnow() - timedelta(days=30)
        if not date_to:
            date_to = datetime.utcnow()
        
        # Query to aggregate metrics by stage
        stmt = select(
            StepRun.step_name,
            func.count(StepRun.id).label("total_processed"),
            func.avg(
                func.extract('epoch', StepRun.completed_at - StepRun.created_at) / 3600
            ).label("avg_hours"),
            func.min(
                func.extract('epoch', StepRun.completed_at - StepRun.created_at) / 3600
            ).label("min_hours"),
            func.max(
                func.extract('epoch', StepRun.completed_at - StepRun.created_at) / 3600
            ).label("max_hours")
        ).where(
            and_(
                StepRun.account_id == account_id,
                StepRun.created_at >= date_from,
                StepRun.created_at <= date_to,
                StepRun.completed_at.isnot(None)
            )
        ).group_by(StepRun.step_name)
        
        result = await self.session.execute(stmt)
        metrics = []
        
        for row in result:
            metrics.append({
                "stage_name": row.step_name,
                "total_processed": row.total_processed,
                "avg_days": round(row.avg_hours / 24, 2) if row.avg_hours else 0,
                "min_days": round(row.min_hours / 24, 2) if row.min_hours else 0,
                "max_days": round(row.max_hours / 24, 2) if row.max_hours else 0,
                "avg_hours": round(row.avg_hours, 2) if row.avg_hours else 0
            })
        
        return metrics
    
    async def get_tat_dashboard_data(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Get comprehensive TAT data for dashboard visualization.
        
        Returns summary tiles, stage metrics, and pending proposals.
        """
        # Get proposals from last 30 days
        date_from = datetime.utcnow() - timedelta(days=30)
        
        # Summary query
        stmt = select(
            func.count(CapExProposal.id).label("total_proposals"),
            func.avg(
                func.extract('epoch', 
                    case(
                        (CapExProposal.approved_at.isnot(None), 
                         CapExProposal.approved_at - CapExProposal.submitted_at),
                        else_=datetime.utcnow() - CapExProposal.submitted_at
                    )
                ) / 86400
            ).label("avg_days")
        ).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.submitted_at >= date_from,
                CapExProposal.submitted_at.isnot(None)
            )
        )
        
        if workspace_id:
            stmt = stmt.where(CapExProposal.workspace_id == workspace_id)
        
        result = await self.session.execute(stmt)
        summary = result.one()
        
        # Get stage performance
        stage_metrics = await self.get_stage_performance_metrics(
            account_id, date_from
        )
        
        # Get currently pending proposals
        pending_stmt = select(CapExProposal).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.status.in_(["pending_approval", "on_hold"])
            )
        ).limit(10)
        
        if workspace_id:
            pending_stmt = pending_stmt.where(CapExProposal.workspace_id == workspace_id)
        
        pending_result = await self.session.execute(pending_stmt)
        pending_proposals = pending_result.scalars().all()
        
        # Calculate pending details
        pending_list = []
        for proposal in pending_proposals:
            days_pending = (datetime.utcnow() - proposal.submitted_at).total_seconds() / 86400
            pending_list.append({
                "proposal_id": str(proposal.id),
                "proposal_no": proposal.proposal_no,
                "days_pending": round(days_pending, 1),
                "status": proposal.status,
                "priority": proposal.priority
            })
        
        return {
            "summary": {
                "total_proposals": summary.total_proposals or 0,
                "avg_approval_days": round(summary.avg_days, 1) if summary.avg_days else 0
            },
            "stage_metrics": stage_metrics,
            "pending_proposals": pending_list,
            "generated_at": datetime.utcnow().isoformat()
        }