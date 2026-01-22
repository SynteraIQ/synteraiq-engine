"""
AOP Upload History Entity

Tracks upload history and validation errors for AOP project imports.
"""

from sqlalchemy import Column, String, Integer, Text, ForeignKey, DateTime, BigInteger
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import WorkspaceEntityMixin, DisplayFormattingMixin
from typing import Any


class AOPUploadHistory(BaseEntity, WorkspaceEntityMixin, DisplayFormattingMixin):
    """
    Track AOP upload history with error summary.

    Provides audit trail of all AOP uploads including success/failure status,
    counts of projects affected, and validation errors encountered.
    """
    __tablename__ = "aop_upload_history"

    # Playbook reference (which playbook's projects are being uploaded)
    playbook_id = Column(
        UUID(as_uuid=True),
        ForeignKey('playbooks.id', ondelete='CASCADE'),
        nullable=False,
        comment="Playbook for which projects are being uploaded"
    )

    # Upload metadata
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_size = Column(BigInteger, nullable=False)  # Size in bytes
    file_type = Column(String(50), nullable=False, default='CSV')  # CSV, XLSX

    # Fiscal year metadata (stored at upload time from playbook)
    fiscal_year = Column(Integer, nullable=True, comment="Fiscal year for this upload (e.g., 2026)")
    fiscal_year_display = Column(String(20), nullable=True, comment="Formatted fiscal year (e.g., 'FY2026')")

    # Upload results
    status = Column(String(20), nullable=False, default='PROCESSING')  # PROCESSING, SUCCESS, PARTIAL, FAILED
    projects_created = Column(Integer, default=0, nullable=False)
    projects_updated = Column(Integer, default=0, nullable=False)
    projects_skipped = Column(Integer, default=0, nullable=False)

    # Additional statistics
    total_rows = Column(Integer, default=0, nullable=False)
    total_successful = Column(Integer, default=0, nullable=False)
    total_failed = Column(Integer, default=0, nullable=False)
    success_rate = Column(Integer, default=0, nullable=False)  # Stored as percentage (0-100)

    # Error tracking
    error_details = Column(JSONB, nullable=False, default=[])  # List of error messages
    error_count = Column(Integer, default=0, nullable=False)  # Total number of errors
    processing_notes = Column(Text, nullable=True)  # Processing notes

    # User-friendly message
    message = Column(Text, nullable=True)  # Pre-formatted status message

    # Processing metadata
    processing_time = Column(Integer, nullable=True)  # Processing time in milliseconds

    # User who performed the upload
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    uploaded_at = Column(DateTime(timezone=True), nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    user = relationship("User", foreign_keys=[uploaded_by])

    def __repr__(self) -> Any:
        return f"<AOPUploadHistory(id={self.id}, filename={self.filename}, status={self.status})>"

    @property
    def calculated_success_rate(self) -> float:
        """Calculate success rate of the upload (for backwards compatibility)."""
        if hasattr(self, 'success_rate') and self.success_rate is not None:
            return float(self.success_rate)
        # Fallback calculation if field not set
        total_processed = self.projects_created + self.projects_updated + self.projects_skipped
        if total_processed == 0:
            return 0.0
        successful = self.projects_created + self.projects_updated
        return (successful / total_processed) * 100

    @property
    def is_successful(self) -> bool:
        """Check if upload was fully successful."""
        return self.status in ['SUCCESS', 'success']

    @property
    def is_partial_success(self) -> bool:
        """Check if upload was partially successful."""
        return self.status in ['PARTIAL', 'partial']

    @property
    def has_errors(self) -> bool:
        """Check if upload has any errors."""
        return self.error_count > 0 if hasattr(self, 'error_count') else bool(self.error_details)
