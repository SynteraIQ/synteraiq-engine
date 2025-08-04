import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from ..core.base import Base, TenantScopedWithMetadata


class UploadStatus(enum.Enum):
    """File upload status enumeration"""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class FileUpload(TenantScopedWithMetadata):
    """File upload model - tracks uploaded files and their metadata"""

    __tablename__ = "file_uploads"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # File Information
    filename = Column(String(255), nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    file_size = Column(Integer, nullable=False)  # Size in bytes
    file_type = Column(String(50), nullable=False)  # File extension
    mime_type = Column(String(100), nullable=True)  # Upload Context
    upload_purpose = Column(
        String(100), nullable=False, index=True
    )  # e.g., "aop_planning", "proposal_attachment"
    module = Column(
        String(100), nullable=False, index=True
    )  # e.g., "capex", "opex", "general"
    reference_id = Column(
        UUID(as_uuid=True), nullable=True
    )  # ID of related entity (AOP plan, proposal, etc.)
    reference_type = Column(String(100), nullable=True)  # Type of related entity
    uploaded_by = Column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )  # ID of user who uploaded the file  # Processing Information
    status = Column(Enum(UploadStatus), nullable=False, default=UploadStatus.PENDING)
    processing_started_at = Column(DateTime, nullable=True)
    processing_completed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)  # Data Analysis
    total_rows = Column(Integer, nullable=True)  # For structured data files
    total_columns = Column(Integer, nullable=True)  # For structured data files
    headers = Column(JSON, nullable=True)  # Column headers for structured data
    validation_errors = Column(
        JSON, nullable=True
    )  # Validation errors found  # Storage Information
    storage_path = Column(String(500), nullable=True)  # Path to stored file
    storage_provider = Column(String(50), nullable=True)  # e.g., "local", "s3", "gcs"
    checksum = Column(
        String(64), nullable=True
    )  # File checksum for integrity  # AI Assistant Tracking
    assistant_id = Column(
        UUID(as_uuid=True), ForeignKey("assistants.id"), nullable=True
    )  # Additional Data
    extra_metadata = Column(
        JSON, nullable=True
    )  # Additional file metadata  # Relationships
    account = relationship("Account", foreign_keys="[FileUpload.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[FileUpload.organization_id]"
    )
    assistant = relationship("Assistant")
    user = relationship("User", foreign_keys="[FileUpload.uploaded_by]")  # Constraints
    __table_args__ = (
        Index("idx_file_uploads_account_id", "account_id"),
        Index("idx_file_uploads_organization_id", "organization_id"),
        Index("idx_file_uploads_assistant_id", "assistant_id"),
        Index("idx_file_uploads_uploaded_by", "uploaded_by"),
        Index("idx_file_uploads_status", "status"),
        Index("idx_file_uploads_purpose", "upload_purpose"),
        Index("idx_file_uploads_module", "module"),
        Index("idx_file_uploads_reference", "reference_type", "reference_id"),
        Index("idx_file_uploads_created_at", "created_at"),
    )
