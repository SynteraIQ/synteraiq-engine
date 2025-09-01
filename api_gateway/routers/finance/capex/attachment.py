"""
Attachment Router - Migrated to UnifiedHandler

File serving and attachment management with UnifiedHandler integration.
"""

import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List
from uuid import UUID
from fastapi import APIRouter, File, UploadFile, Form, Query, Depends, HTTPException
from fastapi.responses import FileResponse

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
from api_gateway.validators.finance.capex.attachment import AttachmentValidator
from api_gateway.mappers.finance.capex.attachment import AttachmentMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.finance.capex.attachment_service import AttachmentService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/attachments", tags=["attachments"])


# ============================================================================
# Download Attachment
# ============================================================================
@router.get("/{attachment_id}/download")
async def download_attachment(
    attachment_id: UUID,
    _: bool = Depends(PermissionChecker("attachment.read")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> FileResponse:
    """Download an attachment file."""
    
    result = await handler.execute(
        operation=handler.service(AttachmentService).get_attachment_file,
        operation_name="download_attachment",
        with_cache=True,
        attachment_id=attachment_id,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id
    )
    
    if not result:
        raise HTTPException(
            status_code=404,
            detail={"message": "Attachment not found", "code": "NOT_FOUND"}
        )
    
    file_path = result.get("file_path")
    filename = result.get("filename", "attachment")
    content_type = result.get("content_type", "application/octet-stream")
    
    if not os.path.exists(file_path):
        raise HTTPException(
            status_code=404,
            detail={"message": "File not found on disk", "code": "FILE_NOT_FOUND"}
        )
    
    return FileResponse(
        path=file_path,
        filename=filename,
        media_type=content_type
    )


# ============================================================================
# Get Attachment Info
# ============================================================================
@router.get("/{attachment_id}")
async def get_attachment_info(
    attachment_id: UUID,
    _: bool = Depends(PermissionChecker("attachment.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))  # 5 minutes cache
) -> Dict[str, Any]:
    """Get attachment metadata without downloading the file."""
    
    result = await handler.execute(
        operation=handler.service(AttachmentService).get_attachment_info,
        operation_name="get_attachment_info",
        with_cache=True,
        attachment_id=attachment_id,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id
    )
    
    if not result:
        return handler.not_found("Attachment", attachment_id)
    
    return AttachmentMapper.to_attachment_info_dict(result)


# ============================================================================
# List Attachments
# ============================================================================
@router.get("")
async def list_attachments(
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    entity_id: Optional[UUID] = Query(None, description="Filter by entity ID"),
    file_type: Optional[str] = Query(None, description="Filter by file type"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("attachment.read")),
    handler: UnifiedHandler = Depends(cached_handler(60))  # 1 minute cache
) -> Dict[str, Any]:
    """List attachments with pagination and filtering."""
    
    filters = {}
    if entity_type:
        filters["entity_type"] = entity_type
    if entity_id:
        filters["entity_id"] = entity_id
    if file_type:
        filters["file_type"] = file_type
    
    return await handler.paginate(
        operation=handler.service(AttachmentService).list_attachments,
        pagination=pagination,
        mapper=AttachmentMapper.to_attachment_list_item,
        workspace_id=handler.current_user.workspace_id,
        **filters
    )


# ============================================================================
# Upload Attachment
# ============================================================================
@router.post("")
async def upload_attachment(
    file: UploadFile = File(...),
    entity_type: str = Form(...),
    entity_id: UUID = Form(...),
    description: Optional[str] = Form(None),
    category: Optional[str] = Form("document"),
    _: bool = Depends(PermissionChecker("attachment.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Upload a new attachment."""
    
    # Validate file
    if not file.filename:
        return handler.error("File must have a filename", "INVALID_FILE", 400)
    
    # Check file size (10MB limit)
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        return handler.error("File size exceeds 10MB limit", "FILE_TOO_LARGE", 400)
    
    # Validate form data
    form_data = {
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "description": description,
        "category": category,
        "filename": file.filename,
        "content_type": file.content_type
    }
    
    is_valid, validated_data, errors = handler.validate(
        data=form_data,
        validator=AttachmentValidator.validate_upload_attachment
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    # Upload file
    result = await handler.execute(
        operation=handler.service(AttachmentService).upload_attachment,
        operation_name="upload_attachment",
        with_transaction=True,
        file_content=content,
        **validated_data
    )
    
    return handler.success(
        data=AttachmentMapper.to_attachment_info_dict(result),
        message="File uploaded successfully"
    )


# ============================================================================
# Upload Multiple Attachments
# ============================================================================
@router.post("/bulk")
async def upload_multiple_attachments(
    files: List[UploadFile] = File(...),
    entity_type: str = Form(...),
    entity_id: UUID = Form(...),
    category: Optional[str] = Form("document"),
    _: bool = Depends(PermissionChecker("attachment.create")),
    handler: UnifiedHandler = Depends(bulk_handler())
) -> Dict[str, Any]:
    """Upload multiple attachments for an entity."""
    
    if len(files) > 20:
        return handler.error("Too many files. Maximum 20 files allowed.", "TOO_MANY_FILES", 400)
    
    # Process files
    file_data = []
    total_size = 0
    
    for file in files:
        if not file.filename:
            return handler.error(f"All files must have filenames", "INVALID_FILE", 400)
        
        content = await file.read()
        total_size += len(content)
        
        if total_size > 100 * 1024 * 1024:  # 100MB total limit
            return handler.error("Total file size exceeds 100MB limit", "TOTAL_SIZE_EXCEEDED", 400)
        
        file_data.append({
            "filename": file.filename,
            "content": content,
            "content_type": file.content_type,
            "entity_type": entity_type,
            "entity_id": str(entity_id),
            "category": category
        })
    
    # Upload files in bulk
    results = await handler.bulk_execute(
        items=file_data,
        operation=handler.service(AttachmentService).upload_single_attachment,
        batch_size=5,
        parallel=True
    )
    
    successful = [r for r in results if r.get("success")]
    failed = [r for r in results if not r.get("success")]
    
    return handler.success(
        data={
            "uploaded": len(successful),
            "failed": len(failed),
            "attachments": [AttachmentMapper.to_attachment_info_dict(r) for r in successful],
            "errors": [r.get("error") for r in failed]
        },
        message=f"Uploaded {len(successful)} of {len(files)} files successfully"
    )


# ============================================================================
# Update Attachment
# ============================================================================
@router.patch("/{attachment_id}")
async def update_attachment(
    attachment_id: UUID,
    request_data: Dict[str, Any],
    _: bool = Depends(PermissionChecker("attachment.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update attachment metadata."""
    
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=AttachmentValidator.validate_update_attachment
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(AttachmentService).update_attachment,
        operation_name="update_attachment",
        with_transaction=True,
        attachment_id=attachment_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("Attachment", attachment_id)
    
    return handler.success(
        data=AttachmentMapper.to_attachment_info_dict(result),
        message="Attachment updated successfully"
    )


# ============================================================================
# Delete Attachment
# ============================================================================
@router.delete("/{attachment_id}")
async def delete_attachment(
    attachment_id: UUID,
    permanent: bool = Query(False, description="Permanently delete file from disk"),
    _: bool = Depends(PermissionChecker("attachment.delete")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Delete an attachment."""
    
    result = await handler.execute(
        operation=handler.service(AttachmentService).delete_attachment,
        operation_name="delete_attachment",
        with_transaction=True,
        attachment_id=attachment_id,
        permanent=permanent
    )
    
    if not result:
        return handler.not_found("Attachment", attachment_id)
    
    return handler.success(
        message="Attachment deleted successfully"
    )


# ============================================================================
# Get Attachment Statistics
# ============================================================================
@router.get("/statistics/summary")
async def get_attachment_statistics(
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    _: bool = Depends(PermissionChecker("attachment.analytics")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get attachment statistics and usage metrics."""
    
    result = await handler.execute(
        operation=handler.service(AttachmentService).get_attachment_statistics,
        operation_name="get_attachment_statistics",
        with_cache=True,
        workspace_id=handler.current_user.workspace_id,
        entity_type=entity_type,
        days=days
    )
    
    return handler.success(
        data=result,
        message="Statistics retrieved successfully"
    )


# ============================================================================
# Cleanup Orphaned Attachments
# ============================================================================
@router.post("/cleanup/orphaned")
async def cleanup_orphaned_attachments(
    dry_run: bool = Query(True, description="Only simulate cleanup without deletion"),
    _: bool = Depends(PermissionChecker("attachment.admin")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Clean up orphaned attachments that are no longer referenced."""
    
    result = await handler.execute(
        operation=handler.service(AttachmentService).cleanup_orphaned_attachments,
        operation_name="cleanup_orphaned",
        with_transaction=not dry_run,
        workspace_id=handler.current_user.workspace_id,
        dry_run=dry_run
    )
    
    return handler.success(
        data=result,
        message="Cleanup completed successfully" if not dry_run else "Cleanup simulation completed"
    )