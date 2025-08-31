"""
CapEx Autofill Router - Migrated to UnifiedHandler

AI-powered document extraction with complete UnifiedHandler integration.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, File, UploadFile, Form, Query, Depends

from api_gateway.dependencies.unified_handler import (
    UnifiedHandler,
    PaginationParams,
    OperationMode,
    IsolationLevel,
    get_handler,
    readonly_handler,
    transactional_handler,
    cached_handler,
    bulk_handler,
    get_pagination
)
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
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Extract proposal information from uploaded documents using AI."""
    
    # Validate file uploads
    if len(files) > 10:  # MAX_FILES_PER_REQUEST
        return handler.error(
            "Too many files. Maximum 10 files allowed per request.",
            "TOO_MANY_FILES",
            400
        )
    
    # Validate form data
    form_data = {
        "proposal_type": proposal_type,
        "aop_id": aop_id,
        "category": category,
        "priority": priority,
        "extract_mode": extract_mode
    }
    
    is_valid, validated_data, errors = handler.validate(
        data=form_data,
        validator=AutofillValidator.validate_autofill_request
    )
    
    if not is_valid:
        return handler.error("Invalid form data", "VALIDATION_ERROR", 422)
    
    # Process files
    file_data = []
    total_size = 0
    
    for file in files:
        # Validate each file
        if not file.filename:
            return handler.error("File must have a name", "INVALID_FILE", 400)
        
        # Check file extension
        allowed_extensions = {'.pdf', '.docx', '.doc', '.txt', '.xlsx', '.xls', '.png', '.jpg', '.jpeg'}
        if not any(file.filename.lower().endswith(ext) for ext in allowed_extensions):
            return handler.error(
                f"Unsupported file type: {file.filename}. Allowed: PDF, Word, Excel, Text, Images",
                "UNSUPPORTED_FILE_TYPE",
                400
            )
        
        # Read file content
        content = await file.read()
        total_size += len(content)
        
        # Check total size limit (50MB)
        if total_size > 50 * 1024 * 1024:
            return handler.error(
                "Total file size exceeds 50MB limit",
                "FILE_SIZE_EXCEEDED",
                400
            )
        
        file_data.append({
            "filename": file.filename,
            "content": content,
            "content_type": file.content_type or "application/octet-stream"
        })
    
    # Process with autofill service
    result = await handler.execute(
        operation=handler.service(CapExAutofillService).extract_from_documents,
        operation_name="autofill_documents",
        with_transaction=True,
        files=file_data,
        **validated_data
    )
    
    return handler.success(
        data=AutofillMapper.to_extraction_result_dict(result),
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
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("proposal.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))  # 5 minutes cache
) -> Dict[str, Any]:
    """Get autofill extraction history."""
    
    filters = {}
    if proposal_type:
        filters["proposal_type"] = proposal_type
    if date_from:
        filters["date_from"] = date_from
    if date_to:
        filters["date_to"] = date_to
    
    return await handler.paginate(
        operation=handler.service(CapExAutofillService).get_extraction_history,
        pagination=pagination,
        mapper=AutofillMapper.to_history_item_dict,
        workspace_id=handler.current_user.workspace_id,
        **filters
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
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get detailed extraction information."""
    
    result = await handler.execute(
        operation=handler.service(CapExAutofillService).get_extraction_details,
        operation_name="get_autofill_details",
        with_cache=True,
        extraction_id=extraction_id
    )
    
    if not result:
        return handler.not_found("Extraction", extraction_id)
    
    return AutofillMapper.to_extraction_detail_dict(result)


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
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Re-process an existing extraction with different parameters."""
    
    form_data = {
        "extract_mode": extract_mode,
        "focus_areas": focus_areas or []
    }
    
    is_valid, validated_data, errors = handler.validate(
        data=form_data,
        validator=AutofillValidator.validate_reprocess_request
    )
    
    if not is_valid:
        return handler.error("Invalid parameters", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(CapExAutofillService).reprocess_extraction,
        operation_name="reprocess_extraction",
        with_transaction=True,
        extraction_id=extraction_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("Extraction", extraction_id)
    
    return handler.success(
        data=AutofillMapper.to_extraction_result_dict(result),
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
    request_data: Dict[str, Any],
    _: bool = Depends(PermissionChecker("proposal.create")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Validate extracted data for proposal creation."""
    
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=AutofillValidator.validate_extracted_proposal_data
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(CapExAutofillService).validate_proposal_data,
        operation_name="validate_extracted_data",
        **validated_data
    )
    
    return handler.success(
        data=result,
        message="Data validation completed"
    )


# ============================================================================
# Get Extraction Templates
# ============================================================================
@router.get(
    "/autofill/templates",
    summary="Get extraction templates",
    description="Get available templates for different proposal types"
)
async def get_extraction_templates(
    proposal_type: Optional[str] = Query(None, description="Filter by proposal type"),
    _: bool = Depends(PermissionChecker("proposal.read")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get available extraction templates."""
    
    result = await handler.execute(
        operation=handler.service(CapExAutofillService).get_extraction_templates,
        operation_name="get_templates",
        with_cache=True,
        proposal_type=proposal_type
    )
    
    return handler.success(
        data=result,
        message="Templates retrieved successfully"
    )


# ============================================================================
# Update Extraction Confidence
# ============================================================================
@router.patch(
    "/autofill/{extraction_id}/feedback",
    summary="Provide extraction feedback",
    description="Provide feedback to improve AI extraction accuracy"
)
async def provide_extraction_feedback(
    extraction_id: UUID,
    feedback_data: Dict[str, Any],
    _: bool = Depends(PermissionChecker("proposal.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Provide feedback on extraction quality."""
    
    is_valid, validated_data, errors = handler.validate(
        data=feedback_data,
        validator=AutofillValidator.validate_extraction_feedback
    )
    
    if not is_valid:
        return handler.error("Invalid feedback data", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(CapExAutofillService).update_extraction_feedback,
        operation_name="update_feedback",
        with_transaction=True,
        extraction_id=extraction_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("Extraction", extraction_id)
    
    return handler.success(
        message="Feedback recorded successfully"
    )


# ============================================================================
# Batch Process Documents
# ============================================================================
@router.post(
    "/autofill/batch",
    summary="Batch process documents",
    description="Process multiple documents in batch for similar proposal types"
)
async def batch_process_documents(
    files: List[UploadFile] = File(...),
    proposal_type: str = Form(...),
    processing_mode: str = Form("parallel", regex="^(parallel|sequential)$"),
    _: bool = Depends(PermissionChecker("proposal.create")),
    handler: UnifiedHandler = Depends(bulk_handler())
) -> Dict[str, Any]:
    """Batch process multiple documents."""
    
    if len(files) > 50:  # Batch limit
        return handler.error(
            "Too many files for batch processing. Maximum 50 files allowed.",
            "BATCH_LIMIT_EXCEEDED",
            400
        )
    
    # Process files
    file_data = []
    for file in files:
        content = await file.read()
        file_data.append({
            "filename": file.filename,
            "content": content,
            "content_type": file.content_type
        })
    
    result = await handler.bulk_execute(
        items=file_data,
        operation=handler.service(CapExAutofillService).extract_from_single_document,
        batch_size=10 if processing_mode == "parallel" else 1,
        parallel=processing_mode == "parallel"
    )
    
    return handler.success(
        data={
            "total_processed": len(result),
            "successful": sum(1 for r in result if r.get("success")),
            "failed": sum(1 for r in result if not r.get("success")),
            "results": [AutofillMapper.to_extraction_result_dict(r) for r in result]
        },
        message="Batch processing completed"
    )