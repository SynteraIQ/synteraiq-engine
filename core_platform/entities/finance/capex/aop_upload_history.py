"""
AOP Upload History Entity

Tracks upload history and validation errors for AOP project imports.
"""

from sqlalchemy import Column, String, Integer, Text, ForeignKey, DateTime, BigInteger
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import WorkspaceEntityMixin


class AOPUploadHistory(BaseEntity, WorkspaceEntityMixin):
    """
    Track AOP upload history with error summary.
    
    Provides audit trail of all AOP uploads including success/failure status,
    counts of projects affected, and validation errors encountered.
    """
    __tablename__ = "aop_upload_history"
    
    # Upload metadata
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)  
    file_size = Column(BigInteger, nullable=False)  # Size in bytes
    file_type = Column(String(50), nullable=False, default='CSV')  # CSV, XLSX
    
    # Upload results
    status = Column(String(20), nullable=False, default='PROCESSING')  # PROCESSING, SUCCESS, FAILED
    projects_created = Column(Integer, default=0, nullable=False)
    projects_updated = Column(Integer, default=0, nullable=False)
    projects_skipped = Column(Integer, default=0, nullable=False)
    
    # Error tracking
    error_details = Column(JSONB, nullable=False, default=[])  # List of error messages
    processing_notes = Column(Text, nullable=True)  # Processing notes
    
    # User who performed the upload
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    uploaded_at = Column(DateTime(timezone=True), nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    user = relationship("User", foreign_keys=[uploaded_by])
    
    def __repr__(self):
        return f"<AOPUploadHistory(id={self.id}, filename={self.filename}, status={self.status})>"
    
    @property
    def success_rate(self) -> float:
        """Calculate success rate of the upload."""
        total_processed = self.projects_created + self.projects_updated + self.projects_skipped
        if total_processed == 0:
            return 0.0
        successful = self.projects_created + self.projects_updated
        return (successful / total_processed) * 100
    
    @property
    def is_successful(self) -> bool:
        """Check if upload was successful."""
        return self.status == 'SUCCESS'
    
    @property
    def has_errors(self) -> bool:
        """Check if upload has any errors."""
        return bool(self.error_details) if self.error_details else False