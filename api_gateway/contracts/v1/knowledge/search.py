"""
Search and query contracts for KnowledgeIQ.
"""

from typing import Optional, Dict, Any, List
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field, validator


class SearchRequest(BaseModel):
    """Search request for knowledge items."""
    query: str = Field(..., min_length=1, max_length=500, description="Search query")
    filters: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Search filters")
    page: int = Field(1, ge=1, description="Page number")
    page_size: int = Field(20, ge=1, le=100, description="Page size")
    sort_by: Optional[str] = Field("relevance", description="Sort field")
    sort_order: Optional[str] = Field("desc", description="Sort order (asc/desc)")
    include_content: bool = Field(False, description="Include content snippets in results")

    @validator('sort_by')
    def validate_sort_by(cls, v):
        """Validate sort field."""
        if v and v not in ['relevance', 'created_at', 'updated_at', 'title', 'status']:
            raise ValueError("Invalid sort field. Must be one of: relevance, created_at, updated_at, title, status")
        return v

    @validator('sort_order')
    def validate_sort_order(cls, v):
        """Validate sort order."""
        if v and v not in ['asc', 'desc']:
            raise ValueError("Sort order must be 'asc' or 'desc'")
        return v


class SearchResult(BaseModel):
    """Individual search result."""
    id: UUID = Field(..., description="Knowledge item ID")
    type: str = Field(..., description="Item type")
    title: str = Field(..., description="Item title")
    summary: Optional[str] = Field(None, description="Item summary")
    status: str = Field(..., description="Item status")
    relevance_score: Optional[float] = Field(None, description="Relevance score")
    content_snippet: Optional[str] = Field(None, description="Content snippet")
    page_numbers: Optional[List[int]] = Field(None, description="Page numbers where content appears")
    tags: List[str] = Field(default_factory=list, description="Tags")
    attributes: Dict[str, Any] = Field(default_factory=dict, description="Item attributes")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class SearchResponse(BaseModel):
    """Search response."""
    results: List[SearchResult] = Field(..., description="Search results")
    total_count: int = Field(..., description="Total number of results")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Page size")
    has_next: bool = Field(..., description="Whether there are more pages")
    query_time_ms: int = Field(..., description="Query execution time in milliseconds")
    suggestions: Optional[List[str]] = Field(None, description="Search suggestions")


class QueryCitation(BaseModel):
    """Citation for a query response."""
    chunk_id: UUID = Field(..., description="Chunk ID")
    knowledge_item_id: UUID = Field(..., description="Knowledge item ID")
    page: Optional[int] = Field(None, description="Page number")
    section: Optional[str] = Field(None, description="Section name")
    text_snippet: str = Field(..., description="Relevant text snippet")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Citation confidence score")
    anchor_start: Optional[int] = Field(None, description="Start position in text")
    anchor_end: Optional[int] = Field(None, description="End position in text")


class QueryRequest(BaseModel):
    """Query request for RAG-based answers."""
    query: str = Field(..., min_length=1, max_length=1000, description="Question or query")
    scope: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Query scope (doc_ids, folders, etc.)")
    max_results: int = Field(5, ge=1, le=20, description="Maximum number of chunks to retrieve")
    include_citations: bool = Field(True, description="Include source citations")
    stream: bool = Field(False, description="Stream response (for real-time answers)")
    context: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional context")

    @validator('query')
    def validate_query(cls, v):
        """Validate query length and content."""
        if len(v.strip()) < 3:
            raise ValueError("Query must be at least 3 characters long")
        return v.strip()


class QueryResponse(BaseModel):
    """Query response with RAG-based answer."""
    query_id: UUID = Field(..., description="Unique query ID")
    answer: str = Field(..., description="Generated answer")
    citations: List[QueryCitation] = Field(default_factory=list, description="Source citations")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Answer confidence score")
    retrieved_chunks: int = Field(..., description="Number of chunks retrieved")
    processing_time_ms: int = Field(..., description="Total processing time in milliseconds")
    token_count: Optional[int] = Field(None, description="Number of tokens used")
    model_used: Optional[str] = Field(None, description="LLM model used for generation")
    created_at: datetime = Field(..., description="Query timestamp")

