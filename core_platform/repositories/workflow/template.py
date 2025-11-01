"""
⚠️ DEPRECATED: Workflow Template Repository

THIS REPOSITORY IS DEPRECATED AND SHOULD NOT BE USED.
Workflow templates are not supported.

Kept for database migration history only.
"""

from typing import Optional, List
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from core_platform.entities.workflow import WorkflowTemplate
from core_platform.repositories.base_repository import BaseRepository


class WorkflowTemplateRepository(BaseRepository[WorkflowTemplate]):
    """
    ⚠️ DEPRECATED: Do not use in new code.

    Kept for database migration history only.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(WorkflowTemplate, session)

    async def get_by_code(
        self,
        template_code: str,
        account_id: UUID,
        version: Optional[str] = None
    ) -> Optional[WorkflowTemplate]:
        """Get template by code and version."""
        stmt = select(WorkflowTemplate).where(
            and_(
                WorkflowTemplate.name == template_code,
                WorkflowTemplate.account_id == account_id,
                WorkflowTemplate.is_active == True
            )
        )

        if version:
            stmt = stmt.where(WorkflowTemplate.version == version)
        else:
            # Get latest version
            stmt = stmt.order_by(WorkflowTemplate.created_at.desc())

        result = await self.session.execute(stmt.limit(1))
        return result.scalar_one_or_none()

    async def get_published(self, account_id: UUID) -> List[WorkflowTemplate]:
        """Get all published templates for an account."""
        stmt = select(WorkflowTemplate).where(
            and_(
                WorkflowTemplate.account_id == account_id,
                WorkflowTemplate.is_published == True,
                WorkflowTemplate.deleted_at.is_(None)
            )
        )

        result = await self.session.execute(stmt)
        return result.scalars().all()
