"""
Knowledge contracts for v1 API.

Unified contracts for all knowledge operations.
"""

from .knowledge_item import (
    # Enums
    KnowledgeItemType,
    KnowledgeItemStatus,
    KnowledgeVisibility,

    # Request contracts
    KnowledgeItemCreateRequest,
    KnowledgeItemUploadRequest,
    KnowledgeItemUpdateRequest,
    KnowledgeItemPublishRequest,
    KnowledgeItemReviewRequest,
    KnowledgeItemSearchRequest,

    # Response contracts
    KnowledgeItemResponse,
    KnowledgeItemListResponse,
    KnowledgeItemUploadResponse,
    KnowledgeItemPublishResponse,
    KnowledgeItemReviewResponse,
    KnowledgeItemDeleteResponse,
    KnowledgeItemStatsResponse,
    KnowledgeItemProcessingResponse,
)

__all__ = [
    # Enums
    "KnowledgeItemType",
    "KnowledgeItemStatus",
    "KnowledgeVisibility",

    # Request contracts
    "KnowledgeItemCreateRequest",
    "KnowledgeItemUploadRequest",
    "KnowledgeItemUpdateRequest",
    "KnowledgeItemPublishRequest",
    "KnowledgeItemReviewRequest",
    "KnowledgeItemSearchRequest",

    # Response contracts
    "KnowledgeItemResponse",
    "KnowledgeItemListResponse",
    "KnowledgeItemUploadResponse",
    "KnowledgeItemPublishResponse",
    "KnowledgeItemReviewResponse",
    "KnowledgeItemDeleteResponse",
    "KnowledgeItemStatsResponse",
    "KnowledgeItemProcessingResponse",
]