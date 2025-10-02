"""
KnowledgeIQ API Contracts

Pydantic models for KnowledgeIQ endpoints.
"""

from .document import (
    DocumentUploadInitRequest, DocumentUploadInitResponse,
    DocumentIngestRequest, DocumentIngestResponse,
    DocumentResponse, DocumentListResponse,
    DocumentProcessRequest, DocumentProcessResponse,
    DocumentStatusResponse
)

from .search import (
    SearchRequest, SearchResponse, SearchResult,
    QueryRequest, QueryResponse, QueryCitation
)

from .review import (
    ReviewSubmitRequest, ReviewSubmitResponse,
    ReviewResponse, ReviewListResponse
)

__all__ = [
    # Document contracts
    "DocumentUploadInitRequest", "DocumentUploadInitResponse",
    "DocumentIngestRequest", "DocumentIngestResponse", 
    "DocumentResponse", "DocumentListResponse",
    "DocumentProcessRequest", "DocumentProcessResponse",
    "DocumentStatusResponse",
    # Search contracts
    "SearchRequest", "SearchResponse", "SearchResult",
    "QueryRequest", "QueryResponse", "QueryCitation",
    # Review contracts
    "ReviewSubmitRequest", "ReviewSubmitResponse",
    "ReviewResponse", "ReviewListResponse",
]
