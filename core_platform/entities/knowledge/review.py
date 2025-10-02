"""
Review entity for SME approvals and quality control.
"""

import uuid
from typing import Optional, Dict, Any
from sqlalchemy import Column, String, Text, ForeignKey, Index, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import MinimalEntity
from ..enums import ReviewDecision, ReviewStatus


class Review(MinimalEntity):
    """
    Review entity for SME approvals and quality control.
    
    Stores SME outcomes that move knowledge item status to approved/published.
    """
    __tablename__ = "kb_reviews"

    # Reference to knowledge item
    knowledge_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("kb_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Knowledge item being reviewed"
    )
    
    # Reviewer information
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
        comment="User ID of the reviewer (no FK constraint)"
    )
    
    # Review decision and status
    decision: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        index=True,
        comment="Review decision (approve, reject, request_changes, needs_more_info)"
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=ReviewStatus.PENDING.value,
        index=True,
        comment="Current status of the review"
    )
    
    # Review content
    scores: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Review scores (accuracy, completeness, clarity, etc.)"
    )
    comments: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Review comments and feedback"
    )
    
    # Relationships
    knowledge_item = relationship(
        "KnowledgeItem",
        back_populates="reviews"
    )
    
    # Indexes for performance
    __table_args__ = (
        Index("ix_kb_reviews_knowledge_item_status", "knowledge_item_id", "status"),
        Index("ix_kb_reviews_reviewer_status", "reviewer_id", "status"),
        Index("ix_kb_reviews_decision", "decision"),
    )

    def __repr__(self) -> str:
        return f"<Review(id={self.id}, item_id={self.knowledge_item_id}, decision={self.decision})>"

    @property
    def is_approved(self) -> bool:
        """Check if this review resulted in approval."""
        return self.decision == ReviewDecision.APPROVE.value

    @property
    def is_rejected(self) -> bool:
        """Check if this review resulted in rejection."""
        return self.decision == ReviewDecision.REJECT.value

    @property
    def is_completed(self) -> bool:
        """Check if this review is completed."""
        return self.status == ReviewStatus.COMPLETED.value

    def get_score(self, metric: str, default: Any = None) -> Any:
        """Get a specific review score."""
        if self.scores is None:
            return default
        return self.scores.get(metric, default)

    def set_score(self, metric: str, value: Any) -> None:
        """Set a specific review score."""
        if self.scores is None:
            self.scores = {}
        self.scores[metric] = value

    def approve(self, comments: Optional[str] = None) -> None:
        """Approve the knowledge item."""
        self.decision = ReviewDecision.APPROVE.value
        self.status = ReviewStatus.COMPLETED.value
        if comments:
            self.comments = comments

    def reject(self, comments: Optional[str] = None) -> None:
        """Reject the knowledge item."""
        self.decision = ReviewDecision.REJECT.value
        self.status = ReviewStatus.COMPLETED.value
        if comments:
            self.comments = comments

    def request_changes(self, comments: str) -> None:
        """Request changes to the knowledge item."""
        self.decision = ReviewDecision.REQUEST_CHANGES.value
        self.status = ReviewStatus.COMPLETED.value
        self.comments = comments
