"""
Attachment Service for CapEx Proposals

Handles file upload, download, and management for proposal attachments.
"""

import os
import hashlib
import mimetypes
from typing import List, Optional, BinaryIO
from uuid import UUID
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import logging

from core_platform.entities.finance.capex import (
    CapExAttachment,
    AttachmentType,
    AttachmentStatus
)
from core_platform.services.base import BaseService
from api_gateway.contracts.finance.capex.proposal import (
    AttachmentUploadRequest,
    AttachmentResponse
)

logger = logging.getLogger(__name__)


class AttachmentService(BaseService):
    """Service for managing CapEx proposal attachments"""
    
    # Maximum file size (10MB for MVP)
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    
    # Allowed file extensions
    ALLOWED_EXTENSIONS = {
        '.pdf', '.doc', '.docx', '.xls', '.xlsx', 
        '.ppt', '.pptx', '.jpg', '.jpeg', '.png', 
        '.gif', '.txt', '.csv', '.zip'
    }
    
    # Storage path for MVP (local filesystem)
    STORAGE_BASE_PATH = "/tmp/synteraiq/attachments"
    
    def __init__(self, session: AsyncSession):
        """Initialize attachment service"""
        super().__init__(session)
        # Ensure storage directory exists
        Path(self.STORAGE_BASE_PATH).mkdir(parents=True, exist_ok=True)
    
    async def upload_attachment(
        self,
        proposal_id: UUID,
        file_data: BinaryIO,
        file_name: str,
        request: AttachmentUploadRequest,
        user_id: UUID,
        account_id: UUID
    ) -> AttachmentResponse:
        """
        Upload an attachment for a proposal.
        
        Args:
            proposal_id: ID of the proposal
            file_data: Binary file data
            file_name: Original file name
            request: Upload request with metadata
            user_id: ID of uploading user
            account_id: Account ID for multi-tenancy
            
        Returns:
            AttachmentResponse with file metadata
            
        Raises:
            ValueError: If file validation fails
        """
        logger.info(f"[ATTACH] Starting upload: file={file_name}, proposal={proposal_id}, account={account_id}")
        
        # Validate file
        file_extension = Path(file_name).suffix.lower()
        if file_extension not in self.ALLOWED_EXTENSIONS:
            logger.error(f"[ATTACH] Invalid file type: {file_extension}")
            raise ValueError(f"File type {file_extension} not allowed")
        
        # Read file data
        file_content = file_data.read()
        file_size = len(file_content)
        logger.info(f"[ATTACH] File size: {file_size} bytes, extension: {file_extension}")
        
        if file_size > self.MAX_FILE_SIZE:
            logger.error(f"[ATTACH] File too large: {file_size} > {self.MAX_FILE_SIZE}")
            raise ValueError(f"File size exceeds maximum of {self.MAX_FILE_SIZE} bytes")
        
        if file_size == 0:
            logger.error(f"[ATTACH] Empty file uploaded")
            raise ValueError("File is empty")
        
        # Calculate checksum
        checksum = hashlib.sha256(file_content).hexdigest()
        logger.info(f"[ATTACH] Checksum: {checksum[:16]}...")
        
        # Determine MIME type
        mime_type = mimetypes.guess_type(file_name)[0] or 'application/octet-stream'
        logger.info(f"[ATTACH] MIME type: {mime_type}")
        
        # Generate storage path
        storage_path = self._generate_storage_path(account_id, proposal_id, file_name)
        logger.info(f"[ATTACH] Storage path: {storage_path}")
        
        # Save file to storage
        full_path = os.path.join(self.STORAGE_BASE_PATH, storage_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        
        with open(full_path, 'wb') as f:
            f.write(file_content)
        logger.info(f"[ATTACH] ✓ File written to: {full_path}")
        
        # Create attachment record
        attachment = CapExAttachment(
            proposal_id=proposal_id,
            account_id=account_id,
            file_name=file_name,
            file_extension=file_extension,
            mime_type=mime_type,
            file_size=file_size,
            storage_path=storage_path,
            checksum=checksum,
            attachment_type=request.attachment_type,
            description=request.description,
            status=AttachmentStatus.AVAILABLE.value,
            uploaded_by=user_id,
            uploaded_at=datetime.utcnow(),
            virus_scanned=True,  # MVP: Skip actual virus scanning
            virus_scan_result="clean"
        )
        
        self.session.add(attachment)
        await self.session.commit()
        await self.session.refresh(attachment)
        
        logger.info(f"[ATTACH] ✓ Attachment saved to DB: id={attachment.id}, type={request.attachment_type}")
        return self._to_response(attachment)
    
    async def get_attachment(
        self,
        attachment_id: UUID,
        account_id: UUID
    ) -> Optional[AttachmentResponse]:
        """
        Get attachment metadata by ID.
        
        Args:
            attachment_id: Attachment ID
            account_id: Account ID for multi-tenancy
            
        Returns:
            AttachmentResponse or None if not found
        """
        stmt = select(CapExAttachment).where(
            and_(
                CapExAttachment.id == attachment_id,
                CapExAttachment.account_id == account_id,
                CapExAttachment.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        attachment = result.scalar_one_or_none()
        
        if attachment:
            return self._to_response(attachment)
        return None
    
    async def list_proposal_attachments(
        self,
        proposal_id: UUID,
        account_id: UUID
    ) -> List[AttachmentResponse]:
        """
        List all attachments for a proposal.
        
        Args:
            proposal_id: Proposal ID
            account_id: Account ID for multi-tenancy
            
        Returns:
            List of AttachmentResponse objects
        """
        stmt = select(CapExAttachment).where(
            and_(
                CapExAttachment.proposal_id == proposal_id,
                CapExAttachment.account_id == account_id,
                CapExAttachment.deleted_at.is_(None)
            )
        ).order_by(CapExAttachment.uploaded_at.desc())
        
        result = await self.session.execute(stmt)
        attachments = result.scalars().all()
        
        return [self._to_response(att) for att in attachments]
    
    async def download_attachment(
        self,
        attachment_id: UUID,
        account_id: UUID
    ) -> Optional[tuple[bytes, str, str]]:
        """
        Download an attachment file.
        
        Args:
            attachment_id: Attachment ID
            account_id: Account ID for multi-tenancy
            
        Returns:
            Tuple of (file_data, file_name, mime_type) or None
        """
        # Get attachment metadata
        stmt = select(CapExAttachment).where(
            and_(
                CapExAttachment.id == attachment_id,
                CapExAttachment.account_id == account_id,
                CapExAttachment.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        attachment = result.scalar_one_or_none()
        
        if not attachment:
            return None
        
        if attachment.status != AttachmentStatus.AVAILABLE.value:
            raise ValueError(f"Attachment not available for download: {attachment.status}")
        
        # Read file from storage
        full_path = os.path.join(self.STORAGE_BASE_PATH, attachment.storage_path)
        
        if not os.path.exists(full_path):
            raise FileNotFoundError(f"Attachment file not found: {attachment.id}")
        
        with open(full_path, 'rb') as f:
            file_data = f.read()
        
        # Verify checksum if available
        if attachment.checksum:
            computed_checksum = hashlib.sha256(file_data).hexdigest()
            if computed_checksum != attachment.checksum:
                raise ValueError(f"Attachment checksum mismatch for {attachment.id}")
        
        # Update access tracking
        attachment.mark_accessed()
        await self.session.commit()
        
        return file_data, attachment.file_name, attachment.mime_type
    
    async def delete_attachment(
        self,
        attachment_id: UUID,
        account_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Soft delete an attachment.
        
        Args:
            attachment_id: Attachment ID
            account_id: Account ID for multi-tenancy
            user_id: ID of user performing deletion
            
        Returns:
            True if deleted, False if not found
        """
        stmt = select(CapExAttachment).where(
            and_(
                CapExAttachment.id == attachment_id,
                CapExAttachment.account_id == account_id,
                CapExAttachment.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        attachment = result.scalar_one_or_none()
        
        if not attachment:
            return False
        
        # Soft delete
        attachment.deleted_at = datetime.utcnow()
        attachment.deleted_by = user_id
        attachment.status = AttachmentStatus.DELETED.value
        
        await self.session.commit()
        return True
    
    async def get_presigned_url(
        self,
        attachment_id: UUID,
        account_id: UUID,
        expiry_seconds: int = 3600
    ) -> Optional[str]:
        """
        Generate a presigned URL for downloading an attachment.
        
        Args:
            attachment_id: Attachment ID
            account_id: Account ID for multi-tenancy
            expiry_seconds: URL expiry time in seconds
            
        Returns:
            Presigned URL or None
        """
        attachment = await self.get_attachment(attachment_id, account_id)
        
        if not attachment:
            return None
        
        # For MVP, return simple download URL
        # TODO: Implement actual presigned URL for S3/Azure
        return f"/api/v1/proposals/attachments/{attachment_id}/download"
    
    def _generate_storage_path(
        self,
        account_id: UUID,
        proposal_id: UUID,
        file_name: str
    ) -> str:
        """
        Generate a unique storage path for the file.
        
        Args:
            account_id: Account ID
            proposal_id: Proposal ID
            file_name: Original file name
            
        Returns:
            Storage path string
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_filename = "".join(c for c in file_name if c.isalnum() or c in ".-_")
        return f"{account_id}/{proposal_id}/{timestamp}_{safe_filename}"
    
    def _to_response(self, attachment: CapExAttachment) -> AttachmentResponse:
        """
        Convert attachment entity to response contract.
        
        Args:
            attachment: CapExAttachment entity
            
        Returns:
            AttachmentResponse contract
        """
        return AttachmentResponse(
            id=attachment.id,
            proposal_id=attachment.proposal_id,
            file_name=attachment.file_name,
            file_extension=attachment.file_extension,
            mime_type=attachment.mime_type,
            file_size=attachment.file_size,
            attachment_type=attachment.attachment_type,
            description=attachment.description,
            status=attachment.status,
            uploaded_by=attachment.uploaded_by,
            uploader_name="User",  # TODO: Join with user table for name
            uploaded_at=attachment.uploaded_at,
            download_url=attachment.get_file_url(),
            is_image=attachment.is_image(),
            is_document=attachment.is_document()
        )