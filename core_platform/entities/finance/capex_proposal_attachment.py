"""
CapEx Proposal Attachment Entity

Manages file attachments for CapEx proposals including SOWs, estimates, and supporting documents.
"""

import enum
from typing import Optional
from datetime import datetime

from sqlalchemy import (
    Column, String, Text, Enum, ForeignKey, 
    DateTime, Integer, Boolean, Index, UniqueConstraint, BigInteger, JSON
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import SoftDeleteMixin


class AttachmentType(str, enum.Enum):
    """Type of attachment document"""
    SOW = "sow"                    # Statement of Work
    ESTIMATE = "estimate"          # Cost estimate/quotation
    SUPPORTING = "supporting"      # Supporting documentation
    TECHNICAL = "technical"        # Technical specifications
    VENDOR_QUOTE = "vendor_quote"  # Vendor quotation
    APPROVAL = "approval"          # Approval documents
    CONTRACT = "contract"          # Contract documents
    OTHER = "other"               # Other documents


class CapExProposalAttachment(BaseEntity, SoftDeleteMixin):
    """
    File attachment for CapEx proposals.
    
    Stores metadata about files attached to proposals including
    SOWs, estimates, vendor quotes, and supporting documentation.
    """
    
    __tablename__ = "capex_proposal_attachments"
    __table_args__ = (
        Index('ix_capex_attachment_proposal', 'proposal_id'),
        Index('ix_capex_attachment_type', 'file_type'),
        Index('ix_capex_attachment_uploaded_by', 'uploaded_by'),
        UniqueConstraint('proposal_id', 'file_path', name='uq_proposal_file_path'),
    )
    
    # ========== Relationship to Proposal ==========
    proposal_id = Column(
        UUID(as_uuid=True),
        ForeignKey('capex_proposals.id', ondelete='CASCADE'),
        nullable=False,
        comment="Reference to the parent proposal"
    )
    
    # ========== File Information ==========
    file_name = Column(
        String(255),
        nullable=False,
        comment="Original file name"
    )
    
    file_path = Column(
        String(500),
        nullable=False,
        comment="Storage path or URL of the file"
    )
    
    file_type = Column(
        Enum(AttachmentType),
        nullable=False,
        default=AttachmentType.SUPPORTING,
        comment="Type/category of the attachment"
    )
    
    # ========== File Metadata ==========
    file_size = Column(
        BigInteger,
        nullable=False,
        comment="File size in bytes"
    )
    
    mime_type = Column(
        String(100),
        nullable=False,
        comment="MIME type of the file"
    )
    
    # file_extension removed - derive from file_name
    
    # ========== Additional Information ==========
    description = Column(
        Text,
        nullable=True,
        comment="Description of the attachment"
    )
    
    version = Column(
        Integer,
        default=1,
        nullable=False,
        comment="Version number for document versioning"
    )
    
    is_primary = Column(
        Boolean,
        default=False,
        nullable=False,
        comment="Whether this is the primary document of its type"
    )
    
    # ========== Upload Information ==========
    uploaded_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=False,
        comment="User who uploaded the file"
    )
    
    uploaded_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        comment="Timestamp when file was uploaded"
    )
    
    # ========== Storage Information ==========
    storage_provider = Column(
        String(50),
        nullable=False,
        default="local",
        comment="Storage provider (local, s3, azure, gcp)"
    )
    
    storage_metadata = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Storage metadata including bucket, key, etc."
    )
    
    # ========== Security & Compliance ==========
    checksum = Column(
        String(64),
        nullable=True,
        comment="File checksum (SHA256) for integrity verification"
    )
    
    is_confidential = Column(
        Boolean,
        default=False,
        nullable=False,
        comment="Whether the document contains confidential information"
    )
    
    # retention_date removed - not in migration
    
    # ========== Processing Status ==========
    scan_status = Column(
        String(20),
        nullable=False,
        default="pending",
        comment="Virus/malware scan status: pending, scanning, clean, infected, error"
    )
    
    scan_result = Column(
        Text,
        nullable=True,
        comment="Scan result details"
    )
    
    # OCR fields removed - not in migration
    
    # ========== Relationships ==========
    proposal = relationship(
        "CapExProposal",
        back_populates="attachment_records",
        foreign_keys=[proposal_id]
    )
    
    uploader = relationship(
        "User",
        foreign_keys=[uploaded_by],
        back_populates="uploaded_attachments"
    )
    
    # ========== Properties ==========
    @property
    def is_valid(self) -> bool:
        """Check if attachment is valid and accessible"""
        return (
            self.scan_status == "clean" and 
            self.deleted_at is None and
            self.file_path is not None
        )
    
    @property
    def file_url(self) -> Optional[str]:
        """
        Generate access URL for the file.
        Implementation depends on storage provider.
        """
        if self.storage_provider == "local":
            return f"/api/v1/files/{self.id}/download"
        elif self.storage_provider == "s3":
            # Generate presigned URL for S3
            bucket = self.storage_metadata.get('bucket') if self.storage_metadata else None
            key = self.storage_metadata.get('key') if self.storage_metadata else None
            if bucket and key:
                return f"https://{bucket}.s3.amazonaws.com/{key}"
        elif self.storage_provider == "azure":
            container = self.storage_metadata.get('container') if self.storage_metadata else None
            blob = self.storage_metadata.get('blob') if self.storage_metadata else None
            if container and blob:
                return f"https://{container}.blob.core.windows.net/{blob}"
        return self.file_path
    
    @property
    def file_extension(self) -> Optional[str]:
        """Get file extension from file name"""
        if self.file_name and '.' in self.file_name:
            return '.' + self.file_name.rsplit('.', 1)[1].lower()
        return None
    
    @property
    def is_image(self) -> bool:
        """Check if the attachment is an image file"""
        image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.svg', '.webp'}
        ext = self.file_extension
        return ext and ext.lower() in image_extensions
    
    @property
    def is_document(self) -> bool:
        """Check if the attachment is a document file"""
        doc_extensions = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.txt', '.rtf'}
        ext = self.file_extension
        return ext and ext.lower() in doc_extensions
    
    @property
    def size_mb(self) -> float:
        """Get file size in megabytes"""
        if self.file_size:
            return round(self.file_size / (1024 * 1024), 2)
        return 0.0
    
    # ========== Methods ==========
    def to_dict(self) -> dict:
        """Convert entity to dictionary for serialization"""
        return {
            'id': str(self.id) if self.id else None,
            'proposal_id': str(self.proposal_id) if self.proposal_id else None,
            'file_name': self.file_name,
            'file_path': self.file_path,
            'file_type': self.file_type.value if self.file_type else None,
            'file_size': self.file_size,
            'size_mb': self.size_mb,
            'mime_type': self.mime_type,
            'file_extension': self.file_extension,  # Derived property
            'description': self.description,
            'version': self.version,
            'is_primary': self.is_primary,
            'uploaded_by': str(self.uploaded_by) if self.uploaded_by else None,
            'uploaded_at': self.uploaded_at.isoformat() if self.uploaded_at else None,
            'storage_provider': self.storage_provider,
            'file_url': self.file_url,
            'is_valid': self.is_valid,
            'is_image': self.is_image,
            'is_document': self.is_document,
            'is_confidential': self.is_confidential,
            'scan_status': self.scan_status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
    
    def __repr__(self):
        return f"<CapExProposalAttachment(file_name={self.file_name}, type={self.file_type}, proposal_id={self.proposal_id})>"