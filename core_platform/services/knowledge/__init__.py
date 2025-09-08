"""
KnowledgeIQ Services

Services for document management, search, and review functionality.
Follows existing service layer patterns with BaseService and BaseAuthorizedService.
"""

from .document_service import DocumentService
from .search_service import SearchService
from .review_service import ReviewService
from .ingestion_service import IngestionService
from .processing_service import ProcessingService

__all__ = [
    "DocumentService",
    "SearchService", 
    "ReviewService",
    "IngestionService",
    "ProcessingService",
]
