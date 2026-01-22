"""
CapEx Attachment Repository

Repository for managing CapEx proposal attachments with database operations.
"""

from typing import List, Optional
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.repositories.base_repository import BaseRepository
from core_platform.entities.finance.capex.capex_attachment import CapExAttachment
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class AttachmentRepository(BaseRepository[CapExAttachment]):
    """
    Repository for CapEx attachment database operations.
    
    Handles:
    - CRUD operations for attachments
    - Access control queries
    - Full-text search
    - Soft delete operations
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(CapExAttachment, session)
    
    async def get_by_id_with_access(
        self, 
        attachment_id: UUID, 
        account_id: UUID, 
        workspace_id: UUID
    ) -> Optional[CapExAttachment]:
        """
        Get attachment with access control verification.
        
        Args:
            attachment_id: Attachment ID
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID for isolation
            
        Returns:
            CapExAttachment if found and accessible, None otherwise
        """
        stmt = select(self.model).where(
            and_(
                self.model.id == attachment_id,
                self.model.account_id == account_id,
                self.model.workspace_id == workspace_id,
                self.model.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def find_by_proposal(
        self,
        proposal_id: UUID,
        account_id: UUID,
        workspace_id: UUID
    ) -> List[CapExAttachment]:
        """
        Find all attachments for a specific proposal.
        
        Args:
            proposal_id: Proposal ID to find attachments for
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID for isolation
            
        Returns:
            List of attachments for the proposal
        """
        from core_platform.utils.logging import get_logger
        logger = get_logger(__name__)
        
        logger.debug(f"Repository: Finding attachments for proposal {proposal_id}")
        logger.debug(f"Filters: account_id={account_id}, workspace_id={workspace_id}")
        
        stmt = select(self.model).where(
            and_(
                self.model.proposal_id == proposal_id,
                self.model.account_id == account_id,
                self.model.workspace_id == workspace_id,
                self.model.deleted_at.is_(None)
            )
        ).order_by(self.model.uploaded_at.desc())
        
        result = await self.session.execute(stmt)
        attachments = list(result.scalars().all())
        
        logger.debug(f"Repository: Found {len(attachments)} attachments for proposal {proposal_id}")
        
        return attachments
    
    async def search_by_text(
        self,
        account_id: UUID,
        workspace_id: UUID,
        query: str,
        limit: int = 20
    ) -> List[CapExAttachment]:
        """
        Search attachments using full-text search on extracted text.
        
        Args:
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID for isolation
            query: Search query string
            limit: Maximum number of results
            
        Returns:
            List of matching attachments
        """
        # Using PostgreSQL full-text search
        stmt = select(self.model).where(
            and_(
                self.model.account_id == account_id,
                self.model.workspace_id == workspace_id,
                self.model.deleted_at.is_(None),
                self.model.extracted_text.is_not(None)
            )
        ).filter(
            # Full-text search using PostgreSQL ts_vector
            self.model.extracted_text.op('@@')(
                f"plainto_tsquery('english', '{query}')"
            )
        ).order_by(
            # Order by relevance
            self.model.extracted_text.op('@@')(
                f"plainto_tsquery('english', '{query}')"
            ).desc()
        ).limit(limit)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def soft_delete(
        self,
        attachment: CapExAttachment,
        deleted_by: UUID,
        reason: str = "User deletion"
    ) -> None:
        """
        Soft delete an attachment.
        
        Args:
            attachment: Attachment to delete
            deleted_by: User ID who deleted the attachment
            reason: Reason for deletion
        """
        attachment.deleted_at = datetime.now(timezone.utc)
        attachment.deleted_by = deleted_by
        attachment.delete_reason = reason
        await self.session.flush()
        
        logger.info(f"Attachment {attachment.id} soft deleted by {deleted_by}")
    
    async def find_by_type(
        self,
        proposal_id: UUID,
        attachment_type: str,
        account_id: UUID,
        workspace_id: UUID
    ) -> List[CapExAttachment]:
        """
        Find attachments by type for a proposal.
        
        Args:
            proposal_id: Proposal ID
            attachment_type: Type of attachment (quote, spec, etc.)
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID for isolation
            
        Returns:
            List of attachments of the specified type
        """
        stmt = select(self.model).where(
            and_(
                self.model.proposal_id == proposal_id,
                self.model.attachment_type == attachment_type,
                self.model.account_id == account_id,
                self.model.workspace_id == workspace_id,
                self.model.deleted_at.is_(None)
            )
        ).order_by(self.model.uploaded_at.desc())
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_total_size_for_proposal(
        self,
        proposal_id: UUID,
        account_id: UUID,
        workspace_id: UUID
    ) -> int:
        """
        Get total size of all attachments for a proposal.
        
        Args:
            proposal_id: Proposal ID
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID for isolation
            
        Returns:
            Total size in bytes
        """
        from sqlalchemy import func
        
        stmt = select(func.sum(self.model.file_size)).where(
            and_(
                self.model.proposal_id == proposal_id,
                self.model.account_id == account_id,
                self.model.workspace_id == workspace_id,
                self.model.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        total_size = result.scalar()
        return total_size or 0
    
    async def create(self, attachment: CapExAttachment) -> CapExAttachment:
        """
        Create a new attachment record.

        Args:
            attachment: Attachment entity to create

        Returns:
            Created attachment with ID
        """
        self.session.add(attachment)
        await self.session.flush()
        return attachment

    async def get_attachment_counts_for_proposals(
        self,
        proposal_ids: List[UUID],
        account_id: UUID
    ) -> dict[UUID, int]:
        """
        Get attachment counts for multiple proposals in a single query.

        Args:
            proposal_ids: List of proposal IDs to get counts for
            account_id: Account ID for multi-tenancy

        Returns:
            Dictionary mapping proposal_id to attachment count
        """
        from sqlalchemy import func

        if not proposal_ids:
            return {}

        stmt = (
            select(
                self.model.proposal_id,
                func.count(self.model.id).label('count')
            )
            .where(
                and_(
                    self.model.proposal_id.in_(proposal_ids),
                    self.model.account_id == account_id,
                    self.model.deleted_at.is_(None)
                )
            )
            .group_by(self.model.proposal_id)
        )

        result = await self.session.execute(stmt)
        counts = {row.proposal_id: row.count for row in result}

        # Return 0 for proposals with no attachments
        return {pid: counts.get(pid, 0) for pid in proposal_ids}