"""
CapEx Autofill Router - Migrated to ServiceHandler

AI-powered document extraction with ServiceHandler integration.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, File, UploadFile, Form, Query, Depends, Body
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.validators.finance.capex.autofill import AutofillValidator
from api_gateway.mappers.finance.capex.autofill import AutofillMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.finance.capex import CapExAutofillService

router = APIRouter(tags=["autofill"])


# ============================================================================
# AI Document Autofill
# ============================================================================
@router.post(
    "/autofill",
    summary="AI Document Autofill",
    description="Extract and structure information from documents using AI"
)
async def autofill_documents(
    files: List[UploadFile] = File(...),
    proposal_type: str = Form(...),
    aop_id: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    priority: Optional[str] = Form("medium"),
    extract_mode: str = Form("comprehensive", regex="^(quick|comprehensive|detailed)$"),
    _: bool = Depends(PermissionChecker("proposal.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Extract proposal information from uploaded documents using AI."""
    
    handler = ServiceHandler(session, current_user)
    
    # Validate file uploads
    if len(files) > 10:  # MAX_FILES_PER_REQUEST
        handler.error_response(
            message="Too many files. Maximum 10 files allowed per request.",
            code="TOO_MANY_FILES",
            status_code=400
        )
    
    # Validate form data
    form_data = {
        "proposal_type": proposal_type,
        "aop_id": aop_id,
        "category": category,
        "priority": priority,
        "extract_mode": extract_mode
    }
    
    is_valid, validated_data, validation_error = AutofillValidator.validate_autofill_request(form_data)
    if not is_valid:
        handler.error_response(
            message=validation_error,
            code="VALIDATION_ERROR",
            status_code=400
        )
    
    # Process files
    file_data = []
    total_size = 0
    
    for file in files:
        # Validate each file
        if not file.filename:
            handler.error_response(
                message="File must have a name",
                code="INVALID_FILE",
                status_code=400
            )
        
        # Check file extension
        allowed_extensions = {'.pdf', '.docx', '.doc', '.txt', '.xlsx', '.xls', '.png', '.jpg', '.jpeg'}
        if not any(file.filename.lower().endswith(ext) for ext in allowed_extensions):
            handler.error_response(
                message=f"Unsupported file type: {file.filename}. Allowed: PDF, Word, Excel, Text, Images",
                code="UNSUPPORTED_FILE_TYPE",
                status_code=400
            )
        
        # Read file content
        content = await file.read()
        total_size += len(content)
        
        # Check total size limit (50MB)
        if total_size > 50 * 1024 * 1024:
            handler.error_response(
                message="Total file size exceeds 50MB limit",
                code="FILE_SIZE_EXCEEDED",
                status_code=400
            )
        
        # Convert bytes to base64 string for the service
        import base64
        if isinstance(content, bytes):
            content_str = base64.b64encode(content).decode('utf-8')
        else:
            content_str = content
        
        file_data.append({
            "filename": file.filename,
            "content": content_str,
            "content_type": file.content_type or "application/octet-stream"
        })
    
    # Process with autofill service
    service_result = await handler.execute_service(
        service_class=CapExAutofillService,
        method_name="extract_from_documents",
        files=file_data,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        user_id=current_user.id,
        **validated_data
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "EXTRACTION_ERROR"
        )
    
    return handler.success_response(
        data=AutofillMapper.to_extraction_result_dict(service_result.data),
        message="Document extraction completed successfully"
    )


# ============================================================================
# Get Autofill History
# ============================================================================
@router.get(
    "/autofill/history",
    summary="Get autofill history",
    description="Get paginated list of previous autofill extractions"
)
async def get_autofill_history(
    proposal_type: Optional[str] = Query(None, description="Filter by proposal type"),
    date_from: Optional[str] = Query(None, description="Filter from date (YYYY-MM-DD)"),
    date_to: Optional[str] = Query(None, description="Filter to date (YYYY-MM-DD)"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get autofill extraction history."""
    
    handler = ServiceHandler(session, current_user)
    
    # Calculate offset
    offset = (page - 1) * page_size
    
    # Build filters
    filters = {}
    if proposal_type:
        filters["proposal_type"] = proposal_type
    if date_from:
        filters["date_from"] = date_from
    if date_to:
        filters["date_to"] = date_to
    
    service_result = await handler.execute_service(
        service_class=CapExAutofillService,
        method_name="get_extraction_history",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        limit=page_size,
        offset=offset,
        **filters
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "HISTORY_ERROR"
        )
    
    # Transform items
    items = []
    for extraction in service_result.data.get("items", []):
        items.append(AutofillMapper.to_history_item_dict(extraction))
    
    total = service_result.data.get("total", 0)
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} extraction records",
        meta={
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            }
        }
    )


# ============================================================================
# Get Autofill Details
# ============================================================================
@router.get(
    "/autofill/{extraction_id}",
    summary="Get autofill extraction details",
    description="Get detailed information about a specific extraction"
)
async def get_autofill_details(
    extraction_id: UUID,
    _: bool = Depends(PermissionChecker("proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get detailed extraction information."""
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=CapExAutofillService,
        method_name="get_extraction_details",
        extraction_id=extraction_id,
        account_id=current_user.account_id
    )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Extraction {extraction_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "GET_ERROR"
            )
    
    return handler.success_response(
        data=AutofillMapper.to_extraction_detail_dict(service_result.data),
        message="Extraction details retrieved"
    )


# ============================================================================
# Re-process Extraction
# ============================================================================
@router.post(
    "/autofill/{extraction_id}/reprocess",
    summary="Re-process extraction",
    description="Re-run AI extraction with different parameters"
)
async def reprocess_extraction(
    extraction_id: UUID,
    extract_mode: str = Form("comprehensive", regex="^(quick|comprehensive|detailed)$"),
    focus_areas: Optional[List[str]] = Form(None, description="Specific areas to focus on"),
    _: bool = Depends(PermissionChecker("proposal.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Re-process an existing extraction with different parameters."""
    
    handler = ServiceHandler(session, current_user)
    
    form_data = {
        "extract_mode": extract_mode,
        "focus_areas": focus_areas or []
    }
    
    is_valid, validated_data, validation_error = AutofillValidator.validate_reprocess_request(form_data)
    if not is_valid:
        handler.error_response(
            message=validation_error,
            code="VALIDATION_ERROR",
            status_code=400
        )
    
    # Execute with service
    service_result = await handler.execute_service(
        service_class=CapExAutofillService,
        method_name="reprocess_extraction",
        extraction_id=extraction_id,
        account_id=current_user.account_id,
        user_id=current_user.id,
        **validated_data
    )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Extraction {extraction_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "REPROCESS_ERROR"
            )
    
    return handler.success_response(
        data=AutofillMapper.to_extraction_result_dict(service_result.data),
        message="Extraction reprocessed successfully"
    )


# ============================================================================
# Validate Extracted Data
# ============================================================================
@router.post(
    "/autofill/validate",
    summary="Validate extracted data",
    description="Validate extracted proposal data before creating proposal"
)
async def validate_extracted_data(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("proposal.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Validate extracted data before proposal creation."""
    
    handler = ServiceHandler(session, current_user)
    
    # Validate the extracted data
    is_valid, validated_data, validation_error = AutofillValidator.validate_extracted_data(request_data)
    if not is_valid:
        handler.error_response(
            message=validation_error,
            code="VALIDATION_ERROR",
            status_code=400
        )
    
    service_result = await handler.execute_service(
        service_class=CapExAutofillService,
        method_name="validate_extracted_data",
        extracted_data=validated_data,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code="VALIDATION_ERROR",
            status_code=422,
            details=service_result.errors
        )
    
    return handler.success_response(
        data=service_result.data,
        message="Data validation successful"
    )


# ============================================================================
# Create Proposal from Extraction
# ============================================================================
@router.post(
    "/autofill/{extraction_id}/create-proposal",
    summary="Create proposal from extraction",
    description="Create a new proposal from extracted data"
)
async def create_proposal_from_extraction(
    extraction_id: UUID,
    adjustments: Optional[Dict[str, Any]] = Body(None, description="Manual adjustments to extracted data"),
    _: bool = Depends(PermissionChecker("proposal.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Create a proposal from extracted data with optional adjustments."""
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with service
    service_result = await handler.execute_service(
        service_class=CapExAutofillService,
        method_name="create_proposal_from_extraction",
        extraction_id=extraction_id,
        adjustments=adjustments or {},
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        created_by=current_user.id
    )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Extraction {extraction_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "CREATE_ERROR"
            )
    
    return handler.success_response(
        data=service_result.data,
        message="Proposal created successfully from extraction",
        status_code=201
    )


# ============================================================================
# Get AI Suggestions
# ============================================================================
@router.post(
    "/autofill/suggestions",
    summary="Get AI suggestions",
    description="Get AI-powered suggestions for proposal fields"
)
async def get_ai_suggestions(
    context: Dict[str, Any] = Body(..., description="Context for generating suggestions"),
    fields: List[str] = Body(..., description="Fields to generate suggestions for"),
    _: bool = Depends(PermissionChecker("proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get AI suggestions for specific proposal fields based on context."""
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=CapExAutofillService,
        method_name="get_field_suggestions",
        context=context,
        fields=fields,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SUGGESTION_ERROR"
        )
    
    return handler.success_response(
        data=service_result.data,
        message="Suggestions generated successfully"
    )


# ============================================================================
# Get Extraction Templates
# ============================================================================
@router.get(
    "/autofill/templates",
    summary="Get extraction templates",
    description="Get available templates for different document types"
)
async def get_extraction_templates(
    document_type: Optional[str] = Query(None, description="Filter by document type"),
    _: bool = Depends(PermissionChecker("proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get available extraction templates for different document types."""
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=CapExAutofillService,
        method_name="get_extraction_templates",
        document_type=document_type,
        account_id=current_user.account_id
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "TEMPLATE_ERROR"
        )
    
    return handler.success_response(
        data=service_result.data,
        message="Templates retrieved successfully"
    )