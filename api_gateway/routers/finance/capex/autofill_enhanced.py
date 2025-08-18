# api_gateway/routers/finance/capex/autofill_enhanced.py
"""
Enhanced CapEx Autofill Router with Attachment Storage.

Stores uploaded files as attachments while processing them with LLM.
Implements file size limits and efficient storage strategies.
"""

import time
import logging
from typing import Optional, List
from uuid import UUID
import hashlib

from fastapi import APIRouter, Depends, File, UploadFile, Form, HTTPException, status, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db import get_async_db as get_async_session
from api_gateway.dependencies import get_current_user
from core_platform.entities.core import User
from core_platform.services.finance.capex_autofill_service_simple import (
    CapExAutofillService,
    CapExForm
)
from core_platform.services.finance.capex.attachment_service import AttachmentService
from core_platform.services.finance.capex.autofill_context_service import AutofillContextService

# Import contracts
from api_gateway.contracts.finance.capex.autofill import (
    AutoFillRequest,
    AutoFillResponse
)
from api_gateway.contracts.finance.capex.proposal import AttachmentUploadRequest
from api_gateway.contracts.base import UserContext
from api_gateway.contracts.enums import ProposalType
from api_gateway.contracts.errors import ErrorResponse

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/autofill/v2",
    tags=["autofill-enhanced"],
)

# File size limits (configurable)
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB per file
MAX_TOTAL_SIZE = 50 * 1024 * 1024  # 50MB total
MAX_FILES = 10  # Maximum number of files

# Supported file types for autofill
SUPPORTED_EXTENSIONS = {
    '.pdf', '.doc', '.docx', '.xls', '.xlsx', 
    '.txt', '.csv', '.png', '.jpg', '.jpeg'
}


@router.post(
    "/process",
    response_model=AutoFillResponse,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        500: {"model": ErrorResponse}
    },
    summary="Process documents with autofill and store as attachments",
    description="Extracts data using LLM and stores files as proposal attachments"
)
async def autofill_with_storage(
    files: List[UploadFile] = File(...),
    proposal_type: ProposalType = Form(...),
    aop_id: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    priority: Optional[str] = Form("medium"),
    additional_context: Optional[str] = Form(None),
    proposal_id: Optional[UUID] = Form(None, description="Existing proposal to attach files to"),
    store_attachments: bool = Form(True, description="Store files as attachments"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    background_tasks: BackgroundTasks = BackgroundTasks()
) -> AutoFillResponse:
    """
    Enhanced autofill that stores uploaded files as attachments.
    
    Args:
        files: Documents to process (PDF, Word, Excel, Images)
        proposal_type: Type of proposal (budgeted/unbudgeted)
        aop_id: AOP project ID (required for budgeted)
        category: Project category
        priority: Priority level
        additional_context: Optional context
        proposal_id: Existing proposal ID to attach files to
        store_attachments: Whether to store files as attachments
    """
    start_time = time.time()
    
    # Step 1: Validate file count
    if len(files) > MAX_FILES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {MAX_FILES} files allowed"
        )
    
    # Step 2: Validate file sizes and types
    total_size = 0
    file_metadata = []
    
    for file in files:
        # Check extension
        file_ext = '.' + file.filename.split('.')[-1].lower() if '.' in file.filename else ''
        if file_ext not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File type {file_ext} not supported for {file.filename}"
            )
        
        # Check individual file size
        file_size = file.size or 0
        if file_size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File {file.filename} exceeds {MAX_FILE_SIZE/1024/1024}MB limit"
            )
        
        total_size += file_size
        
        # Store metadata for later use
        file_metadata.append({
            'filename': file.filename,
            'size': file_size,
            'extension': file_ext,
            'content_type': file.content_type
        })
    
    # Check total size
    if total_size > MAX_TOTAL_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Total file size exceeds {MAX_TOTAL_SIZE/1024/1024}MB limit"
        )
    
    logger.info(f"Processing {len(files)} files, total size: {total_size/1024/1024:.2f}MB")
    
    # Step 3: Validate request data
    try:
        request_data = AutoFillRequest(
            proposal_type=proposal_type,
            aop_id=aop_id,
            category=category,
            priority=priority,
            additional_context=additional_context
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    
    # Build user context
    user_context = UserContext(
        user_id=str(current_user.id),
        email=current_user.email,
        account_id=str(current_user.account_id),
        workspace_id=str(current_user.workspace_id) if hasattr(current_user, 'workspace_id') else None,
        role_id=str(current_user.role_id) if hasattr(current_user, 'role_id') else None
    )
    
    # Initialize services
    autofill_service = CapExAutofillService(session)
    attachment_service = AttachmentService(session) if store_attachments else None
    context_service = AutofillContextService(session)
    
    try:
        # Step 4: Gather comprehensive context
        full_context = await context_service.gather_full_context(
            user_context=user_context.dict(),
            aop_project_id=UUID(aop_id) if aop_id else None,
            proposal_id=proposal_id,
            additional_instructions=additional_context
        )
        
        # Add context summary to user_context for LLM
        enhanced_context = {
            **user_context.dict(),
            **request_data.dict(),
            "context_summary": full_context.get("context_summary", ""),
            "aop_budget": full_context.get("aop_project", {}).get("budget_summary", {})
        }
        
        # Log context sources for debugging
        logger.info(f"Context sources: {full_context.get('sources', [])}")
        
        # Step 5: Process with LLM using enhanced context
        form = await autofill_service.autofill_from_documents(
            files=files,
            user_context=enhanced_context
        )
        
        # Step 5: Store as attachments (if requested)
        attachment_ids = []
        if store_attachments and proposal_id:
            logger.info(f"Storing {len(files)} files as attachments for proposal {proposal_id}")
            
            for idx, file in enumerate(files):
                try:
                    # Reset file position after LLM processing
                    await file.seek(0)
                    
                    # Determine attachment type based on content
                    attachment_type = _determine_attachment_type(
                        file.filename, 
                        file_metadata[idx]['extension']
                    )
                    
                    # Upload as attachment
                    attachment_response = await attachment_service.upload_attachment(
                        proposal_id=proposal_id,
                        file_data=file.file,
                        file_name=file.filename,
                        request=AttachmentUploadRequest(
                            attachment_type=attachment_type,
                            description=f"Source document for autofill - {file.filename}"
                        ),
                        user_id=UUID(user_context.user_id),
                        account_id=UUID(user_context.account_id)
                    )
                    
                    attachment_ids.append(str(attachment_response.id))
                    
                except Exception as e:
                    logger.error(f"Failed to store attachment {file.filename}: {e}")
                    # Continue processing even if one attachment fails
        
        # Step 6: Calculate metrics
        processing_time_ms = int((time.time() - start_time) * 1000)
        confidences = list(form.confidence_scores.values())
        overall_confidence = sum(confidences) / len(confidences) if confidences else 0
        
        # Build response with attachment references
        response_data = {
            "proposal_number": form.proposal_number,
            "project_name": form.project_name,
            "description": form.description,
            "justification": form.justification,
            "estimated_cost": form.estimated_cost,
            "currency": form.currency,
            "timeline": form.timeline,
            "vendor": form.vendor,
            "confidence_scores": {k: round(v * 100, 1) for k, v in form.confidence_scores.items()},
            "overall_confidence": round(overall_confidence * 100, 1),
            "extraction_method": "ai_enhanced_with_storage",
            "processing_time_ms": processing_time_ms,
            "status": "success"
        }
        
        # Add attachment info if stored
        if attachment_ids:
            response_data["metadata"] = {
                "source_attachments": attachment_ids,
                "files_processed": len(files),
                "total_size_mb": round(total_size / 1024 / 1024, 2)
            }
        
        # Build ROI analysis if available
        if form.roi_percentage or form.payback_months:
            response_data["roi_analysis"] = {
                "percentage": form.roi_percentage,
                "payback_months": form.payback_months
            }
        
        # Add risks if identified
        if form.risks:
            response_data["risks"] = form.risks
        
        return AutoFillResponse(**response_data)
        
    except Exception as e:
        logger.error(f"Autofill processing error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process documents: {str(e)}"
        )


@router.post(
    "/reprocess/{proposal_id}",
    response_model=AutoFillResponse,
    summary="Reprocess autofill from stored attachments",
    description="Re-run LLM extraction on previously stored attachments"
)
async def reprocess_from_attachments(
    proposal_id: UUID,
    attachment_ids: Optional[List[UUID]] = None,
    additional_context: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> AutoFillResponse:
    """
    Re-process autofill using existing proposal attachments.
    
    Args:
        proposal_id: Proposal with attachments
        attachment_ids: Specific attachments to use (optional)
        additional_context: Additional instructions for LLM
    """
    start_time = time.time()
    
    # Initialize services
    attachment_service = AttachmentService(session)
    autofill_service = CapExAutofillService(session)
    context_service = AutofillContextService(session)
    
    try:
        # Get attachments
        if attachment_ids:
            attachments = []
            for att_id in attachment_ids:
                att = await attachment_service.get_attachment(
                    att_id, 
                    UUID(current_user.account_id)
                )
                if att:
                    attachments.append(att)
        else:
            attachments = await attachment_service.list_proposal_attachments(
                proposal_id,
                UUID(current_user.account_id)
            )
        
        if not attachments:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No attachments found for proposal"
            )
        
        # Download and prepare files for processing
        temp_files = []
        for attachment in attachments:
            file_data, filename, mime_type = await attachment_service.download_attachment(
                attachment.id,
                UUID(current_user.account_id)
            )
            
            # Create UploadFile-like object
            from io import BytesIO
            file_obj = BytesIO(file_data)
            file_obj.name = filename
            temp_files.append(file_obj)
        
        # Gather comprehensive context including proposal data
        user_context_dict = {
            "user_id": str(current_user.id),
            "email": current_user.email,
            "account_id": str(current_user.account_id)
        }
        
        full_context = await context_service.gather_full_context(
            user_context=user_context_dict,
            proposal_id=proposal_id,  # This will fetch proposal and its instructions
            attachment_ids=[att.id for att in attachments],
            additional_instructions=additional_context
        )
        
        # Build enhanced context with all available data
        enhanced_context = {
            **user_context_dict,
            "additional_context": additional_context,
            "context_summary": full_context.get("context_summary", ""),
            "proposal_data": full_context.get("existing_proposal", {}),
            "aop_data": full_context.get("aop_project", {}),
            "llm_prompt_enhancement": context_service.format_context_for_llm(full_context)
        }
        
        logger.info(f"Reprocessing with context from: {full_context.get('sources', [])}")
        
        # Process with LLM using enhanced context
        form = await autofill_service.autofill_from_documents(
            files=temp_files,
            user_context=enhanced_context
        )
        
        # Build response
        processing_time_ms = int((time.time() - start_time) * 1000)
        confidences = list(form.confidence_scores.values())
        overall_confidence = sum(confidences) / len(confidences) if confidences else 0
        
        return AutoFillResponse(
            proposal_number=form.proposal_number,
            project_name=form.project_name,
            description=form.description,
            justification=form.justification,
            estimated_cost=form.estimated_cost,
            currency=form.currency,
            timeline=form.timeline,
            vendor=form.vendor,
            confidence_scores={k: round(v * 100, 1) for k, v in form.confidence_scores.items()},
            overall_confidence=round(overall_confidence * 100, 1),
            extraction_method="reprocessed_from_attachments",
            processing_time_ms=processing_time_ms,
            status="success"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Reprocessing error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reprocess attachments: {str(e)}"
        )


def _determine_attachment_type(filename: str, extension: str) -> str:
    """
    Determine attachment type based on filename and extension.
    
    Args:
        filename: Original filename
        extension: File extension
        
    Returns:
        Attachment type string
    """
    filename_lower = filename.lower()
    
    # Check for specific keywords
    if 'quote' in filename_lower or 'quotation' in filename_lower:
        return 'quotation'
    elif 'invoice' in filename_lower:
        return 'invoice'
    elif 'spec' in filename_lower or 'technical' in filename_lower:
        return 'technical_spec'
    elif 'business' in filename_lower or 'case' in filename_lower:
        return 'business_case'
    elif 'approval' in filename_lower:
        return 'approval_doc'
    
    # Check by extension
    elif extension in ['.xls', '.xlsx', '.csv']:
        return 'business_case'  # Likely financial data
    elif extension == '.pdf':
        return 'supporting'  # Generic PDF
    elif extension in ['.doc', '.docx']:
        return 'supporting'  # Generic document
    elif extension in ['.png', '.jpg', '.jpeg']:
        return 'supporting'  # Images
    
    return 'other'


@router.get(
    "/file-limits",
    summary="Get file upload limits",
    description="Returns current file size and count limits"
)
async def get_file_limits():
    """Get current file upload limits and supported types."""
    return {
        "max_file_size_mb": MAX_FILE_SIZE / 1024 / 1024,
        "max_total_size_mb": MAX_TOTAL_SIZE / 1024 / 1024,
        "max_files": MAX_FILES,
        "supported_extensions": list(SUPPORTED_EXTENSIONS),
        "attachment_types": [
            "quotation",
            "invoice", 
            "technical_spec",
            "business_case",
            "approval_doc",
            "supporting",
            "other"
        ]
    }