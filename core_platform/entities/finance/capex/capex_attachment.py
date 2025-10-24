"""
CapEx Attachment Entity

Represents file attachments for CapEx proposals.
Supports multiple file types and tracks upload metadata.
"""

import enum
import logging
from sqlalchemy import (
    Column, String, Text, ForeignKey,
    DateTime, Integer, Index
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, validates
from datetime import datetime, timezone

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import WorkspaceEntityMixin
from typing import Any


class AttachmentType(str, enum.Enum):
    """Attachment type enumeration"""
    JUSTIFICATION = "justification"
    QUOTE = "quote"
    SPECIFICATION = "specification"
    APPROVAL_DOCUMENT = "approval_document"
    OTHER = "other"


class CapExAttachment(BaseEntity, WorkspaceEntityMixin):
    """
    CapEx Attachment Entity

    Represents file attachments associated with CapEx proposals.
    Tracks metadata about uploaded files without storing the actual file content.
    Now includes AI processing capabilities for text extraction, embeddings, and summaries.
    """

    __tablename__ = "capex_attachments"
    __table_args__ = (
        Index('ix_capex_attachments_proposal', 'proposal_id'),
        Index('ix_capex_attachments_account', 'account_id'),
        Index('ix_capex_attachments_uploaded_at', 'uploaded_at'),
        Index('ix_capex_attachments_file_path', 'file_path'),
        Index('ix_capex_attachments_checksum', 'checksum'),
        Index('ix_capex_attachments_extracted_text', 'extracted_text', postgresql_using='gin'),
        Index('ix_capex_attachments_vector_embeddings', 'vector_embeddings', postgresql_using='gin'),
    )

    # Link to proposal
    proposal_id = Column(
        UUID(as_uuid=True),
        ForeignKey('capex_proposals.id', ondelete='CASCADE'),
        nullable=False,
        comment="Reference to the CapEx proposal"
    )

    # Playbook reference (inherited from proposal, denormalized for queries)
    playbook_id = Column(
        UUID(as_uuid=True),
        ForeignKey('playbooks.id', ondelete='CASCADE'),
        nullable=False,
        comment="Playbook reference (denormalized from proposal)"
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

    # File path and integrity
    file_path = Column(
        String(1000),
        nullable=True,
        comment="File path in storage system (e.g., /data/attachments/2024/12/uuid/filename.pdf)"
    )

    checksum = Column(
        String(64),
        nullable=True,
        comment="SHA-256 hash for file integrity verification"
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
        DateTime(timezone=True),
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

    # AI Processing Results
    extracted_text = Column(
        Text,
        nullable=True,
        comment="Extracted text content from the document for LLM processing"
    )

    vector_embeddings = Column(
        JSONB,
        nullable=True,
        comment="Vector embeddings for semantic search and similarity matching"
    )

    ai_summary = Column(
        Text,
        nullable=True,
        comment="AI-generated summary of the document content"
    )

    ai_metadata = Column(
        JSONB,
        nullable=True,
        comment="Structured metadata extracted by AI (amounts, dates, entities, etc.)"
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

    @property
    def has_ai_processing(self) -> bool:
        """Check if AI processing has been completed"""
        return bool(self.extracted_text or self.vector_embeddings or self.ai_summary)

    @property
    def ai_processing_status(self) -> str:
        """Get the status of AI processing"""
        if not self.has_ai_processing:
            return "not_processed"
        elif self.extracted_text and self.vector_embeddings and self.ai_summary:
            return "fully_processed"
        elif self.extracted_text and self.vector_embeddings:
            return "partially_processed"
        else:
            return "minimally_processed"

    # ========== Validations ==========
    @validates('file_size')
    def validate_file_size(self, key, value) -> Any:
        """Ensure file size is positive and within limits"""
        if value is not None:
            if value <= 0:
                raise ValueError("File size must be positive")
            # 100MB limit
            if value > 100 * 1024 * 1024:
                raise ValueError("File size exceeds 100MB limit")
        return value

    @validates('attachment_type')
    def validate_attachment_type(self, key, value) -> Any:
        """Validate attachment type"""
        valid_types = [t.value for t in AttachmentType]
        if value and value not in valid_types:
            # Allow custom types but log warning
            logging.warning(f"Non-standard attachment type: {value}")
        return value

    @validates('checksum')
    def validate_checksum(self, key, value) -> Any:
        """Validate checksum format (SHA-256 should be 64 characters)"""
        if value and len(value) != 64:
            raise ValueError("Checksum must be 64 characters (SHA-256)")
        return value

    def __repr__(self) -> Any:
        return f"<CapExAttachment(file_name={self.file_name}, proposal_id={self.proposal_id})>"
