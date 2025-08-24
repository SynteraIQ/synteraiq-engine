"""
CapEx Attachment Entity

Represents file attachments for CapEx proposals.
Supports multiple file types and tracks upload metadata.
"""

import enum
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    DateTime, Integer, Index
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, validates
from datetime import datetime, timezone

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class AttachmentType(str, enum.Enum):
    """Attachment type enumeration"""
    JUSTIFICATION = "justification"
    QUOTE = "quote"  
    SPECIFICATION = "specification"
    APPROVAL_DOCUMENT = "approval_document"
    OTHER = "other"


class CapExAttachment(BaseEntity, StandardEntityMixin):
    """
    CapEx Attachment Entity
    
    Represents file attachments associated with CapEx proposals.
    Tracks metadata about uploaded files without storing the actual file content.
    """
    
    __tablename__ = "capex_attachments"
    __table_args__ = (
        Index('ix_capex_attachments_proposal', 'proposal_id'),
        Index('ix_capex_attachments_account', 'account_id'),
        Index('ix_capex_attachments_uploaded_at', 'uploaded_at'),
    )
    
    # Link to proposal
    proposal_id = Column(
        UUID(as_uuid=True),
        ForeignKey('capex_proposals.id', ondelete='CASCADE'),
        nullable=False,
        comment="Reference to the CapEx proposal"
    )
    
    # File metadata
    file_name = Column(
        String(255),
        nullable=False,
        comment="Original file name"
    )
    
    file_type = Column(
        String(50),
        nullable=False,
        comment="MIME type of the file"
    )
    
    file_size = Column(
        Integer,
        nullable=False,
        comment="File size in bytes"
    )
    
    # Storage reference
    storage_path = Column(
        String(500),
        nullable=True,
        comment="Path or key in external storage (S3, Azure Blob, etc.)"
    )
    
    storage_url = Column(
        Text,
        nullable=True,
        comment="Pre-signed URL for file access"
    )
    
    # Upload metadata
    uploaded_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who uploaded the file"
    )
    
    uploaded_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        comment="Timestamp when file was uploaded"
    )
    
    # Additional metadata
    description = Column(
        Text,
        nullable=True,
        comment="Optional description of the attachment"
    )
    
    attachment_type = Column(
        String(50),
        nullable=True,
        comment="Type of attachment (e.g., 'quote', 'specification', 'approval')"
    )
    
    # Relationships
    proposal = relationship(
        "CapExProposal",
        back_populates="attachments"
    )
    
    uploader = relationship(
        "User",
        foreign_keys=[uploaded_by]
    )
    
    @property
    def file_size_mb(self) -> float:
        """Get file size in megabytes"""
        return self.file_size / (1024 * 1024) if self.file_size else 0
    
    @property
    def is_image(self) -> bool:
        """Check if file is an image"""
        image_types = ['image/jpeg', 'image/png', 'image/gif', 'image/bmp', 'image/webp']
        return self.file_type in image_types
    
    @property
    def is_document(self) -> bool:
        """Check if file is a document"""
        doc_types = [
            'application/pdf',
            'application/msword',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'application/vnd.ms-excel',
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'text/plain',
            'text/csv'
        ]
        return self.file_type in doc_types
    
    @property
    def is_valid_type(self) -> bool:
        """Check if file type is acceptable for CapEx"""
        return self.is_document or self.is_image
    
    # ========== Validations ==========
    @validates('file_size')
    def validate_file_size(self, key, value):
        """Ensure file size is positive and within limits"""
        if value is not None:
            if value <= 0:
                raise ValueError("File size must be positive")
            # 100MB limit
            if value > 100 * 1024 * 1024:
                raise ValueError("File size exceeds 100MB limit")
        return value
    
    @validates('attachment_type')
    def validate_attachment_type(self, key, value):
        """Validate attachment type"""
        valid_types = [t.value for t in AttachmentType]
        if value and value not in valid_types:
            # Allow custom types but log warning
            import logging
            logging.warning(f"Non-standard attachment type: {value}")
        return value
    
    def __repr__(self):
        return f"<CapExAttachment(file_name={self.file_name}, proposal_id={self.proposal_id})>"