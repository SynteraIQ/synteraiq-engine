"""
AOP Upload History Entity

Tracks upload history and validation errors for AOP project imports.
"""

from sqlalchemy import Column, String, Integer, Text, ForeignKey, DECIMAL
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import StandardEntityMixin


class AOPUploadHistory(BaseEntity, StandardEntityMixin):
    """
    Track AOP upload history with error summary.
    
    Provides audit trail of all AOP uploads including success/failure status,
    counts of projects affected, and validation errors encountered.
    """
    __tablename__ = "aop_upload_history"
    
    # Upload metadata
    filename = Column(String(255), nullable=False)
    file_size = Column(Integer, nullable=True)  # Size in bytes
    file_type = Column(String(50), nullable=True)  # xlsx, xls, csv
    
    # Version tracking
    version = Column(Integer, nullable=False)
    version_note = Column(Text, nullable=True)
    
    # Upload results
    status = Column(String(50), nullable=False, default='pending')  # pending, success, partial, failed
    projects_created = Column(Integer, default=0, nullable=False)
    projects_updated = Column(Integer, default=0, nullable=False)
    projects_skipped = Column(Integer, default=0, nullable=False)
    total_rows = Column(Integer, nullable=False)
    
    # Error tracking
    error_count = Column(Integer, default=0, nullable=False)
    errors = Column(JSONB, nullable=True)  # List of error messages
    warnings = Column(JSONB, nullable=True)  # List of warning messages
    
    # Processing metrics
    processing_time_ms = Column(Integer, nullable=True)  # Time in milliseconds
    
    # User who performed the upload
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    # Additional metadata
    metadata_json = Column(JSONB, nullable=True)  # Any additional info
    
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
        return self.status == 'success'
    
    @property
    def has_errors(self) -> bool:
        """Check if upload has any errors."""
        return self.error_count > 0