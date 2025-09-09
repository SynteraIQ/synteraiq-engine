"""
Document management endpoints for KnowledgeIQ.

Phase 1 endpoints:
- Document upload initialization
- Document ingestion
- Document processing
- Document status and retrieval
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status, Form, File, UploadFile, Request
import json
from datetime import datetime

from api_gateway.dependencies.auth import get_current_user
from api_gateway.dependencies.workspace import get_current_workspace
from api_gateway.contracts.knowledge.document import (
    DocumentUploadInitRequest, DocumentUploadInitResponse,
    DocumentIngestRequest, DocumentIngestResponse,
    DocumentResponse, DocumentListResponse,
    DocumentProcessRequest, DocumentProcessResponse,
    DocumentStatusResponse
)
from api_gateway.middleware.rate_limit import limiter
from core_platform.entities.core.user import User
from core_platform.entities.core.workspace import Workspace
from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ
from core_platform.services.iq_framework.components import StorageFactory

router = APIRouter(prefix="/documents", tags=["KnowledgeIQ Documents"])


@router.post("/upload", response_model=Dict[str, Any])
@limiter.limit("5 per minute")  # Limit upload requests
async def upload_document(
    request: Request,
    # Frontend sends data as JSON string in 'data' field
    data: Optional[str] = Form(default=None),
    # File upload - frontend sends as 'file'
    file: UploadFile = File(...),
    # Authorization and dependencies
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace)
) -> Dict[str, Any]:
    """
    Upload a document with file attachment.
    
    This endpoint accepts multipart/form-data with:
    - 'data' field: JSON string containing document metadata
    - 'file' field: Document file (PDF, Word, text)
    
    Files are automatically stored and processed for ingestion.
    """
    try:
        # Parse request data from JSON data field
        if not data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Missing 'data' field with document information"
            )
        
        try:
            request_data = json.loads(data)
        except json.JSONDecodeError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid JSON in 'data' field: {str(e)}"
            )
        
        # Validate file
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No file provided"
            )
        
        # Read file content
        file_content = await file.read()
        if len(file_content) > 50 * 1024 * 1024:  # 50MB limit
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File {file.filename} exceeds 50MB limit"
            )
        
        # Create storage instance
        storage = StorageFactory.create_storage("filesystem", {
            "base_path": "./public",
            "max_file_size": 50 * 1024 * 1024
        })
        
        if not storage:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to initialize storage"
            )
        
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ()
        
        # Create document metadata
        document_metadata = {
            "title": request_data.get("title", file.filename),
            "filename": file.filename,
            "content_type": file.content_type,
            "size_bytes": len(file_content),
            "workspace_id": str(current_workspace.id),
            "created_by": str(current_user.id),
            "tags": request_data.get("tags", []),
            "attributes": request_data.get("attributes", {})
        }
        
        # Store file
        storage_result = await storage.store_file(
            file_content=file_content,
            filename=file.filename,
            workspace_id=current_workspace.id,
            metadata=document_metadata,
            service_type="knowledge"
        )
        
        if not storage_result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"File storage failed: {storage_result.error}"
            )
        
        # Create KnowledgeItem
        document_data = {
            "workspace_id": current_workspace.id,
            "title": document_metadata["title"],
            "source": "manual_upload",
            "source_uri": storage_result.file_url,
            "file_hash": f"hash_{len(file_content)}",  # Simple hash for now
            "owner_id": current_user.id,
            "visibility": "workspace",
            "tags": document_metadata["tags"],
            "attributes": document_metadata["attributes"]
        }
        
        # Use KnowledgeIQ to upload document
        result = await knowledge_iq.upload_document(
            file=file,
            metadata=document_metadata
        )
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Document creation failed: {result.message}"
            )
        
        # Return success response
        return {
            "success": True,
            "data": {
                "doc_id": result.data.get("item_id"),
                "filename": file.filename,
                "file_url": storage_result.file_url,
                "file_size": len(file_content),
                "status": "uploaded"
            },
            "message": "Document uploaded successfully",
            "timestamp": datetime.now().isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Upload failed: {str(e)}"
        )


@router.post("/upload-init", response_model=DocumentUploadInitResponse)
@limiter.limit("10 per minute")  # Limit upload init requests
async def init_document_upload(
    request: Request,
    request_data: DocumentUploadInitRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace)
) -> DocumentUploadInitResponse:
    """
    Initialize document upload process.
    
    **Frontend Integration Guide:**
    
    **Purpose:** Creates a KnowledgeItem record and returns a presigned S3 URL for secure file upload.
    
    **Required Data:**
    - `filename`: Original filename (e.g., "SOP_AGL_202.pdf")
    - `content_type`: MIME type (e.g., "application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    - `size_bytes`: File size in bytes (max 50MB)
    
    **Optional Data:**
    - `title`: Document title (if not provided, uses filename)
    - `tags`: Array of strings for categorization (e.g., ["AGL", "SOP", "Lighting"])
    - `attributes`: Object with document-specific metadata:
      ```json
      {
        "document_type": "SOP",
        "sop_no": "P&E/AGL/SOP/202",
        "revision_no": "R4",
        "effective_date": "2023-11-01",
        "domain": "AGL",
        "process_kinds": ["preventive", "corrective"],
        "runways": ["09/27", "10/28"],
        "terminals": ["T1", "T2"]
      }
      ```
    
    **Response Data:**
    - `doc_id`: UUID for the created document
    - `upload_url`: Presigned S3 URL for file upload
    - `expires_at`: URL expiration timestamp
    
    **Frontend Flow:**
    1. Call this endpoint with file metadata
    2. Use returned `upload_url` to PUT file to S3
    3. Call `/ingest` endpoint to start processing
    4. Use `doc_id` for all subsequent operations
    
    **Rate Limit:** 10 requests per minute
    **Authentication:** Required (JWT token)
    **Permissions:** User must have document creation rights in workspace
    """
    # TODO: Implement document upload initialization
    # 1. Create KnowledgeItem with status='draft'
    # 2. Generate presigned S3 URL
    # 3. Return upload URL and document ID
    
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Document upload initialization not yet implemented"
    )


@router.post("/{doc_id}/ingest", response_model=DocumentIngestResponse)
@limiter.limit("5 per minute")  # Limit ingest requests
async def start_document_ingestion(
    request: Request,
    doc_id: UUID,
    request_data: DocumentIngestRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace)
) -> DocumentIngestResponse:
    """
    Start document ingestion process.
    
    **Frontend Integration Guide:**
    
    **Purpose:** Triggers the IngestIQ workflow: parse → chunk → embed → index.
    
    **Required Data:**
    - `doc_id`: UUID of the document (from upload-init response)
    
    **Optional Data:**
    - `force_reprocess`: Boolean (default: false) - Force reprocessing even if already processed
    
    **Response Data:**
    - `doc_id`: UUID of the document
    - `status`: Current processing status ("parsing", "chunking", "embedding", "indexing", "ready")
    - `workflow_id`: Temporal workflow ID for tracking (optional)
    
    **Frontend Flow:**
    1. Call after successful file upload to S3
    2. Use returned `workflow_id` for status tracking
    3. Poll `/status` endpoint to monitor progress
    4. Show progress indicators in UI
    
    **Processing Steps:**
    1. **Parsing**: Extract text from PDF/Word documents
    2. **Chunking**: Split text into semantic chunks
    3. **Embedding**: Generate vector embeddings for search
    4. **Indexing**: Add to search index
    
    **Rate Limit:** 5 requests per minute
    **Authentication:** Required (JWT token)
    **Permissions:** User must own the document or have admin rights
    """
    try:
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ()
        
        # Get document from database (simplified - in real implementation, fetch from DB)
        # For now, we'll use the doc_id to construct a file URL
        file_url = f"/storage/knowledge/{current_workspace.id}/{doc_id}/document.pdf"
        
        # Start ingestion using KnowledgeIQ
        result = await knowledge_iq.start_ingestion(
            doc_id=doc_id,
            force_reprocess=request_data.force_reprocess or False
        )
        
        if result.success:
            return DocumentIngestResponse(
                doc_id=doc_id,
                status="processing",
                workflow_id=f"workflow_{doc_id}",  # Mock workflow ID
                message="Document ingestion started successfully"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Ingestion failed: {result.message}"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ingestion failed: {str(e)}"
        )


@router.post("/{doc_id}/process", response_model=DocumentProcessResponse)
@limiter.limit("5 per minute")  # Limit processing requests
async def process_document(
    request: Request,
    doc_id: UUID,
    request_data: DocumentProcessRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace)
) -> DocumentProcessResponse:
    """
    Process document (parse → chunk → embed).
    
    Advanced processing with custom chunking and embedding strategies.
    """
    # TODO: Implement document processing
    # 1. Validate document exists and is in 'parsed' status
    # 2. Apply custom chunking strategy
    # 3. Generate embeddings with specified model
    # 4. Update status to 'chunked'
    # 5. Return processing results
    
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Document processing not yet implemented"
    )


@router.get("/{doc_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace)
) -> DocumentStatusResponse:
    """
    Get document processing status.
    
    **Frontend Integration Guide:**
    
    **Purpose:** Returns current status, progress, and any error messages for document processing.
    
    **Required Data:**
    - `doc_id`: UUID of the document
    
    **Response Data:**
    - `doc_id`: UUID of the document
    - `status`: Current status ("draft", "parsing", "chunking", "embedding", "indexing", "ready", "error")
    - `progress_percentage`: Progress percentage (0-100)
    - `current_step`: Current processing step description
    - `error_message`: Error message if processing failed
    - `chunks_count`: Number of chunks created
    - `last_updated`: Last status update timestamp
    
    **Frontend Flow:**
    1. Poll this endpoint every 2-3 seconds during processing
    2. Show progress bar using `progress_percentage`
    3. Display current step using `current_step`
    4. Handle errors using `error_message`
    5. Stop polling when status is "ready" or "error"
    
    **Status Values:**
    - `draft`: Document uploaded, not yet processed
    - `parsing`: Extracting text from document
    - `chunking`: Splitting text into chunks
    - `embedding`: Generating vector embeddings
    - `indexing`: Adding to search index
    - `ready`: Processing complete, document searchable
    - `error`: Processing failed
    
    **Authentication:** Required (JWT token)
    **Permissions:** User must have access to the document
    """
    try:
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ()
        
        # Get document status using KnowledgeIQ
        result = await knowledge_iq.get_document_status(doc_id=doc_id)
        
        if result.success:
            return DocumentStatusResponse(
                doc_id=doc_id,
                status=result.data["status"],
                chunks_count=result.data["chunks_count"],
                created_at=result.data["created_at"],
                updated_at=result.data["updated_at"]
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND if "not found" in result.message.lower() else status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get document status: {str(e)}"
        )


@router.get("/{doc_id}", response_model=DocumentResponse)
async def get_document(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace)
) -> DocumentResponse:
    """
    Get document information.
    
    Returns complete document metadata and attributes.
    """
    try:
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ()
        
        # Get document status (includes all document info)
        result = await knowledge_iq.get_document_status(doc_id=doc_id)
        
        if result.success:
            return DocumentResponse(
                doc_id=doc_id,
                title=result.data["title"],
                summary="",  # Could be added to status response
                status=result.data["status"],
                tags=result.data["tags"],
                attributes=result.data["attributes"],
                created_at=result.data["created_at"],
                updated_at=result.data["updated_at"]
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND if "not found" in result.message.lower() else status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get document: {str(e)}"
        )


@router.get("/", response_model=DocumentListResponse)
async def list_documents(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Page size"),
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    type_filter: Optional[str] = Query(None, description="Filter by type"),
    search_query: Optional[str] = Query(None, description="Search in title and summary"),
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace)
) -> DocumentListResponse:
    """
    List documents in workspace.
    
    **Frontend Integration Guide:**
    
    **Purpose:** Returns paginated list of documents with optional filtering.
    
    **Query Parameters:**
    - `page`: Page number (default: 1)
    - `page_size`: Items per page (default: 20, max: 100)
    - `status_filter`: Filter by status ("draft", "parsing", "chunking", "embedding", "indexing", "ready", "error")
    - `type_filter`: Filter by type ("document", "faq", "procedure", "asset", "workflow", "image", "video", "policy")
    - `search_query`: Search in title and summary (partial match)
    
    **Response Data:**
    - `documents`: Array of document objects with:
      - `id`: Document UUID
      - `title`: Document title
      - `status`: Current status
      - `type`: Document type
      - `summary`: Document summary
      - `tags`: Array of tags
      - `attributes`: Document-specific attributes
      - `created_at`: Creation timestamp
      - `updated_at`: Last update timestamp
    - `total_count`: Total number of documents
    - `page`: Current page number
    - `page_size`: Page size
    - `has_next`: Whether there are more pages
    
    **Frontend Flow:**
    1. Call with pagination parameters
    2. Display documents in table/list view
    3. Show status badges and tags
    4. Implement pagination controls
    5. Add filtering UI for status and type
    
    **Example Usage:**
    ```
    GET /api/v1/knowledge/documents?page=1&page_size=20&status_filter=ready&search_query=SOP
    ```
    
    **Authentication:** Required (JWT token)
    **Permissions:** User must have access to workspace documents
    """
    try:
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ()
        
        # List documents using KnowledgeIQ
        result = await knowledge_iq.list_documents(
            page=page,
            limit=limit,
            status_filter=status,
            tags_filter=tags
        )
        
        if result.success:
            return DocumentListResponse(
                documents=result.data["documents"],
                total_count=result.data["total_count"],
                page=result.data["page"],
                limit=result.data["limit"],
                total_pages=result.data["total_pages"]
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list documents: {str(e)}"
        )


@router.delete("/{doc_id}")
@limiter.limit("20 per minute")  # Limit delete requests
async def delete_document(
    request: Request,
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace)
) -> dict:
    """
    Delete document (soft delete).
    
    Marks document as deleted but preserves data for audit.
    """
    try:
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ()
        
        # Delete document using KnowledgeIQ
        result = await knowledge_iq.delete_document(doc_id=doc_id)
        
        if result.success:
            return {
                "success": True,
                "message": result.message,
                "deleted_at": result.data["deleted_at"]
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND if "not found" in result.message.lower() else status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document: {str(e)}"
        )
