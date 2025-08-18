"""
CapEx Attachment Entity

Stores metadata for files attached to CapEx proposals.
Actual files stored in file system or cloud storage (S3/Azure).
"""

import enum
from typing import Optional
from datetime import datetime

from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    DateTime, Integer, Index, Boolean
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import TenantScopedMixin, SoftDeleteMixin


class AttachmentType(str, enum.Enum):
    """Types of attachments for CapEx proposals"""
    QUOTATION = "quotation"        # Vendor quotations
    INVOICE = "invoice"            # Invoice documents
    TECHNICAL_SPEC = "technical_spec"  # Technical specifications
    BUSINESS_CASE = "business_case"    # Business case documents
    APPROVAL_DOC = "approval_doc"      # Prior approval documents
    SUPPORTING = "supporting"      # General supporting documents
    OTHER = "other"                # Other documents


class AttachmentStatus(str, enum.Enum):
    """Status of attachment processing"""
    PENDING = "pending"            # Upload pending
    UPLOADED = "uploaded"          # Successfully uploaded
    PROCESSING = "processing"      # Being processed (virus scan, etc.)
    AVAILABLE = "available"        # Ready for download
    FAILED = "failed"              # Upload/processing failed
    DELETED = "deleted"            # Marked for deletion


class CapExAttachment(BaseEntity, TenantScopedMixin, SoftDeleteMixin):
    """
    CapEx Proposal Attachment Entity
    
    Stores metadata for files attached to proposals.
    Supports versioning through proposal versions.
    """
    
    __tablename__ = "capex_attachments"
    __table_args__ = (
        Index('ix_capex_attachments_proposal', 'proposal_id'),
        Index('ix_capex_attachments_type', 'attachment_type'),
        Index('ix_capex_attachments_status', 'status'),
    )
    
    # ========== Relationship ==========
    proposal_id = Column(
        UUID(as_uuid=True),
        ForeignKey('capex_proposals.id', ondelete='CASCADE'),
        nullable=False,
        comment="Parent proposal ID"
    )
    
    # ========== File Information ==========
    file_name = Column(
        String(255),
        nullable=False,
        comment="Original file name"
    )
    
    file_extension = Column(
        String(10),
        nullable=False,
        comment="File extension (pdf, xlsx, etc.)"
    )
    
    mime_type = Column(
        String(100),
        nullable=False,
        comment="MIME type of the file"
    )
    
    file_size = Column(
        Integer,
        nullable=False,
        comment="File size in bytes"
    )
    
    # ========== Storage Information ==========
    storage_path = Column(
        String(500),
        nullable=True,
        comment="Path/key in storage backend"
    )
    
    storage_bucket = Column(
        String(100),
        nullable=True,
        comment="Storage bucket/container name"
    )
    
    checksum = Column(
        String(64),
        nullable=True,
        comment="File checksum for integrity"
    )
    
    # ========== Metadata ==========
    attachment_type = Column(
        String(50),
        nullable=False,
        default=AttachmentType.SUPPORTING.value,
        comment="Type of attachment"
    )
    
    description = Column(
        Text,
        nullable=True,
        comment="Description of the attachment"
    )
    
    status = Column(
        String(20),
        nullable=False,
        default=AttachmentStatus.PENDING.value,
        comment="Current status of attachment"
    )
    
    # ========== Security ==========
    is_public = Column(
        Boolean,
        default=False,
        nullable=False,
        comment="Whether attachment is publicly accessible"
    )
    
    virus_scanned = Column(
        Boolean,
        default=False,
        nullable=False,
        comment="Whether file has been virus scanned"
    )
    
    virus_scan_result = Column(
        String(50),
        nullable=True,
        comment="Result of virus scan"
    )
    
    # ========== Upload Information ==========
    uploaded_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who uploaded the file"
    )
    
    uploaded_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        comment="Upload timestamp"
    )
    
    # ========== Access Control ==========
    download_count = Column(
        Integer,
        default=0,
        nullable=False,
        comment="Number of times downloaded"
    )
    
    last_accessed_at = Column(
        DateTime,
        nullable=True,
        comment="Last access timestamp"
    )
    
    expires_at = Column(
        DateTime,
        nullable=True,
        comment="Expiration time for temporary files"
    )
    
    # ========== Relationships ==========
    proposal = relationship(
        "CapExProposal",
        back_populates="attachments"
    )
    
    uploader = relationship(
        "User",
        foreign_keys=[uploaded_by]
    )
    
    # ========== Methods ==========
    def get_file_url(self, expiry_seconds: int = 3600) -> Optional[str]:
        """
        Generate a presigned URL for file download.
        
        Args:
            expiry_seconds: URL expiry time in seconds
            
        Returns:
            Presigned URL or None if not available
        """
        if self.status != AttachmentStatus.AVAILABLE:
            return None
            
        # For MVP, return local file path
        # TODO: Implement S3/Azure presigned URL generation
        if self.storage_path:
            return f"/api/v1/attachments/{self.id}/download"
        
        return None
    
    def mark_accessed(self):
        """Mark the attachment as accessed"""
        self.download_count += 1
        self.last_accessed_at = datetime.utcnow()
    
    def is_image(self) -> bool:
        """Check if attachment is an image"""
        image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.svg'}
        return self.file_extension.lower() in image_extensions
    
    def is_document(self) -> bool:
        """Check if attachment is a document"""
        doc_extensions = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx'}
        return self.file_extension.lower() in doc_extensions
    
    def __repr__(self):
        return f"<CapExAttachment(id={self.id}, file={self.file_name}, proposal={self.proposal_id})>"