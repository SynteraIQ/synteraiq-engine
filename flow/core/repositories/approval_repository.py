"""
Repository for approval request database operations.
"""
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from uuid import UUID
from sqlalchemy import select, update, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from flow.core.entities.approval import ApprovalRequest, ApprovalStatus, WorkflowExecution

logger = logging.getLogger(__name__)


class ApprovalRepository:
    """Repository for approval request operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_approval_request(
        self,
        workflow_run_id: str,
        step_id: str,
        approver: str,
        amount: float,
        currency: str,
        timeout_hours: int,
        context: Dict[str, Any],
        escalation_path: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ApprovalRequest:
        """Create a new approval request."""
        timeout_at = datetime.now(timezone.utc) + timedelta(hours=timeout_hours)
        
        approval = ApprovalRequest(
            workflow_run_id=workflow_run_id,
            step_id=step_id,
            approver=approver,
            amount=amount,
            currency=currency,
            timeout_at=timeout_at,
            escalation_path=escalation_path or [],
            context=context,
            metadata=metadata or {}
        )
        
        self.session.add(approval)
        await self.session.commit()
        await self.session.refresh(approval)
        
        logger.info(f"Created approval request {approval.id} for workflow {workflow_run_id}")
        return approval
    
    async def get_approval_by_id(self, approval_id: UUID) -> Optional[ApprovalRequest]:
        """Get approval request by ID."""
        stmt = select(ApprovalRequest).where(ApprovalRequest.id == approval_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_pending_approvals_for_polling(
        self,
        batch_size: int = 100,
        stale_after_seconds: int = 30
    ) -> List[ApprovalRequest]:
        """
        Get pending approvals that need to be checked.
        
        Optimized for polling:
        - Only fetches PENDING status
        - Prioritizes approvals that haven't been polled recently
        - Limits batch size for performance
        """
        stale_time = datetime.now(timezone.utc) - timedelta(seconds=stale_after_seconds)
        
        stmt = (
            select(ApprovalRequest)
            .where(
                and_(
                    ApprovalRequest.status == ApprovalStatus.PENDING,
                    or_(
                        ApprovalRequest.last_polled_at.is_(None),
                        ApprovalRequest.last_polled_at < stale_time
                    )
                )
            )
            .order_by(ApprovalRequest.last_polled_at.asc().nullsfirst())
            .limit(batch_size)
        )
        
        result = await self.session.execute(stmt)
        approvals = result.scalars().all()
        
        # Update last_polled_at for these approvals
        if approvals:
            approval_ids = [a.id for a in approvals]
            update_stmt = (
                update(ApprovalRequest)
                .where(ApprovalRequest.id.in_(approval_ids))
                .values(
                    last_polled_at=datetime.now(timezone.utc),
                    poll_count=ApprovalRequest.poll_count + 1
                )
            )
            await self.session.execute(update_stmt)
            await self.session.commit()
        
        return approvals
    
    async def get_completed_approvals_for_resume(
        self,
        since: Optional[datetime] = None
    ) -> List[ApprovalRequest]:
        """
        Get recently completed approvals that need workflow resumption.
        
        Fetches approvals that have been decided but workflows may not have resumed yet.
        """
        conditions = [
            ApprovalRequest.status.in_([ApprovalStatus.APPROVED, ApprovalStatus.REJECTED])
        ]
        
        if since:
            conditions.append(ApprovalRequest.decision_at >= since)
        else:
            # Default to last hour if no since time provided
            one_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
            conditions.append(ApprovalRequest.decision_at >= one_hour_ago)
        
        stmt = (
            select(ApprovalRequest)
            .where(and_(*conditions))
            .order_by(ApprovalRequest.decision_at.asc())
        )
        
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def update_approval_decision(
        self,
        approval_id: UUID,
        approved: bool,
        decided_by: str,
        comment: Optional[str] = None
    ) -> bool:
        """Update approval decision."""
        stmt = (
            update(ApprovalRequest)
            .where(
                and_(
                    ApprovalRequest.id == approval_id,
                    ApprovalRequest.status == ApprovalStatus.PENDING
                )
            )
            .values(
                status=ApprovalStatus.APPROVED if approved else ApprovalStatus.REJECTED,
                decision=approved,
                decision_by=decided_by,
                decision_at=datetime.now(timezone.utc),
                decision_comment=comment,
                updated_at=datetime.now(timezone.utc)
            )
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        if result.rowcount > 0:
            logger.info(f"Updated approval {approval_id}: {'approved' if approved else 'rejected'} by {decided_by}")
            return True
        return False
    
    async def check_and_timeout_approvals(self) -> List[ApprovalRequest]:
        """Check for timed out approvals and update their status."""
        now = datetime.now(timezone.utc)
        
        # Find approvals that have timed out
        stmt = (
            select(ApprovalRequest)
            .where(
                and_(
                    ApprovalRequest.status == ApprovalStatus.PENDING,
                    ApprovalRequest.timeout_at <= now
                )
            )
        )
        
        result = await self.session.execute(stmt)
        timed_out = result.scalars().all()
        
        if timed_out:
            # Update status to TIMEOUT
            timeout_ids = [a.id for a in timed_out]
            update_stmt = (
                update(ApprovalRequest)
                .where(ApprovalRequest.id.in_(timeout_ids))
                .values(
                    status=ApprovalStatus.TIMEOUT,
                    updated_at=now
                )
            )
            await self.session.execute(update_stmt)
            await self.session.commit()
            
            logger.warning(f"Timed out {len(timed_out)} approvals")
        
        return timed_out
    
    async def escalate_approval(self, approval_id: UUID) -> Optional[str]:
        """Escalate approval to next level."""
        approval = await self.get_approval_by_id(approval_id)
        if not approval or not approval.escalation_path:
            return None
        
        # Determine next approver
        current_level = approval.escalation_level or 0
        if current_level < len(approval.escalation_path) - 1:
            next_approver = approval.escalation_path[current_level + 1]
            
            stmt = (
                update(ApprovalRequest)
                .where(ApprovalRequest.id == approval_id)
                .values(
                    approver=next_approver,
                    escalation_level=current_level + 1,
                    status=ApprovalStatus.ESCALATED,
                    updated_at=datetime.now(timezone.utc)
                )
            )
            
            await self.session.execute(stmt)
            await self.session.commit()
            
            logger.info(f"Escalated approval {approval_id} to {next_approver}")
            return next_approver
        
        return None
    
    async def get_workflow_approvals(self, workflow_run_id: str) -> List[ApprovalRequest]:
        """Get all approvals for a workflow."""
        stmt = (
            select(ApprovalRequest)
            .where(ApprovalRequest.workflow_run_id == workflow_run_id)
            .order_by(ApprovalRequest.created_at.asc())
        )
        
        result = await self.session.execute(stmt)
        return result.scalars().all()


class WorkflowExecutionRepository:
    """Repository for workflow execution state operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def save_execution_state(
        self,
        workflow_run_id: str,
        workflow_name: str,
        state: str,
        context: Dict[str, Any],
        workflow_definition: Optional[Dict[str, Any]] = None,
        pending_steps: Optional[List[Dict]] = None,
        pending_approval_ids: Optional[List[str]] = None
    ) -> WorkflowExecution:
        """Save or update workflow execution state."""
        # Check if exists
        stmt = select(WorkflowExecution).where(WorkflowExecution.id == workflow_run_id)
        result = await self.session.execute(stmt)
        execution = result.scalar_one_or_none()
        
        now = datetime.now(timezone.utc)
        
        if execution:
            # Update existing
            execution.state = state
            execution.context = context
            execution.last_updated = now
            
            if state == "paused":
                execution.paused_at = now
                execution.pending_steps = pending_steps or []
                execution.pending_approval_ids = pending_approval_ids or []
            elif state == "running" and execution.state == "paused":
                execution.resumed_at = now
            elif state in ["completed", "failed"]:
                execution.completed_at = now
        else:
            # Create new
            execution = WorkflowExecution(
                id=workflow_run_id,
                workflow_name=workflow_name,
                workflow_definition=workflow_definition,
                state=state,
                context=context,
                started_at=now,
                paused_at=now if state == "paused" else None,
                pending_steps=pending_steps or [],
                pending_approval_ids=pending_approval_ids or []
            )
            self.session.add(execution)
        
        await self.session.commit()
        await self.session.refresh(execution)
        return execution
    
    async def get_paused_executions_with_completed_approvals(self) -> List[WorkflowExecution]:
        """Get paused workflow executions that have completed approvals."""
        # First, get paused executions
        stmt = (
            select(WorkflowExecution)
            .where(WorkflowExecution.state == "paused")
        )
        
        result = await self.session.execute(stmt)
        paused_executions = result.scalars().all()
        
        ready_to_resume = []
        
        for execution in paused_executions:
            if not execution.pending_approval_ids:
                continue
            
            # Check if all approvals are completed
            approval_stmt = (
                select(ApprovalRequest)
                .where(
                    and_(
                        ApprovalRequest.workflow_run_id == execution.id,
                        ApprovalRequest.status == ApprovalStatus.PENDING
                    )
                )
            )
            
            approval_result = await self.session.execute(approval_stmt)
            pending_approvals = approval_result.scalars().all()
            
            # If no pending approvals, ready to resume
            if not pending_approvals:
                ready_to_resume.append(execution)
        
        return ready_to_resume
    
    async def get_execution_by_id(self, workflow_run_id: str) -> Optional[WorkflowExecution]:
        """Get workflow execution by ID."""
        stmt = select(WorkflowExecution).where(WorkflowExecution.id == workflow_run_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def update_execution_state(
        self,
        workflow_run_id: str,
        state: str,
        context: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Update workflow execution state."""
        values = {
            "state": state,
            "last_updated": datetime.now(timezone.utc)
        }
        
        if context is not None:
            values["context"] = context
        
        if state == "completed" or state == "failed":
            values["completed_at"] = datetime.now(timezone.utc)
        
        stmt = (
            update(WorkflowExecution)
            .where(WorkflowExecution.id == workflow_run_id)
            .values(**values)
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        return result.rowcount > 0