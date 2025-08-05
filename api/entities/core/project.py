import enum
from sqlalchemy import (
    Column,
    String,
    Text,
    Numeric,
    Date,
    Enum,
    ForeignKey,
    UniqueConstraint,
    JSON,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity
from .mixins import SoftDeleteMixin, TenantScopedMixin


class ProjectType(str, enum.Enum):
    """Type of financial request"""
    CAPEX = "capex"
    OPEX = "opex"


class ProjectStatus(str, enum.Enum):
    """Project lifecycle status"""
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class ProjectPriority(str, enum.Enum):
    """Priority levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Project(BaseEntity, SoftDeleteMixin, TenantScopedMixin):
    """Financial request (CapEx/OpEx)"""
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("workspace_id", "slug", name="uq_project_workspace_slug"),
    )
    
    # Core Identity
    name = Column(String(255), nullable=False, index=True)  # Internal name
    slug = Column(String(100), nullable=False)  # URL-friendly
    display_name = Column(String(255), nullable=False)  # User-provided name
    description = Column(Text, nullable=True)
    
    # Classification
    type = Column(Enum(ProjectType), nullable=False, default=ProjectType.CAPEX)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    priority = Column(Enum(ProjectPriority), default=ProjectPriority.MEDIUM, nullable=False)
    
    # Financial Info (Structured)
    requested_amount = Column(Numeric(15, 2), nullable=False)
    approved_amount = Column(Numeric(15, 2), nullable=True)
    currency = Column(String(10), nullable=False, default="INR")
    
    # Dates
    submission_date = Column(Date, nullable=True)
    approval_date = Column(Date, nullable=True)
    target_completion = Column(Date, nullable=True)
    
    # Status
    status = Column(Enum(ProjectStatus), default=ProjectStatus.DRAFT, nullable=False, index=True)
    
    # Business Data (Flexible)
    financial_details = Column(JSON, default=dict, nullable=False)
    # Example: {
    #   "roi": "24%",
    #   "payback_period": "3 years",
    #   "npv": 5000000,
    #   "irr": "18%"
    # }
    
    justification = Column(Text, nullable=True)
    
    # Flexible Fields
    custom_fields = Column(JSON, default=dict, nullable=False)  # Account-specific fields
    metadata = Column(JSON, default=dict, nullable=False)  # System metadata
    
    # AI Support
    ai_insights = Column(JSON, default=dict, nullable=False)  # AI-generated insights
    
    # Relationships
    workspace = relationship("Workspace", back_populates="projects")