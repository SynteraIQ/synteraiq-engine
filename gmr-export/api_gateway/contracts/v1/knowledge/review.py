"""
Review and approval contracts for KnowledgeIQ.
"""

from typing import Optional, Dict, Any, List
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field, validator


class ReviewSubmitRequest(BaseModel):
    """Request to submit a review for a knowledge item."""
    decision: str = Field(..., description="Review decision")
    comments: Optional[str] = Field(None, max_length=2000, description="Review comments")
    scores: Optional[Dict[str, float]] = Field(default_factory=dict, description="Review scores")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional review metadata")

    @validator('decision')
    def validate_decision(cls, v):
        """Validate review decision."""
        valid_decisions = ['approve', 'reject', 'request_changes', 'needs_more_info']
        if v not in valid_decisions:
            raise ValueError(f"Invalid decision. Must be one of: {', '.join(valid_decisions)}")
        return v

    @validator('scores')
    def validate_scores(cls, v):
        """Validate review scores."""
        if v:
            for key, value in v.items():
                if not isinstance(value, (int, float)) or value < 0 or value > 10:
                    raise ValueError(f"Score for '{key}' must be a number between 0 and 10")
        return v


class ReviewSubmitResponse(BaseModel):
    """Response for review submission."""
    review_id: UUID = Field(..., description="Review ID")
    knowledge_item_id: UUID = Field(..., description="Knowledge item ID")
    decision: str = Field(..., description="Review decision")
    status: str = Field(..., description="Review status")
    reviewer_id: UUID = Field(..., description="Reviewer ID")
    submitted_at: datetime = Field(..., description="Submission timestamp")
    knowledge_item_status: Optional[str] = Field(None, description="Updated knowledge item status")


class ReviewResponse(BaseModel):
    """Review information response."""
    id: UUID = Field(..., description="Review ID")
    knowledge_item_id: UUID = Field(..., description="Knowledge item ID")
    reviewer_id: UUID = Field(..., description="Reviewer ID")
    decision: Optional[str] = Field(None, description="Review decision")
    status: str = Field(..., description="Review status")
    scores: Dict[str, float] = Field(default_factory=dict, description="Review scores")
    comments: Optional[str] = Field(None, description="Review comments")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    class Config:
        from_attributes = True


class ReviewListResponse(BaseModel):
    """List of reviews response."""
    reviews: List[ReviewResponse] = Field(..., description="List of reviews")
    total_count: int = Field(..., description="Total number of reviews")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Page size")
    has_next: bool = Field(..., description="Whether there are more pages")


class ReviewStatsResponse(BaseModel):
    """Review statistics response."""
    total_reviews: int = Field(..., description="Total number of reviews")
    pending_reviews: int = Field(..., description="Number of pending reviews")
    approved_reviews: int = Field(..., description="Number of approved reviews")
    rejected_reviews: int = Field(..., description="Number of rejected reviews")
    average_scores: Dict[str, float] = Field(default_factory=dict, description="Average scores by metric")
    review_turnaround_hours: Optional[float] = Field(None, description="Average review turnaround time in hours")

