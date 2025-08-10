"""
Workflow Template Repository

Database access layer for workflow templates.
"""

from typing import Optional, List
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.workflow import WorkflowTemplate
from core_platform.repositories.base import BaseRepository


class WorkflowTemplateRepository(BaseRepository[WorkflowTemplate]):
    """Repository for workflow template operations."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(session, WorkflowTemplate)
    
    async def get_by_name(
        self, 
        name: str, 
        account_id: UUID
    ) -> Optional[WorkflowTemplate]:
        """
        Get template by name for an account.
        
        Args:
            name: Template name
            account_id: Account UUID
            
        Returns:
            WorkflowTemplate if found, None otherwise
        """
        stmt = select(WorkflowTemplate).where(
            WorkflowTemplate.name == name,
            WorkflowTemplate.account_id == account_id
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_by_account(
        self,
        account_id: UUID,
        limit: int = 100,
        offset: int = 0
    ) -> List[WorkflowTemplate]:
        """
        List templates for an account.
        
        Args:
            account_id: Account UUID
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of WorkflowTemplate entities
        """
        stmt = (
            select(WorkflowTemplate)
            .where(WorkflowTemplate.account_id == account_id)
            .order_by(WorkflowTemplate.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())