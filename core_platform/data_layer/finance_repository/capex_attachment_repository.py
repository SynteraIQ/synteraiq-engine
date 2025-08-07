"""
CapEx Proposal Attachment Repository

Data access layer for CapEx proposal attachments.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, and_, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.finance import (
    CapExProposalAttachment, AttachmentType, CapExProposal
)


class CapExAttachmentRepository:
    """
    Repository for CapEx proposal attachment operations.
    
    Handles CRUD operations for file attachments.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, attachment: CapExProposalAttachment) -> CapExProposalAttachment:
        """
        Create a new attachment record.
        
        Args:
            attachment: CapExProposalAttachment entity to save
            
        Returns:
            Created CapExProposalAttachment with ID
        """
        self.session.add(attachment)
        await self.session.commit()
        await self.session.refresh(attachment)
        return attachment
    
    async def find_by_id(
        self,
        attachment_id: UUID,
        account_id: Optional[UUID] = None
    ) -> Optional[CapExProposalAttachment]:
        """
        Find attachment by ID with optional account filter.
        
        Args:
            attachment_id: Attachment UUID
            account_id: Optional account UUID for security filtering
            
        Returns:
            CapExProposalAttachment if found, None otherwise
        """
        stmt = select(CapExProposalAttachment).where(
            and_(
                CapExProposalAttachment.id == attachment_id,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        ).options(
            selectinload(CapExProposalAttachment.proposal),
            selectinload(CapExProposalAttachment.uploader)
        )
        
        # If account_id provided, join with proposal to check ownership
        if account_id:
            stmt = stmt.join(CapExProposal).where(
                CapExProposal.account_id == account_id
            )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def update(
        self,
        attachment_id: UUID,
        update_data: Dict[str, Any]
    ) -> bool:
        """
        Update an attachment record.
        
        Args:
            attachment_id: Attachment UUID
            update_data: Dictionary of fields to update
            
        Returns:
            True if updated, False if not found
        """
        stmt = select(CapExProposalAttachment).where(
            and_(
                CapExProposalAttachment.id == attachment_id,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        attachment = result.scalar_one_or_none()
        
        if not attachment:
            return False
        
        for key, value in update_data.items():
            if hasattr(attachment, key):
                setattr(attachment, key, value)
        
        await self.session.commit()
        return True
    
    async def delete(self, attachment_id: UUID) -> bool:
        """
        Soft delete an attachment.
        
        Args:
            attachment_id: Attachment UUID
            
        Returns:
            True if deleted, False if not found
        """
        from datetime import datetime
        
        return await self.update(
            attachment_id,
            {'deleted_at': datetime.utcnow()}
        )
    
    async def list_by_proposal(
        self,
        proposal_id: UUID,
        file_type: Optional[AttachmentType] = None,
        is_primary: Optional[bool] = None
    ) -> List[CapExProposalAttachment]:
        """
        List attachments for a proposal.
        
        Args:
            proposal_id: Proposal UUID
            file_type: Optional filter by attachment type
            is_primary: Optional filter for primary documents
            
        Returns:
            List of CapExProposalAttachment entities
        """
        stmt = select(CapExProposalAttachment).where(
            and_(
                CapExProposalAttachment.proposal_id == proposal_id,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        )
        
        if file_type:
            stmt = stmt.where(CapExProposalAttachment.file_type == file_type)
        
        if is_primary is not None:
            stmt = stmt.where(CapExProposalAttachment.is_primary == is_primary)
        
        # Order by upload date desc
        stmt = stmt.order_by(CapExProposalAttachment.uploaded_at.desc())
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_primary_by_type(
        self,
        proposal_id: UUID,
        file_type: AttachmentType
    ) -> Optional[CapExProposalAttachment]:
        """
        Get the primary attachment of a specific type.
        
        Args:
            proposal_id: Proposal UUID
            file_type: Attachment type
            
        Returns:
            Primary attachment if found, None otherwise
        """
        stmt = select(CapExProposalAttachment).where(
            and_(
                CapExProposalAttachment.proposal_id == proposal_id,
                CapExProposalAttachment.file_type == file_type,
                CapExProposalAttachment.is_primary == True,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def count_by_proposal(
        self,
        proposal_id: UUID,
        file_type: Optional[AttachmentType] = None
    ) -> int:
        """
        Count attachments for a proposal.
        
        Args:
            proposal_id: Proposal UUID
            file_type: Optional filter by type
            
        Returns:
            Count of attachments
        """
        stmt = select(func.count(CapExProposalAttachment.id)).where(
            and_(
                CapExProposalAttachment.proposal_id == proposal_id,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        )
        
        if file_type:
            stmt = stmt.where(CapExProposalAttachment.file_type == file_type)
        
        result = await self.session.execute(stmt)
        return result.scalar() or 0
    
    async def get_total_size_by_proposal(
        self,
        proposal_id: UUID
    ) -> int:
        """
        Get total file size for all attachments of a proposal.
        
        Args:
            proposal_id: Proposal UUID
            
        Returns:
            Total size in bytes
        """
        stmt = select(func.sum(CapExProposalAttachment.file_size)).where(
            and_(
                CapExProposalAttachment.proposal_id == proposal_id,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        return result.scalar() or 0
    
    async def mark_as_primary(
        self,
        attachment_id: UUID,
        proposal_id: UUID
    ) -> bool:
        """
        Mark an attachment as primary for its type.
        Unmarks other attachments of the same type.
        
        Args:
            attachment_id: Attachment UUID
            proposal_id: Proposal UUID for security
            
        Returns:
            True if successful, False otherwise
        """
        # Get the attachment
        attachment = await self.find_by_id(attachment_id)
        if not attachment or attachment.proposal_id != proposal_id:
            return False
        
        # Unmark other primary attachments of the same type
        stmt = select(CapExProposalAttachment).where(
            and_(
                CapExProposalAttachment.proposal_id == proposal_id,
                CapExProposalAttachment.file_type == attachment.file_type,
                CapExProposalAttachment.is_primary == True,
                CapExProposalAttachment.id != attachment_id,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        other_primaries = result.scalars().all()
        
        for other in other_primaries:
            await self.update(other.id, {'is_primary': False})
        
        # Mark this one as primary
        await self.update(attachment_id, {'is_primary': True})
        
        return True
    
    async def update_scan_status(
        self,
        attachment_id: UUID,
        scan_status: str,
        scan_result: Optional[str] = None
    ) -> bool:
        """
        Update virus/malware scan status.
        
        Args:
            attachment_id: Attachment UUID
            scan_status: New scan status
            scan_result: Optional scan result details
            
        Returns:
            True if updated, False otherwise
        """
        update_data = {'scan_status': scan_status}
        if scan_result:
            update_data['scan_result'] = scan_result
        
        return await self.update(attachment_id, update_data)
    
    async def get_by_file_path(
        self,
        file_path: str,
        proposal_id: UUID
    ) -> Optional[CapExProposalAttachment]:
        """
        Get attachment by file path for a proposal.
        
        Args:
            file_path: File storage path
            proposal_id: Proposal UUID
            
        Returns:
            Attachment if found, None otherwise
        """
        stmt = select(CapExProposalAttachment).where(
            and_(
                CapExProposalAttachment.file_path == file_path,
                CapExProposalAttachment.proposal_id == proposal_id,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def cleanup_old_versions(
        self,
        proposal_id: UUID,
        file_type: AttachmentType,
        keep_versions: int = 3
    ) -> int:
        """
        Clean up old versions of attachments, keeping only the latest N versions.
        
        Args:
            proposal_id: Proposal UUID
            file_type: Attachment type
            keep_versions: Number of versions to keep
            
        Returns:
            Number of attachments deleted
        """
        # Get all attachments of this type, ordered by version desc
        stmt = select(CapExProposalAttachment).where(
            and_(
                CapExProposalAttachment.proposal_id == proposal_id,
                CapExProposalAttachment.file_type == file_type,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        ).order_by(CapExProposalAttachment.version.desc())
        
        result = await self.session.execute(stmt)
        attachments = list(result.scalars().all())
        
        # Keep only the latest N versions
        deleted_count = 0
        for i, attachment in enumerate(attachments):
            if i >= keep_versions:
                await self.delete(attachment.id)
                deleted_count += 1
        
        return deleted_count
    
    async def find_by_filename(
        self,
        proposal_id: UUID,
        filename: str
    ) -> List[CapExProposalAttachment]:
        """
        Find attachments by filename for versioning.
        
        Args:
            proposal_id: Proposal UUID
            filename: Original filename
            
        Returns:
            List of attachments with the same filename (different versions)
        """
        stmt = select(CapExProposalAttachment).where(
            and_(
                CapExProposalAttachment.proposal_id == proposal_id,
                CapExProposalAttachment.file_name == filename,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        ).order_by(CapExProposalAttachment.version.desc())
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def unset_primary_for_type(
        self,
        proposal_id: UUID,
        file_type: AttachmentType
    ) -> None:
        """
        Unset primary flag for all attachments of a specific type.
        
        Args:
            proposal_id: Proposal UUID
            file_type: Attachment type
        """
        stmt = update(CapExProposalAttachment).where(
            and_(
                CapExProposalAttachment.proposal_id == proposal_id,
                CapExProposalAttachment.file_type == file_type,
                CapExProposalAttachment.is_primary == True,
                CapExProposalAttachment.deleted_at.is_(None)
            )
        ).values(is_primary=False)
        
        await self.session.execute(stmt)
        await self.session.commit()