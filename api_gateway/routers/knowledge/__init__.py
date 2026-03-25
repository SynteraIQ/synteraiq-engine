"""
KnowledgeIQ Router Module

Phase 1 endpoints for document management, processing, and retrieval:
- Document upload and ingest
- Processing pipeline (parse → chunk → embed)
- Search and query
- SME review and approval
"""

from fastapi import APIRouter
from .document import router as document_router
from .search import router as search_router
from .review import router as review_router
from .qa import router as qa_router
from .analytics import router as analytics_router

# Create main KnowledgeIQ router
knowledge_router = APIRouter(prefix="/knowledge", tags=["KnowledgeIQ"])

# Include sub-routers
knowledge_router.include_router(document_router)  # Document management endpoints
knowledge_router.include_router(search_router)
knowledge_router.include_router(review_router)
knowledge_router.include_router(qa_router)
knowledge_router.include_router(analytics_router)

__all__ = ["knowledge_router"]
