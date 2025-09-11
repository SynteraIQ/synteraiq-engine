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
from fastapi.responses import FileResponse, Response
import json
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

from api_gateway.dependencies.auth import get_current_user
from api_gateway.dependencies.workspace import get_current_workspace
from core_platform.db.async_session import get_async_session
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


@router.post("/upload-init", response_model=Dict[str, Any])
@limiter.limit("5 per minute")  # Limit upload requests
async def upload_document(
    request: Request,
    # Frontend sends data as JSON string in 'data' field
    data: Optional[str] = Form(default=None),
    # File upload - frontend sends as 'file'
    file: UploadFile = File(...),
    # Authorization and dependencies
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session = Depends(get_async_session)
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

        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id
        )
        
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
        
        # Use KnowledgeIQ to upload document
        result = await knowledge_iq.upload_document(
            file=file,
            metadata=document_metadata,
            file_content=file_content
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
                "doc_id": result.data.get("doc_id"),
                "filename": file.filename,
                "file_url": result.data.get("file_url"),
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


@router.post("/{doc_id}/ingest", response_model=DocumentIngestResponse)
@limiter.limit("5 per minute")  # Limit ingest requests
async def start_document_ingestion(
    request: Request,
    doc_id: UUID,
    request_data: DocumentIngestRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session = Depends(get_async_session)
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
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id
        )
        
        # Start ingestion using KnowledgeIQ
        result = await knowledge_iq.start_ingestion(
            doc_id=doc_id,
            force_reprocess=request_data.force_reprocess or False
        )
        
        if result.success:
            # Extract status from the ingestion result
            ingestion_data = result.data
            return DocumentIngestResponse(
                doc_id=doc_id,
                status=ingestion_data.get("status", "completed"),
                workflow_id=ingestion_data.get("workflow_id", f"workflow_{doc_id}")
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

@router.get("/{doc_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session = Depends(get_async_session)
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
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id="unknown",  # No request object available
            workspace_id=current_workspace.id
        )
        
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


@router.get("/public/{doc_id}")
async def get_document_public(
    doc_id: UUID,
    session = Depends(get_async_session)
):
    """
    Temporary public endpoint for testing - bypasses all auth
    """
    try:
        # Create KnowledgeIQ service with test user credentials
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=UUID("098f30b0-8a90-4d6a-9385-da8837cd9138"),  # test user
            request_id="unknown",
            workspace_id=UUID("a4e992f6-6978-48f1-8b33-1edf38fbd948")  # test workspace
        )
        
        # Get full document information
        result = await knowledge_iq.get_document(doc_id=doc_id)
        
        if result.success:
            return result.data
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=result.message
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get document: {str(e)}"
        )

@router.get("/{doc_id}", response_model=DocumentResponse)
async def get_document(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    session = Depends(get_async_session)
) -> DocumentResponse:
    """
    Get document information.
    
    Returns complete document metadata and attributes.
    """
    logger.info(f"GET document endpoint called for doc_id: {doc_id}")
    logger.info(f"Current user: {current_user.id if current_user else 'None'}")
    logger.info(f"User workspace: {current_user.workspace_id if current_user else 'None'}")
    
    try:
        # Create KnowledgeIQ service - use workspace_id from current_user
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id="unknown",  # No request object available
            workspace_id=current_user.workspace_id  # Get from user instead of workspace dependency
        )
        
        # Get full document information
        result = await knowledge_iq.get_document(doc_id=doc_id)
        
        if result.success:
            doc_data = result.data
            return DocumentResponse(
                id=doc_data["id"],
                workspace_id=doc_data["workspace_id"],
                type=doc_data["type"],
                status=doc_data["status"],
                title=doc_data["title"],
                summary=doc_data.get("summary", ""),
                source=doc_data["source"],
                source_uri=doc_data.get("source_uri"),
                file_hash=doc_data.get("file_hash"),
                owner_id=doc_data["owner_id"],
                visibility=doc_data["visibility"],
                version=doc_data["version"],
                revision_no=doc_data.get("revision_no"),
                effective_date=doc_data.get("effective_date"),
                tags=doc_data.get("tags", []),
                attributes=doc_data.get("attributes", {}),
                published_at=doc_data.get("published_at"),
                created_at=doc_data["created_at"],
                updated_at=doc_data["updated_at"]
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
    current_workspace: Workspace = Depends(get_current_workspace),
    session = Depends(get_async_session)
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
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id="unknown",  # No request object available
            workspace_id=current_workspace.id
        )
        
        # List documents using KnowledgeIQ
        result = await knowledge_iq.list_documents(
            page=page,
            limit=page_size,
            status_filter=status_filter,
            tags_filter=None  # TODO: Add tags filter support
        )
        
        if result.success:
            # Calculate has_next based on total pages
            total_pages = result.data.get("total_pages", 1)
            has_next = page < total_pages
            
            return DocumentListResponse(
                documents=result.data.get("documents", []),
                total_count=result.data.get("total_count", 0),
                page=result.data.get("page", page),
                page_size=result.data.get("limit", page_size),  # Map 'limit' to 'page_size'
                has_next=has_next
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


@router.get("/public/{doc_id}/file")
@router.head("/public/{doc_id}/file")
async def serve_document_file_public(
    doc_id: UUID,
    format: Optional[str] = None,  # Add format parameter (pdf, original)
    session = Depends(get_async_session)
):
    """
    Temporary public endpoint for serving files - bypasses all auth.
    
    Args:
        doc_id: Document ID
        format: Optional format conversion ('pdf' to convert to PDF, None for original)
        
    Features:
        - format=pdf: Converts Word docs to PDF with caching
        - Caches converted PDFs to avoid repeated conversion
        - Falls back to original file if conversion fails
        
    Examples:
        - /api/v1/knowledge/documents/public/{doc_id}/file - Original file
        - /api/v1/knowledge/documents/public/{doc_id}/file?format=pdf - PDF conversion
    """
    from fastapi.responses import FileResponse
    import subprocess
    import tempfile
    from pathlib import Path
    
    try:
        # Create KnowledgeIQ service with test user credentials
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=UUID("098f30b0-8a90-4d6a-9385-da8837cd9138"),  # test user
            request_id="unknown",
            workspace_id=UUID("a4e992f6-6978-48f1-8b33-1edf38fbd948")  # test workspace
        )
        
        # Get document file using KnowledgeIQ
        result = await knowledge_iq.get_document_file(doc_id=doc_id)
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=result.message
            )
        
        file_path = result.data.get("file_path")
        file_type = result.data.get("file_type", "").lower()
        original_filename = result.data.get("filename", f"document_{doc_id}")
        
        if not file_path or not Path(file_path).exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document file not found"
            )
        
        # Handle format parameter
        if format == "pdf":
            # Check if original is already PDF
            if file_type == "pdf" or file_path.endswith(".pdf"):
                return FileResponse(
                    path=file_path,
                    media_type="application/pdf",
                    filename=f"{Path(original_filename).stem}.pdf"
                )
            
            # Check cache for converted PDF
            import os
            import hashlib
            cache_dir = "./cache/pdf_conversions"
            os.makedirs(cache_dir, exist_ok=True)
            
            # Create cache key from file path and modification time
            file_stat = os.stat(file_path)
            cache_key = f"{doc_id}_{file_stat.st_mtime}".encode()
            cache_hash = hashlib.md5(cache_key).hexdigest()
            cached_pdf_path = os.path.join(cache_dir, f"{cache_hash}.pdf")
            
            # Return cached PDF if it exists
            if os.path.exists(cached_pdf_path):
                return FileResponse(
                    path=cached_pdf_path,
                    media_type="application/pdf",
                    filename=f"{Path(original_filename).stem}.pdf"
                )
            
            # Convert document to PDF
            if file_type in ["docx", "doc"] or file_path.endswith((".docx", ".doc")):
                # Convert Word document to PDF using LibreOffice
                import subprocess
                import tempfile
                
                try:
                    # Create temporary directory for conversion
                    with tempfile.TemporaryDirectory() as temp_dir:
                        temp_output = os.path.join(temp_dir, "output.pdf")
                        
                        # Use LibreOffice to convert
                        cmd = [
                            "soffice", 
                            "--headless", 
                            "--convert-to", "pdf", 
                            "--outdir", temp_dir,
                            file_path
                        ]
                        
                        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                        
                        if result.returncode == 0:
                            # Find the converted PDF (LibreOffice names it based on input file)
                            input_stem = Path(file_path).stem
                            converted_pdf = os.path.join(temp_dir, f"{input_stem}.pdf")
                            
                            if os.path.exists(converted_pdf):
                                # Copy to cache
                                import shutil
                                shutil.copy2(converted_pdf, cached_pdf_path)
                                
                                return FileResponse(
                                    path=cached_pdf_path,
                                    media_type="application/pdf",
                                    filename=f"{Path(original_filename).stem}.pdf"
                                )
                        
                        # If conversion failed, fall back to original file
                        logger.warning(f"PDF conversion failed for {file_path}: {result.stderr}")
                        
                except subprocess.TimeoutExpired:
                    logger.error(f"PDF conversion timeout for {file_path}")
                except Exception as e:
                    logger.error(f"PDF conversion error for {file_path}: {e}")
        
        # Serve original file
        import mimetypes
        content_type, _ = mimetypes.guess_type(file_path)
        return FileResponse(
            path=file_path,
            media_type=content_type or "application/octet-stream",
            filename=original_filename
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to serve document file: {str(e)}"
        )


@router.post("/public/{doc_id}/ingest", response_model=DocumentIngestResponse)
async def start_document_ingestion_public(
    doc_id: UUID,
    request_data: DocumentIngestRequest,
    session = Depends(get_async_session)
) -> DocumentIngestResponse:
    """
    Public endpoint to ingest document - bypasses auth for testing.
    
    Triggers the IngestIQ workflow: parse → chunk → embed → index.
    This will create chunks and embeddings for Q&A functionality.
    """
    try:
        # Create KnowledgeIQ service with test user/workspace
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=UUID("098f30b0-8a90-4d6a-9385-da8837cd9138"),  # test user
            request_id="unknown",
            workspace_id=UUID("a4e992f6-6978-48f1-8b33-1edf38fbd948")  # test workspace
        )
        
        # Start ingestion using KnowledgeIQ
        result = await knowledge_iq.start_ingestion(
            doc_id=doc_id,
            force_reprocess=request_data.force_reprocess or False
        )
        
        if result.success:
            ingestion_data = result.data
            return DocumentIngestResponse(
                doc_id=ingestion_data["doc_id"],
                status=ingestion_data["status"],
                workflow_id=ingestion_data.get("workflow_id")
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
            detail=f"Failed to start ingestion: {str(e)}"
        )

@router.get("/{doc_id}/file")
async def serve_document_file(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session = Depends(get_async_session)
):
    """
    Serve document file as PDF.
    
    **Frontend Integration Guide:**
    
    **Purpose:** Returns the document file as a PDF for viewing/downloading.
    
    **Required Data:**
    - `doc_id`: UUID of the document
    
    **Response:**
    - Binary PDF file stream
    - Content-Type: application/pdf
    - For non-PDF files: Automatically converts to PDF before serving
    
    **Frontend Flow:**
    1. Use this endpoint URL directly in iframe or embed tags
    2. Or fetch and display in PDF viewer component
    3. Can be used for download links
    
    **Example Usage:**
    ```html
    <iframe src="/api/v1/knowledge/documents/{doc_id}/file" />
    ```
    
    **Authentication:** Required (JWT token)
    **Permissions:** User must have access to the document
    """
    try:
        from fastapi.responses import FileResponse
        import subprocess
        import tempfile
        from pathlib import Path
        
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id="unknown",
            workspace_id=current_workspace.id
        )
        
        # Get document file using KnowledgeIQ
        result = await knowledge_iq.get_document_file(doc_id=doc_id)
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND if "not found" in result.message.lower() else status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        file_path = result.data.get("file_path")
        file_type = result.data.get("file_type", "").lower()
        original_filename = result.data.get("filename", f"document_{doc_id}")
        
        if not file_path or not Path(file_path).exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document file not found"
            )
        
        # If it's already a PDF, serve directly
        if file_type == "pdf" or file_path.endswith(".pdf"):
            return FileResponse(
                path=file_path,
                media_type="application/pdf",
                filename=f"{original_filename}.pdf" if not original_filename.endswith(".pdf") else original_filename
            )
        
        # For Word documents, convert to PDF
        if file_type in ["docx", "doc"] or file_path.endswith((".docx", ".doc")):
            # Create temp directory for conversion
            with tempfile.TemporaryDirectory() as temp_dir:
                output_pdf = Path(temp_dir) / f"{doc_id}.pdf"
                
                # Try using LibreOffice for conversion
                try:
                    subprocess.run(
                        [
                            "soffice", "--headless", "--invisible", "--nodefault", "--nolockcheck",
                            "--nologo", "--norestore", "--convert-to", "pdf",
                            "--outdir", temp_dir, file_path
                        ],
                        check=True,
                        capture_output=True,
                        timeout=30
                    )
                    
                    # Find the generated PDF file
                    pdf_files = list(Path(temp_dir).glob("*.pdf"))
                    if pdf_files:
                        output_pdf = pdf_files[0]
                    
                    if output_pdf.exists():
                        # Read the PDF content
                        with open(output_pdf, "rb") as f:
                            pdf_content = f.read()
                        
                        # Return as response with proper headers
                        from fastapi.responses import Response
                        return Response(
                            content=pdf_content,
                            media_type="application/pdf",
                            headers={
                                "Content-Disposition": f'inline; filename="{original_filename}.pdf"'
                            }
                        )
                except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError) as e:
                    logger.warning(f"LibreOffice conversion failed: {e}, serving original file")
                    # Fall back to serving the original file
                    return FileResponse(
                        path=file_path,
                        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        filename=original_filename
                    )
        
        # For text files, serve as-is
        if file_type in ["txt", "text", "md", "markdown"] or file_path.endswith((".txt", ".md")):
            return FileResponse(
                path=file_path,
                media_type="text/plain",
                filename=original_filename
            )
        
        # For other file types, serve with appropriate content type
        import mimetypes
        content_type, _ = mimetypes.guess_type(file_path)
        return FileResponse(
            path=file_path,
            media_type=content_type or "application/octet-stream",
            filename=original_filename
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to serve document file: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to serve document file: {str(e)}"
        )


@router.delete("/{doc_id}")
@limiter.limit("20 per minute")  # Limit delete requests
async def delete_document(
    request: Request,
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session = Depends(get_async_session)
) -> dict:
    """
    Delete document (soft delete).
    
    Marks document as deleted but preserves data for audit.
    """
    try:
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id
        )
        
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
