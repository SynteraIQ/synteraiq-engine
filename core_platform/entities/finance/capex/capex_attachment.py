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
    DateTime, Integer, Index, Boolean, BigInteger
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import TenantScopedMixin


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


class CapExAttachment(BaseEntity, TenantScopedMixin):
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
    filename = Column(
        String(255),
        nullable=False,
        comment="File name"
    )
    
    original_filename = Column(
        String(255),
        nullable=False,
        comment="Original file name"
    )
    
    file_path = Column(
        String(500),
        nullable=True,
        comment="File path in storage"
    )
    
    file_size = Column(
        BigInteger,
        nullable=False,
        comment="File size in bytes"
    )
    
    content_type = Column(
        String(100),
        nullable=False,
        comment="Content type of the file"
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
        default='DOCUMENT',
        comment="Type of attachment"
    )
    
    status = Column(
        String(20),
        nullable=False,
        default='ACTIVE',
        comment="Current status of attachment"
    )
    
    metadata_json = Column(
        JSONB,
        nullable=False,
        default={},
        comment="Additional metadata"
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
        if self.status != 'ACTIVE':
            return None
            
        # For MVP, return local file path
        # TODO: Implement S3/Azure presigned URL generation
        if self.file_path:
            return f"/api/v1/attachments/{self.id}/download"
        
        return None
    
    def is_image(self) -> bool:
        """Check if attachment is an image"""
        if not self.original_filename:
            return False
        ext = self.original_filename.lower().split('.')[-1] if '.' in self.original_filename else ''
        image_extensions = {'jpg', 'jpeg', 'png', 'gif', 'bmp', 'svg'}
        return ext in image_extensions
    
    def is_document(self) -> bool:
        """Check if attachment is a document"""
        if not self.original_filename:
            return False
        ext = self.original_filename.lower().split('.')[-1] if '.' in self.original_filename else ''
        doc_extensions = {'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx'}
        return ext in doc_extensions
    
    def __repr__(self):
        return f"<CapExAttachment(id={self.id}, file={self.filename}, proposal={self.proposal_id})>"