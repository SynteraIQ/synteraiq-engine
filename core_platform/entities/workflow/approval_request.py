"""
Approval Request Entity

Tracks approval requests created during workflow execution.
"""

from datetime import datetime
from typing import Optional, List, TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import String, Text, DateTime, ForeignKey, ARRAY, Integer, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import Base

if TYPE_CHECKING:
    from core_platform.entities.workflow.workflow_run import WorkflowRun
    from core_platform.entities.core.user import User


class ApprovalRequest(Base):
    """
    Approval Request Entity
    
    Represents an approval request created during workflow execution.
    Tracks who needs to approve, the decision, and related metadata.
    """
    
    __tablename__ = "approval_requests"
    __table_args__ = {'extend_existing': True}
    
    # Primary Key
    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        doc="Unique identifier for the approval request"
    )
    
    # Workflow Reference
    workflow_run_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workflow_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Reference to the workflow run"
    )
    
    step_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
        doc="ID of the step that requires approval"
    )
    
    sequence_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        doc="Sequence number in the approval chain (1, 2, 3, ...)"
    )
    
    # Status
    status: Mapped[str] = mapped_column(
        String(50),
        default="pending",
        nullable=False,
        index=True,
        doc="Status: pending, approved, rejected, timeout, cancelled"
    )
    
    priority: Mapped[str] = mapped_column(
        String(50),
        default="normal",
        nullable=False,
        doc="Priority level: low, normal, high, critical"
    )
    
    # Assignment
    assigned_to: Mapped[List[str]] = mapped_column(
        ARRAY(String),
        nullable=False,
        doc="List of user IDs or role slugs assigned to approve"
    )
    
    # Decision
    decided_by: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        doc="User ID who made the decision"
    )
    
    decided_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
        doc="When the decision was made"
    )
    
    decision: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="Decision: approved or rejected"
    )
    
    comment: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Comment or reason for the decision"
    )
    
    # Request Details
    title: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        doc="Title of the approval request"
    )
    
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Detailed description of what needs approval"
    )
    
    # Timeout
    timeout_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
        doc="When this approval request times out"
    )
    
    # Additional metadata (renamed from 'metadata' to avoid SQLAlchemy conflict)
    additional_metadata: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        doc="Additional metadata for the approval request"
    )
    
    # Entity Reference (what's being approved)
    entity_type: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        doc="Type of entity being approved (e.g., proposal)"
    )
    
    entity_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        doc="ID of the entity being approved"
    )
    
    # Submitter (who initiated the workflow)
    submitter_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        doc="User who submitted/initiated the workflow"
    )
    
    # Multi-tenancy
    account_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
        doc="Account ID for multi-tenancy"
    )
    
    workspace_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
        doc="Workspace ID for multi-tenancy"
    )
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text('now()'),
        nullable=False,
        doc="When the approval request was created"
    )
    
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text('now()'),
        nullable=False,
        doc="When the approval request was last updated"
    )
    
    # Relationships
    workflow_run: Mapped["WorkflowRun"] = relationship(
        "WorkflowRun",
        back_populates="approval_requests",
        lazy="selectin"
    )
    
    submitter: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[submitter_id],
        lazy="selectin"
    )
    
    def __repr__(self) -> str:
        return (
            f"<ApprovalRequest(id={self.id}, "
            f"workflow_run_id={self.workflow_run_id}, "
            f"step_id={self.step_id}, "
            f"status={self.status})>"
        )
    
    def is_pending(self) -> bool:
        """Check if approval is still pending."""
        return self.status == "pending"
    
    def is_decided(self) -> bool:
        """Check if approval has been decided."""
        return self.status in ["approved", "rejected"]
    
    def is_timeout(self) -> bool:
        """Check if approval has timed out."""
        if not self.timeout_at:
            return False
        return datetime.utcnow() > self.timeout_at
    
    def can_be_approved_by(self, user_id: UUID) -> bool:
        """
        Check if a user can approve this request.
        
        Args:
            user_id: User ID to check
            
        Returns:
            True if user can approve, False otherwise
        """
        if not self.is_pending():
            return False
        
        user_id_str = str(user_id)
        return user_id_str in self.assigned_to

