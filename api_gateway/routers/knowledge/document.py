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

from sqlalchemy.ext.asyncio import AsyncSession
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.workspace import get_current_workspace
from core_platform.db.async_session import get_async_session
from api_gateway.contracts.knowledge.document import (
    DocumentUploadInitRequest, DocumentUploadInitResponse,
    DocumentIngestRequest, DocumentIngestResponse,
    DocumentResponse, DocumentListResponse,
    DocumentProcessRequest, DocumentProcessResponse,
    DocumentStatusResponse, DocumentDeleteResponse, DocumentDeleteAllResponse,
    GetFAQsResponse, UpdateFAQsRequest, UpdateFAQsResponse,
    DeleteFAQRequest, DeleteFAQResponse,
    GenerateFAQsRequest, GenerateFAQsResponse,
    GetTagsResponse, AddTagRequest, AddTagResponse,
    RemoveTagResponse, UpdateTagsRequest, UpdateTagsResponse,
    GetTopicsResponse, AddTopicRequest, AddTopicResponse,
    RemoveTopicResponse, UpdateTopicsRequest, UpdateTopicsResponse,
    GlobalTagsRequest, GlobalTagsResponse,
    GlobalTopicsRequest, GlobalTopicsResponse,
    GlobalFAQsRequest, GlobalFAQsResponse
)
from api_gateway.middleware.rate_limit import limiter
from core_platform.entities.core.user import User
from core_platform.entities.core.workspace import Workspace
from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ
from core_platform.services.iq_framework.components import StorageFactory
from core_platform.services.interfaces.service_protocols import ServiceResultStatus
from pydantic import BaseModel, Field

router = APIRouter(prefix="/documents", tags=["KnowledgeIQ Documents"])


@router.post("/upload-init", response_model=Dict[str, Any])
@limiter.limit("20 per minute")  # Limit upload requests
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
        
        # Convert DOCX to PDF if needed
        original_filename = file.filename
        converted_to_pdf = False
        pdf_filename = None  # Initialize PDF filename variable
        
        # Debug logging for content type
        logger.info(f"File upload debug - filename: {file.filename}, content_type: {file.content_type}")
        
        # Check if file is DOCX based on content_type OR filename extension
        is_docx_file = False
        if file.content_type:
            is_docx_file = ('word' in file.content_type.lower() or 
                           'officedocument.wordprocessingml' in file.content_type or
                           file.content_type == 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        
        # Also check filename extension as fallback
        if not is_docx_file and file.filename:
            is_docx_file = file.filename.lower().endswith(('.docx', '.doc'))
        
        logger.info(f"DOCX detection result: is_docx_file={is_docx_file}")
        
        if is_docx_file:
            try:
                from core_platform.services.iq_framework.utils.document_converter import (
                    is_libreoffice_available, convert_contentblob_doc_to_pdf
                )
                
                # Check if LibreOffice is available
                if is_libreoffice_available():
                    logger.info(f"Converting DOCX file {file.filename} to PDF during upload")
                    
                    # Create a simple object for conversion
                    class TempBlob:
                        def __init__(self, content_data, content_type, filename):
                            self.content_data = content_data
                            self.content_type = content_type
                            self.filename = filename
                    
                    temp_blob = TempBlob(file_content, file.content_type, file.filename)
                    
                    # Convert DOCX to PDF
                    pdf_content, temp_dir = convert_contentblob_doc_to_pdf(temp_blob, file.filename)
                    
                    if pdf_content:
                        # Update file content for PDF
                        file_content = pdf_content
                        converted_to_pdf = True
                        
                        # Generate PDF filename (don't modify file.filename directly)
                        from pathlib import Path
                        original_stem = Path(original_filename).stem
                        pdf_filename = f"{original_stem}.pdf"
                        
                        logger.info(f"Successfully converted {original_filename} to PDF ({len(pdf_content)} bytes)")
                        
                        # Clean up temp directory
                        if temp_dir:
                            from core_platform.services.iq_framework.utils.document_converter import cleanup_temp_directory
                            cleanup_temp_directory(temp_dir)
                    else:
                        logger.warning(f"Failed to convert {file.filename} to PDF, uploading original DOCX")
                else:
                    logger.warning("LibreOffice not available, uploading original DOCX file")
                    
            except Exception as e:
                logger.error(f"Error during DOCX to PDF conversion: {e}")
                logger.info("Uploading original DOCX file due to conversion error")

        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id
        )
        
        # Determine the final filename and content type
        final_filename = pdf_filename if converted_to_pdf else file.filename
        final_content_type = "application/pdf" if converted_to_pdf else file.content_type
        
        # Create document metadata
        document_metadata = {
            "title": request_data.get("title", final_filename),
            "filename": final_filename,
            "content_type": final_content_type,
            "size_bytes": len(file_content),
            "workspace_id": str(current_workspace.id),
            "created_by": str(current_user.id),
            "tags": request_data.get("tags", []),
            "attributes": request_data.get("attributes", {})
        }
        
        # Add conversion metadata if file was converted
        if converted_to_pdf:
            document_metadata["attributes"]["original_filename"] = original_filename
            document_metadata["attributes"]["converted_from"] = "docx"
            document_metadata["attributes"]["converted_to"] = "pdf"
            document_metadata["attributes"]["converted_at_upload"] = True
        
        # Create document record first (without S3 upload)
        from core_platform.entities.enums import KnowledgeItemType, KnowledgeItemStatus, KnowledgeItemSource
        
        knowledge_item_data = {
            "workspace_id": current_workspace.id,
            "type": KnowledgeItemType.DOCUMENT,
            "title": document_metadata.get("title", final_filename),
            "summary": document_metadata.get("summary", ""),
            "status": KnowledgeItemStatus.UPLOADING,  # Start with uploading status
            "source": KnowledgeItemSource.MANUAL_UPLOAD,
            "source_uri": None,  # Will be set after S3 upload
            "file_hash": None,  # Will be set after S3 upload
            "owner_id": current_user.id,
            "visibility": document_metadata.get("visibility", "workspace"),
            "tags": document_metadata.get("tags", []),
            "attributes": document_metadata.get("attributes", {})
        }
        
        # Create knowledge item using repository
        knowledge_item = await knowledge_iq.knowledge_item_repo.create_from_dict(knowledge_item_data)
        await session.commit()
        
        # Generate S3 URL (without actually uploading yet)
        storage = await knowledge_iq._get_storage_instance()
        if not storage:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Storage service not available"
            )
        
        # Generate S3 key for the file (use final filename for converted files)
        s3_key = storage.generate_s3_key(
            filename=final_filename or "",
            workspace_id=current_workspace.id,
            knowledge_item_id=knowledge_item.id,
            service_type="knowledge"
        )
        s3_url = f"s3://{storage.bucket_name}/{s3_key}"
        
        # Start Temporal workflow for document processing
        workflow_started = False
        workflow_id = None
        
        try:
            from flow.temporal.client import get_temporal_client
            from flow.temporal.workflows.document_processing_workflow import DocumentProcessingInput
            import base64
            
            # Get Temporal client
            temporal_client = await get_temporal_client()
            
            # Prepare workflow input with final filename (PDF if converted)
            workflow_input = DocumentProcessingInput(
                doc_id=str(knowledge_item.id),
                file_content=base64.b64encode(file_content).decode('utf-8'),
                filename=final_filename,  # Use final filename (PDF if converted)
                metadata=document_metadata,
                workspace_id=str(current_workspace.id),
                user_id=str(current_user.id)
            )
            
            # Start Temporal workflow
            from flow.temporal.workflows.document_processing_workflow import DocumentProcessingWorkflow
            from datetime import timedelta
            workflow_handle = await temporal_client.start_workflow(
                DocumentProcessingWorkflow.run,
                workflow_input.to_dict(),
                id=f"document-processing-{knowledge_item.id}",
                task_queue="workflow-queue",
                execution_timeout=timedelta(hours=2)  # 2 hour timeout for large file processing
            )
            
            workflow_id = workflow_handle.id
            workflow_started = True
            logger.info(f"Started Temporal workflow for document {knowledge_item.id}: {workflow_handle.id}")
            
        except Exception as temporal_error:
            logger.error(f"Failed to start Temporal workflow for document {knowledge_item.id}: {temporal_error}")
            logger.info("Falling back to async upload service")
            
            # Fall back to async upload service if Temporal is not available
            try:
                from core_platform.services.knowledge.async_upload_service import AsyncUploadService
                async_upload_service = AsyncUploadService(
                    session=session,
                    current_user_id=current_user.id,
                    workspace_id=current_workspace.id
                )
                
                # Update metadata with correct filename for upload service
                upload_metadata = document_metadata.copy()
                upload_metadata["upload_filename"] = final_filename  # Use the final filename (PDF if converted)
                
                # Trigger async upload process as fallback
                async_upload_service.trigger_async_upload(
                    doc_id=knowledge_item.id,
                    file=file,
                    file_content=file_content,
                    metadata=upload_metadata
                )
                logger.info(f"Started fallback async upload for document {knowledge_item.id}")
            except Exception as fallback_error:
                logger.error(f"Both Temporal and fallback upload failed for document {knowledge_item.id}: {fallback_error}")
                # Update document status to failed
                knowledge_item.status = KnowledgeItemStatus.FAILED.value
                if not knowledge_item.attributes:
                    knowledge_item.attributes = {}
                knowledge_item.attributes["error"] = "Upload initialization failed"
                session.add(knowledge_item)
                await session.commit()
        
        # Return success response immediately
        response_data = {
            "doc_id": str(knowledge_item.id),
            "filename": final_filename,
            "s3_url": s3_url,
            "file_size": len(file_content),
            "status": "uploading"
        }
        
        # Add workflow ID if Temporal workflow was started successfully
        if workflow_started and workflow_id:
            response_data["workflow_id"] = workflow_id
        
        # Add conversion info if file was converted
        if converted_to_pdf:
            response_data["converted"] = True
            response_data["original_filename"] = original_filename
            response_data["converted_from"] = "docx"
            response_data["converted_to"] = "pdf"
        
        return {
            "success": True,
            "data": response_data,
            "message": f"Document upload initiated successfully{' (converted from DOCX to PDF)' if converted_to_pdf else ''}",
            "timestamp": datetime.now().isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Upload failed: {str(e)}"
        )


@router.get("/{doc_id}/status", response_model=Dict[str, Any])
@limiter.limit("60 per minute")  # Allow frequent polling
async def get_document_status(
    request: Request,
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get document upload and ingestion status.
    
    **Frontend Integration Guide:**
    
    **Purpose:** Poll this endpoint to check the status of document upload and ingestion.
    
    **Status Values:**
    - `uploading`: File is being uploaded to S3
    - `embedding`: File is being processed (chunking + embedding + vectordb)
    - `finished`: Upload and processing complete
    - `failed`: Upload or processing failed
    - `draft`: Document created but not yet processed
    
    **Response Data:**
    - `doc_id`: UUID of the document
    - `status`: Current processing status
    - `progress`: Optional progress percentage (0-100)
    - `message`: Human-readable status message
    - `file_url`: S3 URL (available after upload)
    - `error`: Error message (if status is failed)
    
    **Frontend Flow:**
    1. Call after receiving doc_id from upload-init
    2. Poll every 2-3 seconds until status is "finished" or "failed"
    3. Show progress indicators in UI
    4. Handle errors appropriately
    
    **Rate Limit:** 30 requests per minute (for polling)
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
        
        # Get document by ID
        knowledge_item = await knowledge_iq.knowledge_item_repo.get_by_id(doc_id)
        
        if not knowledge_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )
        
        # Check permissions
        if knowledge_item.workspace_id != current_workspace.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this document"
            )
        
        # Try to get Temporal workflow status first
        workflow_status = None
        workflow_id = f"document-processing-{doc_id}"
        
        try:
            from flow.temporal.client import get_temporal_client
            temporal_client = await get_temporal_client()
            
            # Check if this is a mock client (when Temporal is not available)
            if hasattr(temporal_client, '__class__') and 'Mock' in temporal_client.__class__.__name__:
                logger.debug(f"Using mock Temporal client, falling back to database status for {doc_id}")
                workflow_status = None
            else:
                workflow_handle = temporal_client.get_workflow_handle(workflow_id)
                workflow_info = await workflow_handle.describe()
                
                # Map Temporal workflow status to our status
                if workflow_info.status.name == "RUNNING":
                    # Try to get current activity from workflow history
                    try:
                        # Get workflow history to determine current step
                        history = workflow_handle.fetch_history()
                        current_activity = None
                        async for event in history:
                            if hasattr(event, 'activity_task_scheduled_event_attributes'):
                                activity_name = event.activity_task_scheduled_event_attributes.activity_type.name
                                if activity_name:
                                    current_activity = activity_name
                        
                        # Map activity to status
                        if current_activity:
                            if "upload" in current_activity.lower():
                                workflow_status = {"status": "uploading", "progress": 20, "message": "Uploading file to S3..."}
                            elif "parse" in current_activity.lower():
                                workflow_status = {"status": "parsing", "progress": 40, "message": "Extracting text from document..."}
                            elif "chunk" in current_activity.lower():
                                workflow_status = {"status": "chunking", "progress": 60, "message": "Splitting text into semantic chunks..."}
                            elif "embedding" in current_activity.lower():
                                workflow_status = {"status": "embedding", "progress": 80, "message": "Generating vector embeddings..."}
                            elif "index" in current_activity.lower():
                                workflow_status = {"status": "indexing", "progress": 90, "message": "Adding to search index..."}
                        
                        if not workflow_status:
                            workflow_status = {"status": "processing", "progress": 50, "message": "Processing document..."}
                            
                    except Exception as history_error:
                        logger.debug(f"Could not get workflow history for {doc_id}: {history_error}")
                        workflow_status = {"status": "processing", "progress": 50, "message": "Processing document..."}
                        
                elif workflow_info.status.name == "COMPLETED":
                    workflow_status = {"status": "finished", "progress": 100, "message": "Document processing completed successfully"}
                elif workflow_info.status.name == "FAILED":
                    workflow_status = {"status": "failed", "progress": 0, "message": "Document processing failed"}
                elif workflow_info.status.name == "CANCELED":
                    workflow_status = {"status": "failed", "progress": 0, "message": "Document processing was canceled"}
                    
        except Exception as e:
            logger.debug(f"Could not get Temporal workflow status for {doc_id}: {e}")
            # Fall back to database status
            workflow_status = None
        
        # Use Temporal status if available, otherwise fall back to database status
        if workflow_status:
            progress = workflow_status["progress"]
            message = workflow_status["message"]
            status_value = workflow_status["status"]
        else:
            # Determine progress percentage based on database status
            progress = 0
            message = ""
            status_value = knowledge_item.status
            
            if knowledge_item.status == "uploading":
                progress = 25
                message = "Uploading file to S3..."
            elif knowledge_item.status == "parsing":
                progress = 40
                message = "Extracting text from document..."
            elif knowledge_item.status == "chunking":
                progress = 60
                message = "Splitting text into semantic chunks..."
            elif knowledge_item.status == "embedding":
                progress = 75
                message = "Generating vector embeddings..."
            elif knowledge_item.status == "indexing":
                progress = 90
                message = "Adding to search index..."
            elif knowledge_item.status == "finished":
                progress = 100
                message = "Document processing completed successfully"
            elif knowledge_item.status == "failed":
                progress = 0
                message = "Document processing failed"
            else:
                progress = 0
                message = f"Document status: {knowledge_item.status}"
        
        # Prepare response
        response_data = {
            "doc_id": str(knowledge_item.id),
            "status": status_value,  # Use workflow status if available
            "progress": progress,
            "message": message,
            "filename": knowledge_item.title,
            "created_at": knowledge_item.created_at.isoformat() if knowledge_item.created_at else None,
            "updated_at": knowledge_item.updated_at.isoformat() if knowledge_item.updated_at else None
        }
        
        # Add workflow ID if available
        if workflow_status:
            response_data["workflow_id"] = workflow_id
        
        # Add file URL if available
        if knowledge_item.source_uri:
            response_data["file_url"] = knowledge_item.source_uri
        
        # Add error information if failed
        if knowledge_item.status == "failed":
            response_data["error"] = "Document processing failed. Please try uploading again."
        
        return {
            "success": True,
            "data": response_data,
            "timestamp": datetime.now().isoformat()
        }
        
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
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session = Depends(get_async_session)
) -> DocumentResponse:
    """
    Get document information.
    
    Returns complete document metadata and attributes.
    """
    logger.info(f"GET document endpoint called for doc_id: {doc_id}")
    logger.info(f"Current user: {current_user.id if current_user else 'None'}")
    logger.info(f"User workspace: {current_workspace.id if current_workspace else 'None'}")
    
    try:
        # Create KnowledgeIQ service - use workspace_id from current_user
        workspace_id = current_user.workspace_id or (current_workspace.id if current_workspace else None)
        if not workspace_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No workspace found for user"
            )
        
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id="unknown",  # No request object available
            workspace_id=workspace_id
        )
        
        # Get full document information
        result = await knowledge_iq.get_document(doc_id=doc_id)
        
        if result.success and result.data:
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


@router.post("/{doc_id}/ingest", response_model=DocumentIngestResponse)
@limiter.limit("20 per minute")  # Limit upload requests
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
        # Check if document exists and get its details
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id
        )
        
        # Get document details
        doc_result = await knowledge_iq.get_document(doc_id=doc_id)
        if not doc_result.success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )
        
        doc_data = doc_result.data
        
        # Check if we should start a new Temporal workflow or if one is already running
        workflow_started = False
        workflow_id = f"document-processing-{doc_id}"
        
        try:
            from flow.temporal.client import get_temporal_client
            
            # Get Temporal client
            temporal_client = await get_temporal_client()
            
            # Check if this is a mock client (when Temporal is not available)
            if hasattr(temporal_client, '__class__') and 'Mock' in temporal_client.__class__.__name__:
                logger.info(f"Temporal not available for ingestion {doc_id}, falling back to direct service")
                raise Exception("Temporal mock client detected")
            
            # Check if workflow is already running
            try:
                # Try to get existing workflow handle
                workflow_handle = temporal_client.get_workflow_handle(workflow_id)
                workflow_status = await workflow_handle.describe()
                
                if workflow_status.status.name in ["RUNNING", "CONTINUED_AS_NEW"]:
                    # Workflow is already running
                    return DocumentIngestResponse(
                        doc_id=doc_id,
                        status="processing",
                        workflow_id=workflow_id
                    )
                elif workflow_status.status.name == "COMPLETED":
                    if not request_data.force_reprocess:
                        # Already completed, don't reprocess unless forced
                        return DocumentIngestResponse(
                            doc_id=doc_id,
                            status="completed",
                            workflow_id=workflow_id
                        )
            except Exception:
                # Workflow doesn't exist, we'll start a new one
                pass
            
            # Start new Temporal workflow for ingestion
            from flow.temporal.workflows.document_processing_workflow import DocumentProcessingInput
            import base64
            
            # Get file content from S3 if available
            file_content_b64 = ""
            if doc_data.get("source_uri"):
                try:
                    storage = await knowledge_iq._get_storage_instance()
                    if storage:
                        download_result = await storage.get_file(doc_data["source_uri"])
                        if download_result.success:
                            file_content_b64 = base64.b64encode(download_result.content).decode('utf-8')
                except Exception as e:
                    logger.warning(f"Failed to download file for ingestion: {e}")
            
            # Get original filename from attributes or fallback to title with extension
            original_filename = "document"
            if doc_data.get("attributes"):
                # Try to get original filename from attributes
                original_filename = doc_data["attributes"].get("filename", doc_data.get("title", "document"))
            else:
                original_filename = doc_data.get("title", "document")
            
            # Ensure filename has an extension if it doesn't already
            if not "." in original_filename and doc_data.get("attributes"):
                # Try to infer extension from content_type or file_type
                content_type = doc_data["attributes"].get("content_type", "")
                file_type = doc_data["attributes"].get("file_type", "")
                
                if "pdf" in content_type.lower() or "pdf" in file_type.lower():
                    original_filename += ".pdf"
                elif "word" in content_type.lower() or "docx" in content_type.lower() or "docx" in file_type.lower():
                    original_filename += ".docx"
                elif "text" in content_type.lower() or "txt" in file_type.lower():
                    original_filename += ".txt"
                elif "csv" in content_type.lower() or "csv" in file_type.lower():
                    original_filename += ".csv"
                elif "excel" in content_type.lower() or "xlsx" in file_type.lower():
                    original_filename += ".xlsx"
            
            # Prepare workflow input
            workflow_input = DocumentProcessingInput(
                doc_id=str(doc_id),
                file_content=file_content_b64,
                filename=original_filename,
                metadata={
                    "title": doc_data.get("title"),
                    "tags": doc_data.get("tags", []),
                    "attributes": doc_data.get("attributes", {}),
                    "created_by": str(current_user.id),
                    "force_reprocess": request_data.force_reprocess or False
                },
                workspace_id=str(current_workspace.id),
                user_id=str(current_user.id)
            )
            
            # Start Temporal workflow
            from flow.temporal.workflows.document_processing_workflow import DocumentProcessingWorkflow
            from datetime import timedelta
            workflow_handle = await temporal_client.start_workflow(
                DocumentProcessingWorkflow.run,
                workflow_input.to_dict(),
                id=workflow_id,
                task_queue="workflow-queue",
                execution_timeout=timedelta(hours=2)  # 2 hour timeout for large file processing
            )
            
            workflow_started = True
            logger.info(f"Started Temporal ingestion workflow for document {doc_id}: {workflow_handle.id}")
            
            return DocumentIngestResponse(
                doc_id=doc_id,
                status="processing",
                workflow_id=workflow_handle.id
            )
            
        except Exception as temporal_error:
            logger.error(f"Failed to start Temporal workflow for ingestion {doc_id}: {temporal_error}")
            
            # Fall back to original KnowledgeIQ ingestion
            try:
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
                        workflow_id=ingestion_data.get("workflow_id", f"fallback_workflow_{doc_id}")
                    )
                else:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=f"Ingestion failed: {result.message}"
                    )
            except Exception as fallback_error:
                logger.error(f"Both Temporal and fallback ingestion failed for document {doc_id}: {fallback_error}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Document ingestion failed: {str(fallback_error)}"
                )
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ingestion failed: {str(e)}"
        )


class DocumentListRequest(BaseModel):
    """Request to list documents with filtering."""
    page: int = Field(1, ge=1, description="Page number")
    page_size: int = Field(20, ge=1, le=100, description="Page size")
    status_filter: Optional[str] = Field(None, description="Filter by status")
    type_filter: Optional[str] = Field(None, description="Filter by type")
    search_query: Optional[str] = Field(None, description="Search in title and summary")
    topics: Optional[List[str]] = Field(None, description="Filter by topics")
    tags: Optional[List[str]] = Field(None, description="Filter by tags")


@router.post("/list", response_model=DocumentListResponse)
async def list_documents(
    request_data: DocumentListRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session = Depends(get_async_session)
) -> DocumentListResponse:
    """
    List documents in workspace.
    """
    try:
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id="unknown",
            workspace_id=current_workspace.id
        )
        
        # Get documents using KnowledgeIQ with topics filter and search
        result = await knowledge_iq.list_documents(
            page=request_data.page,
            limit=request_data.page_size,
            status_filter=request_data.status_filter,
            tags_filter=request_data.tags,
            topics_filter=request_data.topics,
            search_query=request_data.search_query
        )
        
        if result.success:
            return DocumentListResponse(**result.data)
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


@router.get("/{doc_id}/file")
async def serve_document_file(
    doc_id: UUID,
    format: Optional[str] = None,  # Add format parameter
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Serve document file with optional format conversion.
    
    **Frontend Integration Guide:**
    
    **Purpose:** Returns the document file in the requested format for viewing/downloading.
    
    **Parameters:**
    - `doc_id`: UUID of the document
    - `format`: Optional format parameter ('pdf' to convert to PDF, None for original)
    
    **Response:**
    - Binary file stream in requested format
    - Content-Type varies based on format
    - For DOCX files with format=pdf: Converts to PDF using LibreOffice
    
    **Format Options:**
    - `format=pdf`: Converts DOCX/DOC to PDF, serves PDF files directly
    - `format=None`: Returns original file format
    
    **Frontend Flow:**
    1. Use this endpoint URL directly in iframe or embed tags
    2. Or fetch and display in appropriate viewer component
    3. Can be used for download links
    
    **Example Usage:**
    ```html
    <!-- PDF view -->
    <iframe src="/api/v1/knowledge/documents/{doc_id}/file?format=pdf" />
    
    <!-- Original file download -->
    <a href="/api/v1/knowledge/documents/{doc_id}/file">Download Original</a>
    ```
    
    **Authentication:** Required (JWT token)
    **Permissions:** User must have access to the document
    """
    try:
        from fastapi.responses import FileResponse
        import subprocess
        import tempfile
        import os
        from pathlib import Path
        import logging
        
        logger = logging.getLogger(__name__)
        logger.info(f"serve_document_file called: doc_id={doc_id}, user={current_user.id}, workspace={current_workspace.id}")
        
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id="unknown",
            workspace_id=current_workspace.id
        )
        
        logger.info(f"Calling knowledge_iq.get_document_file for doc_id={doc_id}")
        # Get document file using KnowledgeIQ
        result = await knowledge_iq.get_document_file(doc_id=doc_id)
        logger.info(f"Service result: success={result.success}, message={result.message if not result.success else 'OK'}")
        
        if not result.success:
            # Check for permission/access errors
            if "permission" in result.message.lower() or "forbidden" in result.message.lower() or "not accessible" in result.message.lower():
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=result.message
                )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND if "not found" in result.message.lower() else status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        file_path = result.data.get("file_path")
        file_type = result.data.get("file_type", "").lower()
        original_filename = result.data.get("filename", f"document_{doc_id}")
        is_temp_file = result.data.get("is_temp_file", False)
        storage_type = result.data.get("storage_type", "local")
        
        logger.info(f"File details: path={file_path}, type={file_type}, temp={is_temp_file}, storage={storage_type}")
        
        if not file_path or not Path(file_path).exists():
            logger.error(f"File not found at path: {file_path}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document file not found"
            )
        
        # Create helper function for temp file responses
        def create_file_response(path, media_type, filename, cleanup_files=None):
            if is_temp_file or cleanup_files:
                class TempFileResponse(FileResponse):
                    def __init__(self, *args, **kwargs):
                        self._cleanup_files = kwargs.pop('cleanup_files', [])
                        super().__init__(*args, **kwargs)
                    
                    async def __call__(self, scope, receive, send):
                        try:
                            await super().__call__(scope, receive, send)
                        finally:
                            # Clean up individual files
                            for cleanup_file in self._cleanup_files:
                                try:
                                    if Path(cleanup_file).exists():
                                        os.unlink(cleanup_file)
                                        logger.info(f"Cleaned up temporary file: {cleanup_file}")
                                except Exception as e:
                                    logger.warning(f"Failed to clean up temp file {cleanup_file}: {e}")
                
                return TempFileResponse(
                    path=path,
                    media_type=media_type,
                    filename=filename,
                    cleanup_files=cleanup_files or ([path] if is_temp_file else [])
                )
            else:
                return FileResponse(
                    path=path,
                    media_type=media_type,
                    filename=filename
                )
        
        # Handle format parameter
        if format == "pdf":
            # If it's already a PDF, serve directly
            if file_type == "pdf" or file_path.endswith(".pdf"):
                if is_temp_file:
                    # Use helper function for temp files
                    return create_file_response(
                        file_path,
                        "application/pdf",
                        f"{original_filename}.pdf" if not original_filename.endswith(".pdf") else original_filename
                    )
                else:
                    return FileResponse(
                        path=file_path,
                        media_type="application/pdf",
                        filename=f"{original_filename}.pdf" if not original_filename.endswith(".pdf") else original_filename
                    )
            
            # For Word documents, convert to PDF using our document converter utility
            if file_type in ["docx", "doc"] or file_path.endswith((".docx", ".doc")):
                try:
                    # Import our document converter utility
                    from core_platform.services.iq_framework.utils.document_converter import (
                        docx_to_pdf, is_libreoffice_available
                    )
                    
                    # Check if LibreOffice is available
                    if not is_libreoffice_available():
                        logger.warning("LibreOffice not available for PDF conversion")
                        # Fall back to original file
                        return FileResponse(
                            path=file_path,
                            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            filename=original_filename
                        )
                    
                    # Create temporary directory for conversion
                    temp_dir = tempfile.mkdtemp()
                    logger.info(f"Converting {file_path} to PDF in temp directory: {temp_dir}")
                    
                    try:
                        # Convert Word document to PDF using our utility
                        converted_pdf_path = docx_to_pdf(file_path, temp_dir)
                        
                        logger.info(f"Conversion result - PDF path: {converted_pdf_path}")
                        
                        if converted_pdf_path and Path(converted_pdf_path).exists():
                            pdf_size = Path(converted_pdf_path).stat().st_size
                            logger.info(f"Successfully converted {file_path} to PDF ({pdf_size} bytes)")
                            
                            # Create a custom FileResponse subclass that handles cleanup
                            from fastapi.responses import FileResponse
                            import asyncio
                            import shutil
                            
                            class TempFileResponse(FileResponse):
                                def __init__(self, *args, **kwargs):
                                    self._temp_dir = kwargs.pop('temp_dir', None)
                                    self._cleanup_files = kwargs.pop('cleanup_files', [])
                                    super().__init__(*args, **kwargs)
                                
                                async def __call__(self, scope, receive, send):
                                    try:
                                        await super().__call__(scope, receive, send)
                                    finally:
                                        # Clean up after response is sent
                                        if self._temp_dir:
                                            try:
                                                shutil.rmtree(self._temp_dir)
                                                logger.info(f"Cleaned up temporary directory: {self._temp_dir}")
                                            except Exception as e:
                                                logger.warning(f"Failed to clean up temp directory {self._temp_dir}: {e}")
                                        
                                        # Clean up individual files
                                        for cleanup_file in self._cleanup_files:
                                            try:
                                                if Path(cleanup_file).exists():
                                                    os.unlink(cleanup_file)
                                                    logger.info(f"Cleaned up temporary file: {cleanup_file}")
                                            except Exception as e:
                                                logger.warning(f"Failed to clean up temp file {cleanup_file}: {e}")
                            
                            # Return the converted PDF file using custom FileResponse
                            return TempFileResponse(
                                path=converted_pdf_path,
                                media_type="application/pdf",
                                filename=f"{Path(original_filename).stem}.pdf",
                                temp_dir=temp_dir
                            )
                        else:
                            logger.warning(f"PDF conversion failed for {file_path}")
                            logger.warning(f"Expected PDF path: {converted_pdf_path}")
                            if converted_pdf_path:
                                logger.warning(f"File exists: {Path(converted_pdf_path).exists()}")
                            
                            # Clean up temp directory since conversion failed
                            import shutil
                            try:
                                shutil.rmtree(temp_dir)
                                logger.info(f"Cleaned up temporary directory after failed conversion: {temp_dir}")
                            except Exception as e:
                                logger.warning(f"Failed to clean up temp directory {temp_dir}: {e}")
                            
                            # Fall back to original file
                            return FileResponse(
                                path=file_path,
                                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                filename=original_filename
                            )
                    except Exception as e:
                        # Clean up temp directory on any exception
                        import shutil
                        try:
                            shutil.rmtree(temp_dir)
                            logger.info(f"Cleaned up temporary directory after exception: {temp_dir}")
                        except Exception as cleanup_e:
                            logger.warning(f"Failed to clean up temp directory {temp_dir}: {cleanup_e}")
                        raise e
                            
                except Exception as e:
                    logger.error(f"PDF conversion error for {file_path}: {e}")
                    # Fall back to original file
                    return FileResponse(
                        path=file_path,
                        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        filename=original_filename
                    )
            else:
                # Cannot convert other file types to PDF
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Cannot convert {file_type} files to PDF"
                )
        
        # For original format requests (format=None or no format specified)
        
        # If it's already a PDF, serve directly
        if file_type == "pdf" or file_path.endswith(".pdf"):
            return create_file_response(
                file_path,
                "application/pdf",
                f"{original_filename}.pdf" if not original_filename.endswith(".pdf") else original_filename
            )
        
        # For Word documents, serve as original format
        if file_type in ["docx", "doc"] or file_path.endswith((".docx", ".doc")):
            return create_file_response(
                file_path,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                original_filename
            )
        
        # For text files, serve as-is
        if file_type in ["txt", "text", "md", "markdown"] or file_path.endswith((".txt", ".md")):
            return create_file_response(
                file_path,
                "text/plain",
                original_filename
            )
        
        # For other file types, serve with appropriate content type
        import mimetypes
        content_type, _ = mimetypes.guess_type(file_path)
        return create_file_response(
            file_path,
            content_type or "application/octet-stream",
            original_filename
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to serve document file: {str(e)}"
        )


@router.delete("/{doc_id}", response_model=DocumentDeleteResponse)
@limiter.limit("10 per minute")  # Limit delete requests
async def delete_document(
    request: Request,
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Delete a specific document.
    
    This endpoint:
    1. Soft deletes the document from PostgreSQL
    2. Removes all associated chunks from Pinecone vector database
    3. Returns deletion status and statistics
    """
    try:
        # Initialize KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            workspace_id=current_workspace.id
        )
        
        # Delete document
        result = await knowledge_iq.delete_document(doc_id)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=result.message
                )
        
        # Return deletion response with required fields
        return DocumentDeleteResponse(
            doc_id=result.data.get("doc_id", doc_id),
            deleted_at=result.data.get("deleted_at", datetime.now().isoformat()),
            chunks_deleted=0,  # Single document deletion doesn't track chunks
            vector_deleted=True,  # Assume success for now
            message=result.data.get("message", "Document deleted successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete document {doc_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document: {str(e)}"
        )


@router.delete("", response_model=DocumentDeleteAllResponse)
@limiter.limit("2 per minute")  # Very restrictive for bulk delete
async def delete_all_documents(
    request: Request,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Delete all documents in the workspace.
    
    This endpoint:
    1. Soft deletes all documents from PostgreSQL
    2. Removes all associated chunks from Pinecone vector database
    3. Returns bulk deletion status and statistics
    
    WARNING: This operation cannot be undone!
    """
    try:
        # Initialize KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            workspace_id=current_workspace.id
        )
        
        # Delete all documents
        result = await knowledge_iq.delete_all_documents()
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.message
            )
        
        # Return bulk deletion response
        return DocumentDeleteAllResponse(
            deleted_count=result.data.get("deleted_count", 0),
            chunks_deleted=result.data.get("chunks_deleted", 0),
            vector_deleted=result.data.get("vector_deleted", True),
            message=result.data.get("message", "All documents deleted successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete all documents: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete all documents: {str(e)}"
        )


@router.get("/{doc_id}/faqs", response_model=GetFAQsResponse)
@limiter.limit("30 per minute")
async def get_document_faqs(
    request: Request,
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> GetFAQsResponse:
    """
    Get FAQs for a specific document.
    
    Args:
        doc_id: Document ID
        current_user: Current authenticated user
        current_workspace: Current workspace
        session: Database session
        
    Returns:
        GetFAQsResponse with document FAQs
    """
    try:
        # Initialize KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"get_faqs_{doc_id}",
            workspace_id=current_workspace.id
        )
        
        # Get document FAQs
        result = await knowledge_iq.get_document_faqs(doc_id)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=result.message
                )
        
        # Return FAQs response
        return GetFAQsResponse(
            doc_id=result.data.get("doc_id", doc_id),
            faqs=result.data.get("faqs", []),
            message=result.data.get("message", "FAQs retrieved successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get document FAQs: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get document FAQs: {str(e)}"
        )


@router.put("/{doc_id}/faqs", response_model=UpdateFAQsResponse)
@limiter.limit("10 per minute")
async def update_document_faqs(
    request: Request,
    doc_id: UUID,
    update_request: UpdateFAQsRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> UpdateFAQsResponse:
    """
    Update FAQs for a specific document.
    
    Args:
        doc_id: Document ID
        update_request: Request containing updated FAQs
        current_user: Current authenticated user
        current_workspace: Current workspace
        session: Database session
        
    Returns:
        UpdateFAQsResponse with updated FAQs
    """
    try:
        # Initialize KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"update_faqs_{doc_id}",
            workspace_id=current_workspace.id
        )
        
        # Update document FAQs
        result = await knowledge_iq.update_document_faqs(doc_id, update_request.faqs)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=result.message
                )
        
        # Return updated FAQs response
        return UpdateFAQsResponse(
            doc_id=result.data.get("doc_id", doc_id),
            faqs=result.data.get("faqs", []),
            message=result.data.get("message", "FAQs updated successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update document FAQs: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update document FAQs: {str(e)}"
        )


@router.delete("/{doc_id}/faqs/{faq_index}", response_model=DeleteFAQResponse)
@limiter.limit("20 per minute")
async def delete_document_faq(
    request: Request,
    doc_id: UUID,
    faq_index: int,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> DeleteFAQResponse:
    """
    Delete a specific FAQ from a document by index.
    
    Args:
        doc_id: Document ID
        faq_index: Index of the FAQ to delete
        current_user: Current authenticated user
        current_workspace: Current workspace
        session: Database session
        
    Returns:
        DeleteFAQResponse with remaining FAQs
    """
    try:
        # Initialize KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"delete_faq_{doc_id}_{faq_index}",
            workspace_id=current_workspace.id
        )
        
        # Delete the specific FAQ
        result = await knowledge_iq.delete_document_faq(doc_id, faq_index)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=result.message
                )
        
        # Return deletion response
        return DeleteFAQResponse(
            doc_id=result.data.get("doc_id", doc_id),
            remaining_faqs=result.data.get("remaining_faqs", []),
            message=result.data.get("message", "FAQ deleted successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete document FAQ: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document FAQ: {str(e)}"
        )


@router.post("/{doc_id}/faqs/generate", response_model=GenerateFAQsResponse)
@limiter.limit("5 per minute")
async def generate_document_faqs(
    request: Request,
    doc_id: UUID,
    generate_request: GenerateFAQsRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> GenerateFAQsResponse:
    """
    Generate FAQs for a specific document using LLM.
    
    Args:
        doc_id: Document ID
        generate_request: Request containing number of FAQs to generate
        current_user: Current authenticated user
        current_workspace: Current workspace
        session: Database session
        
    Returns:
        GenerateFAQsResponse with generated FAQs
    """
    try:
        # Initialize KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"generate_faqs_{doc_id}",
            workspace_id=current_workspace.id
        )
        
        # Generate FAQs for the document
        result = await knowledge_iq.generate_document_faqs(doc_id, generate_request.num_faqs or 5)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=result.message
                )
        
        # Return generated FAQs response
        return GenerateFAQsResponse(
            doc_id=result.data.get("doc_id", doc_id),
            faqs=result.data.get("faqs", []),
            generation_time_ms=result.data.get("generation_time_ms", 0),
            message=result.data.get("message", "FAQs generated successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to generate document FAQs: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate document FAQs: {str(e)}"
        )


# Tags CRUD Endpoints
@router.get("/{doc_id}/tags", response_model=GetTagsResponse)
@limiter.limit("30 per minute")
async def get_document_tags(
    request: Request,
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> GetTagsResponse:
    """Get all tags for a document."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"get_tags_{doc_id}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.get_document_tags(doc_id)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=result.message
                )
        
        return GetTagsResponse(
            doc_id=result.data.get("doc_id", doc_id),
            tags=result.data.get("tags", []),
            message=result.data.get("message", "Tags retrieved successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get document tags: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get document tags: {str(e)}"
        )


@router.post("/{doc_id}/tags", response_model=AddTagResponse)
@limiter.limit("20 per minute")
async def add_document_tag(
    request: Request,
    doc_id: UUID,
    add_request: AddTagRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> AddTagResponse:
    """Add a tag to a document."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"add_tag_{doc_id}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.add_document_tag(doc_id, add_request.tag)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=result.message
                )
        
        return AddTagResponse(
            doc_id=result.data.get("doc_id", doc_id),
            tag=result.data.get("tag", ""),
            tags=result.data.get("tags", []),
            message=result.data.get("message", "Tag added successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to add document tag: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to add document tag: {str(e)}"
        )


@router.delete("/{doc_id}/tags/{tag_index}", response_model=RemoveTagResponse)
@limiter.limit("20 per minute")
async def remove_document_tag(
    request: Request,
    doc_id: UUID,
    tag_index: int,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> RemoveTagResponse:
    """Remove a tag from a document by index."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"remove_tag_{doc_id}_{tag_index}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.remove_document_tag(doc_id, tag_index)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=result.message
                )
        
        return RemoveTagResponse(
            doc_id=result.data.get("doc_id", doc_id),
            tag=result.data.get("tag", ""),
            remaining_tags=result.data.get("remaining_tags", []),
            message=result.data.get("message", "Tag removed successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to remove document tag: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to remove document tag: {str(e)}"
        )


@router.put("/{doc_id}/tags", response_model=UpdateTagsResponse)
@limiter.limit("10 per minute")
async def update_document_tags(
    request: Request,
    doc_id: UUID,
    update_request: UpdateTagsRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> UpdateTagsResponse:
    """Update all tags for a document."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"update_tags_{doc_id}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.update_document_tags(doc_id, update_request.tags)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=result.message
                )
        
        return UpdateTagsResponse(
            doc_id=result.data.get("doc_id", doc_id),
            tags=result.data.get("tags", []),
            message=result.data.get("message", "Tags updated successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update document tags: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update document tags: {str(e)}"
        )


# Topics CRUD Endpoints
@router.get("/{doc_id}/topics", response_model=GetTopicsResponse)
@limiter.limit("30 per minute")
async def get_document_topics(
    request: Request,
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> GetTopicsResponse:
    """Get all topics for a document."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"get_topics_{doc_id}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.get_document_topics(doc_id)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=result.message
                )
        
        return GetTopicsResponse(
            doc_id=result.data.get("doc_id", doc_id),
            topics=result.data.get("topics", []),
            message=result.data.get("message", "Topics retrieved successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get document topics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get document topics: {str(e)}"
        )


@router.post("/{doc_id}/topics", response_model=AddTopicResponse)
@limiter.limit("20 per minute")
async def add_document_topic(
    request: Request,
    doc_id: UUID,
    add_request: AddTopicRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> AddTopicResponse:
    """Add a topic to a document."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"add_topic_{doc_id}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.add_document_topic(doc_id, add_request.topic)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=result.message
                )
        
        return AddTopicResponse(
            doc_id=result.data.get("doc_id", doc_id),
            topic=result.data.get("topic", ""),
            topics=result.data.get("topics", []),
            message=result.data.get("message", "Topic added successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to add document topic: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to add document topic: {str(e)}"
        )


@router.delete("/{doc_id}/topics/{topic_index}", response_model=RemoveTopicResponse)
@limiter.limit("20 per minute")
async def remove_document_topic(
    request: Request,
    doc_id: UUID,
    topic_index: int,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> RemoveTopicResponse:
    """Remove a topic from a document by index."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"remove_topic_{doc_id}_{topic_index}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.remove_document_topic(doc_id, topic_index)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=result.message
                )
        
        return RemoveTopicResponse(
            doc_id=result.data.get("doc_id", doc_id),
            topic=result.data.get("topic", ""),
            remaining_topics=result.data.get("remaining_topics", []),
            message=result.data.get("message", "Topic removed successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to remove document topic: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to remove document topic: {str(e)}"
        )


@router.put("/{doc_id}/topics", response_model=UpdateTopicsResponse)
@limiter.limit("10 per minute")
async def update_document_topics(
    request: Request,
    doc_id: UUID,
    update_request: UpdateTopicsRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> UpdateTopicsResponse:
    """Update all topics for a document."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"update_topics_{doc_id}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.update_document_topics(doc_id, update_request.topics)
        
        if not result.success:
            if result.status == ServiceResultStatus.NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=result.message
                )
        
        return UpdateTopicsResponse(
            doc_id=result.data.get("doc_id", doc_id),
            topics=result.data.get("topics", []),
            message=result.data.get("message", "Topics updated successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update document topics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update document topics: {str(e)}"
        )


# Global Tags/Topics/FAQs Endpoints
@router.post("/tags/all", response_model=GlobalTagsResponse)
@limiter.limit("30 per minute")
async def get_all_tags(
    request: Request,
    filter_request: GlobalTagsRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> GlobalTagsResponse:
    """Get all unique tags across user's documents with optional filtering."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"get_all_tags_{current_workspace.id}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.get_all_tags(
            filter_topics=filter_request.filter_topics
        )
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return GlobalTagsResponse(
            tags=result.data.get("tags", []),
            total_documents=result.data.get("total_documents", 0),
            filtered_documents=result.data.get("filtered_documents", 0),
            message=result.data.get("message", "Tags retrieved successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get all tags: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get all tags: {str(e)}"
        )


@router.post("/topics/all", response_model=GlobalTopicsResponse)
@limiter.limit("30 per minute")
async def get_all_topics(
    request: Request,
    filter_request: GlobalTopicsRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> GlobalTopicsResponse:
    """Get all unique topics across user's documents with optional filtering."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"get_all_topics_{current_workspace.id}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.get_all_topics(
            filter_tags=filter_request.filter_tags
        )
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return GlobalTopicsResponse(
            topics=result.data.get("topics", []),
            total_documents=result.data.get("total_documents", 0),
            filtered_documents=result.data.get("filtered_documents", 0),
            message=result.data.get("message", "Topics retrieved successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get all topics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get all topics: {str(e)}"
        )


@router.post("/faqs/all", response_model=GlobalFAQsResponse)
@limiter.limit("30 per minute")
async def get_all_faqs(
    request: Request,
    filter_request: GlobalFAQsRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session: AsyncSession = Depends(get_async_session)
) -> GlobalFAQsResponse:
    """Get all unique FAQs across user's documents with optional filtering."""
    try:
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=f"get_all_faqs_{current_workspace.id}",
            workspace_id=current_workspace.id
        )
        
        result = await knowledge_iq.get_all_faqs(
            filter_tags=filter_request.filter_tags,
            filter_topics=filter_request.filter_topics
        )
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return GlobalFAQsResponse(
            faqs=result.data.get("faqs", []),
            total_documents=result.data.get("total_documents", 0),
            filtered_documents=result.data.get("filtered_documents", 0),
            message=result.data.get("message", "FAQs retrieved successfully")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get all FAQs: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get all FAQs: {str(e)}"
        )
