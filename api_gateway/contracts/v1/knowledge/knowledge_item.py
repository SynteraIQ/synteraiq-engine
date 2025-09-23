"""
Knowledge Item contracts for KnowledgeIQ API v1.

Unified contracts for all knowledge operations including:
- Document upload and management
- Knowledge base articles
- FAQs, procedures, policies
"""

from typing import Optional, List, Dict, Any, Literal
from uuid import UUID
from datetime import datetime
from enum import Enum
from pydantic import Field, ConfigDict

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse


# ============================================================================
# ENUMS
# ============================================================================

class KnowledgeItemType(str, Enum):
    """Types of knowledge items"""
    DOCUMENT = "document"
    FAQ = "faq"
    PROCEDURE = "procedure"
    POLICY = "policy"
    ARTICLE = "article"
    TEMPLATE = "template"


class KnowledgeItemStatus(str, Enum):
    """Knowledge item lifecycle status"""
    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class KnowledgeVisibility(str, Enum):
    """Visibility levels for knowledge items"""
    PRIVATE = "private"
    WORKSPACE = "workspace"
    ORGANIZATION = "org"
    PUBLIC = "public"


# ============================================================================
# REQUEST CONTRACTS
# ============================================================================

class KnowledgeItemCreateRequest(BaseRequest):
    """Request to create a new knowledge item"""
    title: str = Field(..., min_length=1, max_length=500)
    type: KnowledgeItemType = Field(default=KnowledgeItemType.DOCUMENT)
    summary: Optional[str] = Field(None, max_length=2000)
    content: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)
    visibility: KnowledgeVisibility = Field(default=KnowledgeVisibility.WORKSPACE)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class KnowledgeItemUploadRequest(BaseRequest):
    """Request to upload a document as knowledge item"""
    title: str = Field(..., min_length=1, max_length=500)
    summary: Optional[str] = Field(None, max_length=2000)
    tags: List[str] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)
    visibility: KnowledgeVisibility = Field(default=KnowledgeVisibility.WORKSPACE)
    auto_process: bool = Field(default=True, description="Automatically process after upload")
    metadata: Dict[str, Any] = Field(default_factory=dict)


class KnowledgeItemUpdateRequest(BaseRequest):
    """Request to update a knowledge item"""
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    summary: Optional[str] = Field(None, max_length=2000)
    content: Optional[str] = None
    tags: Optional[List[str]] = None
    categories: Optional[List[str]] = None
    visibility: Optional[KnowledgeVisibility] = None
    metadata: Optional[Dict[str, Any]] = None


class KnowledgeItemPublishRequest(BaseRequest):
    """Request to publish a knowledge item"""
    message: Optional[str] = Field(None, description="Publication message or notes")
    notify_users: bool = Field(default=False)
    notification_groups: List[str] = Field(default_factory=list)


class KnowledgeItemReviewRequest(BaseRequest):
    """Request to review a knowledge item"""
    decision: Literal["approve", "reject", "request_changes"]
    comments: Optional[str] = Field(None, max_length=5000)
    suggestions: Optional[List[str]] = None


class KnowledgeItemSearchRequest(BaseRequest):
    """Request to search knowledge items"""
    query: str = Field(..., min_length=1)
    types: Optional[List[KnowledgeItemType]] = None
    status: Optional[List[KnowledgeItemStatus]] = None
    tags: Optional[List[str]] = None
    categories: Optional[List[str]] = None
    workspace_id: Optional[UUID] = None
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0)


# ============================================================================
# RESPONSE CONTRACTS
# ============================================================================

class KnowledgeItemResponse(BaseResponse):
    """Response containing a knowledge item"""
    id: UUID
    workspace_id: UUID
    type: KnowledgeItemType
    status: KnowledgeItemStatus
    title: str
    summary: Optional[str]
    content: Optional[str]
    file_url: Optional[str]
    file_size: Optional[int]
    mime_type: Optional[str]

    # Metadata
    tags: List[str]
    categories: List[str]
    visibility: KnowledgeVisibility
    version: int

    # Relationships
    owner_id: UUID
    owner_name: str
    reviewer_id: Optional[UUID]
    reviewer_name: Optional[str]

    # Timestamps
    created_at: datetime
    updated_at: datetime
    published_at: Optional[datetime]
    reviewed_at: Optional[datetime]

    # Stats
    view_count: int = 0
    like_count: int = 0
    share_count: int = 0

    # Processing status
    is_processed: bool = False
    processing_status: Optional[str]
    chunk_count: Optional[int]

    model_config = ConfigDict(from_attributes=True)


class KnowledgeItemListResponse(BaseResponse):
    """Response containing a list of knowledge items"""
    items: List[KnowledgeItemResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class KnowledgeItemUploadResponse(BaseResponse):
    """Response after uploading a knowledge item"""
    id: UUID
    title: str
    status: KnowledgeItemStatus
    file_url: str
    file_size: int
    mime_type: str
    processing_started: bool
    message: str


class KnowledgeItemPublishResponse(BaseResponse):
    """Response after publishing a knowledge item"""
    id: UUID
    status: KnowledgeItemStatus
    published_at: datetime
    visibility: KnowledgeVisibility
    notified_users: int
    message: str


class KnowledgeItemReviewResponse(BaseResponse):
    """Response after reviewing a knowledge item"""
    id: UUID
    status: KnowledgeItemStatus
    decision: str
    reviewed_at: datetime
    reviewer_id: UUID
    message: str


class KnowledgeItemDeleteResponse(BaseResponse):
    """Response after deleting a knowledge item"""
    id: UUID
    deleted: bool
    message: str


class KnowledgeItemStatsResponse(BaseResponse):
    """Response containing knowledge item statistics"""
    total_items: int
    by_type: Dict[str, int]
    by_status: Dict[str, int]
    by_visibility: Dict[str, int]
    total_views: int
    total_likes: int
    total_shares: int
    most_viewed: List[Dict[str, Any]]
    most_liked: List[Dict[str, Any]]
    recent_uploads: List[Dict[str, Any]]
    pending_review: int


class KnowledgeItemProcessingResponse(BaseResponse):
    """Response containing processing status"""
    id: UUID
    status: KnowledgeItemStatus
    processing_status: str
    processing_progress: int
    chunks_created: int
    embeddings_created: int
    errors: List[str]
    estimated_completion: Optional[datetime]