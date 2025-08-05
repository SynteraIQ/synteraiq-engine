import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    ARRAY,
    DECIMAL,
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


class AgentType(enum.Enum):
    """Agent type enumeration"""

    DATA_PROCESSOR = "data_processor"
    VALIDATOR = "validator"
    ENRICHER = "enricher"


class UploadProcessingResult(TenantScopedWithMetadata):
    """Upload processing results - stores overall processing summary"""

    __tablename__ = "upload_processing_results"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Reference to file upload
    upload_id = Column(
        UUID(as_uuid=True), ForeignKey("file_uploads.id"), nullable=False, index=True
    )  # Processing context
    session_id = Column(String(255), nullable=False, index=True)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )  # Overall results
    overall_success = Column(Boolean, nullable=False, default=False)
    overall_quality_score = Column(
        DECIMAL(3, 2), nullable=False, default=0.0
    )  # 0.00 to 1.00
    total_processing_time = Column(
        DECIMAL(10, 3), nullable=False, default=0.0
    )  # Seconds with milliseconds
    projects_created = Column(
        Integer, nullable=False, default=0
    )  # Summary data for quick access
    summary_insights = Column(JSON, nullable=True)  # Lightweight summary
    recommendations = Column(ARRAY(String), nullable=True)  # Array of recommendations
    quality_issues = Column(
        ARRAY(String), nullable=True
    )  # Array of quality issues  # Timestamps
    processing_started_at = Column(DateTime, nullable=True)
    processing_completed_at = Column(DateTime, nullable=True)  # Relationships
    upload = relationship(
        "FileUpload", foreign_keys="[UploadProcessingResult.upload_id]"
    )
    user = relationship("User", foreign_keys="[UploadProcessingResult.user_id]")
    agent_results = relationship(
        "AgentResult", back_populates="processing_result", cascade="all, delete-orphan"
    )  # Constraints
    __table_args__ = (
        Index("idx_upload_processing_results_session_id", "session_id"),
        Index("idx_upload_processing_results_user_id", "user_id"),
        Index("idx_upload_processing_results_success", "overall_success"),
        Index("idx_upload_processing_results_quality", "overall_quality_score"),
        Index("idx_upload_processing_results_created_at", "created_at"),
        {"extend_existing": True},
    )


class AgentResult(TenantScopedWithMetadata):
    """Individual agent processing results"""

    __tablename__ = "agent_results"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Reference to processing result
    processing_result_id = Column(
        UUID(as_uuid=True),
        ForeignKey("upload_processing_results.id"),
        nullable=False,
        index=True,
    )  # Agent information
    agent_name = Column(Enum(AgentType), nullable=False, index=True)
    agent_display_name = Column(
        String(100), nullable=False
    )  # Human-readable name  # Processing results
    success = Column(Boolean, nullable=False, default=False)
    processing_time = Column(
        DECIMAL(10, 3), nullable=False, default=0.0
    )  # Seconds with milliseconds
    quality_score = Column(
        DECIMAL(3, 2), nullable=False, default=0.0
    )  # 0.00 to 1.00  # Detailed insights and data
    insights = Column(JSON, nullable=True)  # Detailed processing insights
    errors = Column(ARRAY(String), nullable=True)  # Array of error messages
    warnings = Column(
        ARRAY(String), nullable=True
    )  # Array of warning messages  # Additional metadata
    data_processed = Column(Integer, nullable=True)  # Number of records processed
    data_modified = Column(
        Integer, nullable=True
    )  # Number of records modified  # Timestamps
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)  # Relationships
    processing_result = relationship(
        "UploadProcessingResult", back_populates="agent_results"
    )  # Constraints
    __table_args__ = (
        Index("idx_agent_results_processing_result_id", "processing_result_id"),
        Index("idx_agent_results_agent_name", "agent_name"),
        Index("idx_agent_results_success", "success"),
        Index("idx_agent_results_quality", "quality_score"),
        Index(
            "idx_agent_results_created_at", "created_at"
        ),  # Ensure one result per agent per processing result
        Index(
            "idx_agent_results_unique",
            "processing_result_id",
            "agent_name",
            unique=True,
        ),
        {"extend_existing": True},
    )


class ProcessingInsight(TenantScopedWithMetadata):
    """Detailed processing insights for analytics"""

    __tablename__ = "processing_insights"
    __table_args__ = {"extend_existing": True}

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Reference to agent result
    agent_result_id = Column(
        UUID(as_uuid=True), ForeignKey("agent_results.id"), nullable=False, index=True
    )  # Insight information
    insight_key = Column(
        String(100), nullable=False
    )  # e.g., 'columns_mapped', 'rows_processed'
    insight_value = Column(Text, nullable=False)  # String representation of value
    insight_type = Column(
        String(50), nullable=False
    )  # 'number', 'boolean', 'string', 'array'
    insight_category = Column(
        String(100), nullable=False
    )  # 'performance', 'quality', 'data', 'validation'  # Timestamps
    created_at = Column(
        DateTime, default=datetime.utcnow, nullable=False
    )  # Relationships
    agent_result = relationship("AgentResult")  # Constraints
    __table_args__ = (
        Index("idx_processing_insights_agent_result_id", "agent_result_id"),
        Index("idx_processing_insights_key", "insight_key"),
        Index("idx_processing_insights_category", "insight_category"),
        Index("idx_processing_insights_created_at", "created_at"),
        {"extend_existing": True},
    )
