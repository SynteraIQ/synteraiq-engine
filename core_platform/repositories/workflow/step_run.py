"""
Step Run Repository

Data access layer for StepRun entities.
"""
from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, update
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
        
        stmt = stmt.order_by(StepRun.sequence, StepRun.created_at)
        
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
                StepRun.step_id == step_id
            )
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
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
        await self.session.commit()
        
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