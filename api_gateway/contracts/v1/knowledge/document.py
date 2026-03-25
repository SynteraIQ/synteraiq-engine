"""
Document management contracts for KnowledgeIQ.
"""

from typing import Optional, Dict, Any, List
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field, validator


class DocumentUploadInitRequest(BaseModel):
    """Request to initialize document upload."""
    filename: str = Field(..., description="Original filename")
    content_type: str = Field(..., description="MIME type of the file")
    size_bytes: int = Field(..., gt=0, description="File size in bytes")
    title: Optional[str] = Field(None, description="Document title (optional)")
    tags: Optional[List[str]] = Field(default_factory=list, description="Tags for categorization")
    attributes: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Document-specific attributes")

    @validator('size_bytes')
    def validate_file_size(cls, v):
        """Validate file size limits."""
        MAX_SIZE = 50 * 1024 * 1024  # 50MB
        if v > MAX_SIZE:
            raise ValueError(f"File size exceeds maximum limit of {MAX_SIZE} bytes")
        return v

    @validator('content_type')
    def validate_content_type(cls, v):
        """Validate allowed content types for Phase 1."""
        ALLOWED_TYPES = {
            'application/pdf',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',  # .docx
            'application/msword',  # .doc
            'text/plain',
            'text/csv'
        }
        if v not in ALLOWED_TYPES:
            raise ValueError(f"Content type {v} not supported. Allowed: {', '.join(ALLOWED_TYPES)}")
        return v


class DocumentUploadInitResponse(BaseModel):
    """Response for document upload initialization."""
    doc_id: UUID = Field(..., description="Document ID")
    upload_url: str = Field(..., description="Presigned URL for file upload")
    expires_at: datetime = Field(..., description="Upload URL expiration time")


class DocumentIngestRequest(BaseModel):
    """Request to start document ingestion process."""
    force_reprocess: bool = Field(False, description="Force reprocessing even if already processed")


class DocumentIngestResponse(BaseModel):
    """Response for document ingestion start."""
    doc_id: UUID = Field(..., description="Document ID")
    status: str = Field(..., description="Current processing status")
    workflow_id: Optional[str] = Field(None, description="Temporal workflow ID for tracking")


class DocumentProcessRequest(BaseModel):
    """Request to process document (parse → chunk → embed)."""
    chunking_strategy: Optional[str] = Field("semantic", description="Chunking strategy to use")
    embedding_model: Optional[str] = Field("text-embedding-ada-002", description="Embedding model to use")
    force_reprocess: bool = Field(False, description="Force reprocessing")


class DocumentProcessResponse(BaseModel):
    """Response for document processing."""
    doc_id: UUID = Field(..., description="Document ID")
    status: str = Field(..., description="Processing status")
    chunks_created: Optional[int] = Field(None, description="Number of chunks created")
    embeddings_created: Optional[int] = Field(None, description="Number of embeddings created")
    processing_time_ms: Optional[int] = Field(None, description="Processing time in milliseconds")


class DocumentStatusResponse(BaseModel):
    """Document processing status."""
    doc_id: UUID = Field(..., description="Document ID")
    status: str = Field(..., description="Current status")
    progress_percentage: Optional[int] = Field(None, ge=0, le=100, description="Processing progress")
    current_step: Optional[str] = Field(None, description="Current processing step")
    error_message: Optional[str] = Field(None, description="Error message if failed")
    chunks_count: Optional[int] = Field(None, description="Number of chunks created")
    last_updated: datetime = Field(..., description="Last status update")


class DocumentResponse(BaseModel):
    """Document information response."""
    id: UUID = Field(..., description="Document ID")
    workspace_id: Optional[UUID] = Field(None, description="Workspace ID (null for account-level knowledge)")
    department_id: Optional[UUID] = Field(None, description="Department ID")
    department_name: Optional[str] = Field(None, description="Department name")
    type: str = Field(..., description="Document type")
    status: str = Field(..., description="Current status")
    title: str = Field(..., description="Document title")
    summary: Optional[str] = Field(None, description="Document summary")
    source: str = Field(..., description="Source type")
    source_uri: Optional[str] = Field(None, description="Source URI")
    file_hash: Optional[str] = Field(None, description="File hash")
    owner_id: UUID = Field(..., description="Owner ID")
    visibility: str = Field(..., description="Visibility level")
    version: int = Field(..., description="Version number")
    revision_no: Optional[str] = Field(None, description="Revision number")
    effective_date: Optional[datetime] = Field(None, description="Effective date")
    tags: List[str] = Field(default_factory=list, description="Tags")
    attributes: Dict[str, Any] = Field(default_factory=dict, description="Document attributes")
    published_at: Optional[datetime] = Field(None, description="Published timestamp")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    class Config:
        from_attributes = True


class DocumentListResponse(BaseModel):
    """List of documents response."""
    documents: List[DocumentResponse] = Field(..., description="List of documents")
    total_count: int = Field(..., description="Total number of documents")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Page size")
    total_pages: int = Field(..., description="Total number of pages")
    has_next: bool = Field(..., description="Whether there are more pages")


class DocumentDeleteResponse(BaseModel):
    """Response for document deletion."""
    doc_id: UUID = Field(..., description="Deleted document ID")
    deleted_at: datetime = Field(..., description="Deletion timestamp")
    chunks_deleted: int = Field(..., description="Number of chunks deleted from vector database")
    vector_deleted: bool = Field(..., description="Whether vectors were successfully deleted")
    message: str = Field(..., description="Deletion status message")


class DocumentDeleteAllResponse(BaseModel):
    """Response for bulk document deletion."""
    deleted_count: int = Field(..., description="Number of documents deleted")
    chunks_deleted: int = Field(..., description="Number of chunks deleted from vector database")
    vector_deleted: bool = Field(..., description="Whether vectors were successfully deleted")
    message: str = Field(..., description="Deletion status message")


class GetFAQsResponse(BaseModel):
    """Response for getting FAQs of a document."""
    doc_id: UUID = Field(..., description="Document ID")
    faqs: List[str] = Field(default_factory=list, description="List of FAQs for this document")
    message: str = Field(..., description="Response message")


class UpdateFAQsRequest(BaseModel):
    """Request to update FAQs for a document."""
    faqs: List[str] = Field(..., description="Updated list of FAQs")


class UpdateFAQsResponse(BaseModel):
    """Response for FAQ update."""
    doc_id: UUID = Field(..., description="Document ID")
    faqs: List[str] = Field(..., description="Updated FAQs")
    message: str = Field(..., description="Update status message")


class DeleteFAQRequest(BaseModel):
    """Request to delete a specific FAQ."""
    faq_index: int = Field(..., ge=0, description="Index of the FAQ to delete")


class DeleteFAQResponse(BaseModel):
    """Response for FAQ deletion."""
    doc_id: UUID = Field(..., description="Document ID")
    remaining_faqs: List[str] = Field(..., description="Remaining FAQs after deletion")
    message: str = Field(..., description="Deletion status message")


class GenerateFAQsRequest(BaseModel):
    """Request to generate FAQs for a document."""
    num_faqs: Optional[int] = Field(default=5, ge=1, le=20, description="Number of FAQs to generate (1-20)")


class GenerateFAQsResponse(BaseModel):
    """Response for FAQ generation."""
    doc_id: UUID = Field(..., description="Document ID")
    faqs: List[str] = Field(..., description="Generated FAQs")
    generation_time_ms: float = Field(..., description="Time taken to generate FAQs in milliseconds")
    message: str = Field(..., description="Generation status message")


# Tags CRUD Contracts
class GetTagsResponse(BaseModel):
    """Response for getting document tags."""
    doc_id: UUID = Field(..., description="Document ID")
    tags: List[str] = Field(..., description="List of tags")
    message: str = Field(..., description="Status message")


class AddTagRequest(BaseModel):
    """Request to add a tag to a document."""
    tag: str = Field(..., min_length=1, max_length=100, description="Tag to add (duplicates are automatically prevented)")


class AddTagResponse(BaseModel):
    """Response for adding a tag."""
    doc_id: UUID = Field(..., description="Document ID")
    tag: str = Field(..., description="Added tag")
    tags: List[str] = Field(..., description="Updated list of tags")
    message: str = Field(..., description="Status message")


class RemoveTagResponse(BaseModel):
    """Response for removing a tag."""
    doc_id: UUID = Field(..., description="Document ID")
    tag: str = Field(..., description="Removed tag")
    remaining_tags: List[str] = Field(..., description="Updated list of tags")
    message: str = Field(..., description="Status message")


class UpdateTagsRequest(BaseModel):
    """Request to update all tags for a document."""
    tags: List[str] = Field(..., description="New list of tags (duplicates are automatically removed)")


class UpdateTagsResponse(BaseModel):
    """Response for updating all tags."""
    doc_id: UUID = Field(..., description="Document ID")
    tags: List[str] = Field(..., description="Updated list of tags")
    message: str = Field(..., description="Status message")


# Topics CRUD Contracts
class GetTopicsResponse(BaseModel):
    """Response for getting document topics."""
    doc_id: UUID = Field(..., description="Document ID")
    topics: List[str] = Field(..., description="List of topics")
    message: str = Field(..., description="Status message")


class AddTopicRequest(BaseModel):
    """Request to add a topic to a document."""
    topic: str = Field(..., min_length=1, max_length=100, description="Topic to add (duplicates are automatically prevented)")


class AddTopicResponse(BaseModel):
    """Response for adding a topic."""
    doc_id: UUID = Field(..., description="Document ID")
    topic: str = Field(..., description="Added topic")
    topics: List[str] = Field(..., description="Updated list of topics")
    message: str = Field(..., description="Status message")


class RemoveTopicResponse(BaseModel):
    """Response for removing a topic."""
    doc_id: UUID = Field(..., description="Document ID")
    topic: str = Field(..., description="Removed topic")
    remaining_topics: List[str] = Field(..., description="Updated list of topics")
    message: str = Field(..., description="Status message")


class UpdateTopicsRequest(BaseModel):
    """Request to update all topics for a document."""
    topics: List[str] = Field(..., description="New list of topics (duplicates are automatically removed)")


class UpdateTopicsResponse(BaseModel):
    """Response for updating all topics."""
    doc_id: UUID = Field(..., description="Document ID")
    topics: List[str] = Field(..., description="Updated list of topics")
    message: str = Field(..., description="Status message")


# Global Tags/Topics/FAQs Endpoints
class GlobalTagsRequest(BaseModel):
    """Request to get all tags with optional topic filtering."""
    filter_topics: Optional[List[str]] = Field(None, description="Filter documents by these topics to get their tags")


class GlobalTagsResponse(BaseModel):
    """Response for getting all tags."""
    tags: List[str] = Field(..., description="All unique tags across user's documents")
    total_documents: int = Field(..., description="Total number of documents")
    filtered_documents: int = Field(..., description="Number of documents matching filters")
    message: str = Field(..., description="Status message")


class GlobalTopicsRequest(BaseModel):
    """Request to get all topics with optional tag filtering."""
    filter_tags: Optional[List[str]] = Field(None, description="Filter documents by these tags to get their topics")


class TopicWithDocuments(BaseModel):
    """Topic with associated document IDs."""
    topic: str = Field(..., description="The topic name")
    document_ids: List[UUID] = Field(..., description="List of document IDs that have this topic")


class GlobalTopicsResponse(BaseModel):
    """Response for getting all topics."""
    topics: List[TopicWithDocuments] = Field(..., description="All unique topics across user's documents with their associated document IDs")
    total_documents: int = Field(..., description="Total number of documents")
    filtered_documents: int = Field(..., description="Number of documents matching filters")
    message: str = Field(..., description="Status message")


class GlobalFAQsRequest(BaseModel):
    """Request to get all FAQs with optional filtering."""
    filter_tags: Optional[List[str]] = Field(None, description="Filter documents by these tags")
    filter_topics: Optional[List[str]] = Field(None, description="Filter documents by these topics")


class GlobalFAQsResponse(BaseModel):
    """Response for getting all FAQs."""
    faqs: List[str] = Field(..., description="All unique FAQs across user's documents")
    total_documents: int = Field(..., description="Total number of documents")
    filtered_documents: int = Field(..., description="Number of documents matching filters")
    message: str = Field(..., description="Status message")


class DocumentUpdateRequest(BaseModel):
    """Request to update document metadata."""
    department_id: Optional[UUID] = Field(None, description="Department ID to assign to the document. Set to null to remove department assignment.")
    # Additional fields can be added here for other updatable properties


class DocumentListRequest(BaseModel):
    """Request to list documents with filtering."""
    page: int = Field(1, ge=1, description="Page number")
    page_size: int = Field(20, ge=1, le=100, description="Page size")
    status_filter: Optional[str] = Field(None, description="Filter by status")
    type_filter: Optional[str] = Field(None, description="Filter by type")
    search_query: Optional[str] = Field(None, description="Search in title and summary")
    topics: Optional[List[str]] = Field(None, description="Filter by topics")
    tags: Optional[List[str]] = Field(None, description="Filter by tags")

