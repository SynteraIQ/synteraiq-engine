"""
CapEx Attachment Service

Business logic for managing CapEx proposal attachments with support for multiple files.
"""

import os
import hashlib
import mimetypes
from typing import List, Optional, Dict, Any, BinaryIO
from uuid import UUID, uuid4
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func

from core_platform.entities.finance import (
    CapExProposalAttachment, AttachmentType, CapExProposal
)
from core_platform.data_layer.finance_repository import (
    CapExAttachmentRepository, CapExProposalRepository
)

logger = logging.getLogger(__name__)


class CapExAttachmentService:
    """
    Service for managing CapEx proposal attachments.
    
    Features:
    - Multiple file upload support
    - Different attachment types (SOW, Estimate, Technical, etc.)
    - File validation and security scanning
    - Version management for document updates
    - Storage abstraction (local, S3, Azure)
    """
    
    # File size limits by type (in MB)
    FILE_SIZE_LIMITS = {
        AttachmentType.SOW: 25,
        AttachmentType.ESTIMATE: 25,
        AttachmentType.TECHNICAL: 50,
        AttachmentType.VENDOR_QUOTE: 25,
        AttachmentType.CONTRACT: 50,
        AttachmentType.SUPPORTING: 10,
        AttachmentType.APPROVAL: 10,
        AttachmentType.OTHER: 10
    }
    
    # Allowed MIME types
    ALLOWED_MIME_TYPES = {
        'application/pdf',
        'application/msword',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.ms-excel',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'application/vnd.ms-powerpoint',
        'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        'text/plain',
        'text/csv',
        'image/jpeg',
        'image/png',
        'image/gif',
        'image/bmp',
        'image/tiff',
        'application/zip',
        'application/x-rar-compressed'
    }
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.attachment_repo = CapExAttachmentRepository(session)
        self.proposal_repo = CapExProposalRepository(session)
    
    async def upload_attachments(
        self,
        proposal_id: UUID,
        account_id: UUID,
        user_id: UUID,
        files: List[Dict[str, Any]]
    ) -> List[CapExProposalAttachment]:
        """
        Upload multiple attachments to a proposal.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Account UUID for security
            user_id: User uploading the files
            files: List of file dictionaries with keys:
                - filename: Original filename
                - content: File binary content
                - file_type: AttachmentType
                - description: Optional description
                - is_primary: Whether this is the primary document
        
        Returns:
            List of created attachment entities
        
        Raises:
            ValueError: If validation fails
        """
        # Verify proposal exists and belongs to account
        proposal = await self.proposal_repo.find_by_id(proposal_id, account_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")
        
        # Check if proposal is editable
        if not proposal.is_editable:
            raise ValueError(
                f"Cannot upload attachments to proposal in status {proposal.status.value}"
            )
        
        created_attachments = []
        
        for file_data in files:
            try:
                # Validate file
                self._validate_file(file_data)
                
                # Process and create attachment
                attachment = await self._create_attachment(
                    proposal_id=proposal_id,
                    user_id=user_id,
                    file_data=file_data
                )
                
                created_attachments.append(attachment)
                
            except Exception as e:
                logger.error(f"Failed to upload file {file_data.get('filename')}: {e}")
                # Continue with other files or raise based on requirements
                raise ValueError(f"Failed to upload {file_data.get('filename')}: {str(e)}")
        
        logger.info(
            f"Uploaded {len(created_attachments)} attachments to proposal {proposal.proposal_no}"
        )
        
        return created_attachments
    
    async def upload_single_attachment(
        self,
        proposal_id: UUID,
        account_id: UUID,
        user_id: UUID,
        filename: str,
        content: bytes,
        file_type: AttachmentType,
        description: Optional[str] = None,
        is_primary: bool = False
    ) -> CapExProposalAttachment:
        """
        Upload a single attachment to a proposal.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Account UUID for security
            user_id: User uploading the file
            filename: Original filename
            content: File binary content
            file_type: Type of attachment
            description: Optional description
            is_primary: Whether this is the primary document of its type
        
        Returns:
            Created attachment entity
        """
        file_data = {
            'filename': filename,
            'content': content,
            'file_type': file_type,
            'description': description,
            'is_primary': is_primary
        }
        
        attachments = await self.upload_attachments(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            files=[file_data]
        )
        
        return attachments[0] if attachments else None
    
    async def get_attachment(
        self,
        attachment_id: UUID,
        account_id: UUID
    ) -> Optional[CapExProposalAttachment]:
        """
        Get an attachment by ID.
        
        Args:
            attachment_id: Attachment UUID
            account_id: Account UUID for security
        
        Returns:
            Attachment entity if found
        """
        return await self.attachment_repo.find_by_id(attachment_id, account_id)
    
    async def list_proposal_attachments(
        self,
        proposal_id: UUID,
        account_id: UUID,
        file_type: Optional[AttachmentType] = None
    ) -> List[CapExProposalAttachment]:
        """
        List all attachments for a proposal.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Account UUID for security
            file_type: Optional filter by attachment type
        
        Returns:
            List of attachment entities
        """
        # Verify proposal exists and belongs to account
        proposal = await self.proposal_repo.find_by_id(proposal_id, account_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")
        
        return await self.attachment_repo.list_by_proposal(proposal_id, file_type)
    
    async def delete_attachment(
        self,
        attachment_id: UUID,
        account_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Delete an attachment.
        
        Args:
            attachment_id: Attachment UUID
            account_id: Account UUID for security
            user_id: User deleting the attachment
        
        Returns:
            True if deleted, False if not found
        
        Raises:
            ValueError: If proposal is not editable
        """
        # Get attachment with proposal
        attachment = await self.attachment_repo.find_by_id(attachment_id, account_id)
        if not attachment:
            return False
        
        # Check if proposal is editable
        proposal = await self.proposal_repo.find_by_id(attachment.proposal_id, account_id)
        if not proposal or not proposal.is_editable:
            raise ValueError("Cannot delete attachments from a submitted proposal")
        
        # Delete from storage (implement based on storage provider)
        await self._delete_from_storage(attachment)
        
        # Soft delete from database
        return await self.attachment_repo.delete(attachment_id)
    
    async def update_attachment_metadata(
        self,
        attachment_id: UUID,
        account_id: UUID,
        description: Optional[str] = None,
        is_primary: Optional[bool] = None
    ) -> Optional[CapExProposalAttachment]:
        """
        Update attachment metadata.
        
        Args:
            attachment_id: Attachment UUID
            account_id: Account UUID for security
            description: New description
            is_primary: Update primary status
        
        Returns:
            Updated attachment entity
        """
        attachment = await self.attachment_repo.find_by_id(attachment_id, account_id)
        if not attachment:
            return None
        
        update_data = {}
        if description is not None:
            update_data['description'] = description
        
        if is_primary is not None:
            # If setting as primary, unset other primary attachments of same type
            if is_primary:
                await self.attachment_repo.unset_primary_for_type(
                    attachment.proposal_id,
                    attachment.file_type
                )
            update_data['is_primary'] = is_primary
        
        if update_data:
            await self.attachment_repo.update(attachment_id, update_data)
        
        return await self.attachment_repo.find_by_id(attachment_id, account_id)
    
    def _validate_file(self, file_data: Dict[str, Any]) -> None:
        """
        Validate file before upload.
        
        Args:
            file_data: File data dictionary
        
        Raises:
            ValueError: If validation fails
        """
        filename = file_data.get('filename')
        content = file_data.get('content')
        file_type = file_data.get('file_type')
        
        if not filename or not content:
            raise ValueError("Filename and content are required")
        
        # Check file size
        size_mb = len(content) / (1024 * 1024)
        max_size = self.FILE_SIZE_LIMITS.get(file_type, 10)
        
        if size_mb > max_size:
            raise ValueError(
                f"File size {size_mb:.2f}MB exceeds limit of {max_size}MB for {file_type.value}"
            )
        
        # Check MIME type
        mime_type, _ = mimetypes.guess_type(filename)
        if mime_type and mime_type not in self.ALLOWED_MIME_TYPES:
            raise ValueError(f"File type {mime_type} is not allowed")
        
        # Check for suspicious extensions
        suspicious_extensions = {'.exe', '.bat', '.cmd', '.com', '.scr', '.vbs', '.js'}
        ext = os.path.splitext(filename)[1].lower()
        if ext in suspicious_extensions:
            raise ValueError(f"File extension {ext} is not allowed for security reasons")
    
    async def _create_attachment(
        self,
        proposal_id: UUID,
        user_id: UUID,
        file_data: Dict[str, Any]
    ) -> CapExProposalAttachment:
        """
        Create attachment entity and store file.
        
        Args:
            proposal_id: Proposal UUID
            user_id: User UUID
            file_data: File data dictionary
        
        Returns:
            Created attachment entity
        """
        filename = file_data['filename']
        content = file_data['content']
        file_type = file_data.get('file_type', AttachmentType.SUPPORTING)
        description = file_data.get('description')
        is_primary = file_data.get('is_primary', False)
        
        # Generate file metadata
        file_size = len(content)
        mime_type, _ = mimetypes.guess_type(filename)
        if not mime_type:
            mime_type = 'application/octet-stream'
        
        # Calculate checksum
        checksum = hashlib.sha256(content).hexdigest()
        
        # Store file (implement based on storage provider)
        storage_path, storage_metadata = await self._store_file(
            proposal_id, filename, content
        )
        
        # If setting as primary, unset other primary attachments of same type
        if is_primary:
            await self.attachment_repo.unset_primary_for_type(proposal_id, file_type)
        
        # Check for existing versions
        existing = await self.attachment_repo.find_by_filename(
            proposal_id, filename
        )
        version = 1
        if existing:
            # Get max version
            versions = [att.version for att in existing if att.version]
            version = max(versions) + 1 if versions else 1
        
        # Create attachment entity
        attachment = CapExProposalAttachment(
            id=uuid4(),
            proposal_id=proposal_id,
            file_name=filename,
            file_path=storage_path,
            file_type=file_type,
            file_size=file_size,
            mime_type=mime_type,
            description=description,
            version=version,
            is_primary=is_primary,
            uploaded_by=user_id,
            uploaded_at=datetime.utcnow(),
            storage_provider='local',  # Change based on implementation
            storage_metadata=storage_metadata,
            checksum=checksum,
            scan_status='pending'  # Will be updated by background scanner
        )
        
        # Save to database
        attachment = await self.attachment_repo.create(attachment)
        
        # TODO: Trigger virus scan in background
        
        return attachment
    
    async def _store_file(
        self,
        proposal_id: UUID,
        filename: str,
        content: bytes
    ) -> tuple[str, Dict[str, Any]]:
        """
        Store file in the configured storage provider.
        
        Args:
            proposal_id: Proposal UUID
            filename: Original filename
            content: File content
        
        Returns:
            Tuple of (storage_path, storage_metadata)
        """
        # For now, implement local storage
        # In production, use S3, Azure Blob, or GCS
        
        # Create directory structure
        base_dir = os.environ.get('UPLOAD_DIR', '/tmp/capex_uploads')
        proposal_dir = os.path.join(base_dir, str(proposal_id))
        os.makedirs(proposal_dir, exist_ok=True)
        
        # Generate unique filename to avoid collisions
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        safe_filename = f"{timestamp}_{filename}"
        file_path = os.path.join(proposal_dir, safe_filename)
        
        # Write file
        with open(file_path, 'wb') as f:
            f.write(content)
        
        storage_metadata = {
            'original_name': filename,
            'stored_name': safe_filename,
            'directory': proposal_dir
        }
        
        return file_path, storage_metadata
    
    async def _delete_from_storage(self, attachment: CapExProposalAttachment) -> None:
        """
        Delete file from storage.
        
        Args:
            attachment: Attachment entity
        """
        if attachment.storage_provider == 'local':
            try:
                if os.path.exists(attachment.file_path):
                    os.remove(attachment.file_path)
            except Exception as e:
                logger.error(f"Failed to delete file {attachment.file_path}: {e}")
        # Implement for other storage providers