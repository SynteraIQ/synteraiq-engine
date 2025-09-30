"""
Attachment Router - Migrated to ServiceHandler

File serving and attachment management with ServiceHandler integration.
"""

import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List
from uuid import UUID
from fastapi import APIRouter, File, UploadFile, Form, Query, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.validators.finance.capex.attachment import AttachmentValidator
from api_gateway.mappers.finance.capex.attachment import AttachmentMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.finance.capex.attachment_service import AttachmentService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/attachments", tags=["attachments"])


# ============================================================================
# Helper Functions for Consistent Data Transformation
# ============================================================================
def transform_attachment_to_response(attachment: Any) -> Dict[str, Any]:
    """Transform attachment entity to response with consistent enrichment."""
    return AttachmentMapper.to_attachment_dict(attachment)


def transform_attachments_to_response(attachments: List[Any]) -> List[Dict[str, Any]]:
    """Transform multiple attachment entities to response list."""
    return [transform_attachment_to_response(attachment) for attachment in attachments]


# ============================================================================
# Download Attachment
# ============================================================================
@router.get("/{attachment_id}/download")
async def download_attachment(
    attachment_id: UUID,
    _: bool = Depends(PermissionChecker("capex.attachment.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> FileResponse:
    """Download an attachment file."""

    handler = ServiceHandler(session, current_user)
    if not current_user.workspace_id:
        return handler.error_response(
            message="Workspace context is required for ProductIQ endpoints",
            code="WORKSPACE_REQUIRED",
            status_code=400
        )

    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="get_attachment_file",
        attachment_id=attachment_id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        raise HTTPException(
            status_code=404,
            detail={"message": "Attachment not found", "code": "NOT_FOUND"}
        )

    file_path = service_result.data.get("file_path")
    filename = service_result.data.get("filename", "attachment")
    content_type = service_result.data.get("content_type", "application/octet-stream")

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
    _: bool = Depends(PermissionChecker("capex.attachment.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get attachment metadata without downloading the file."""

    handler = ServiceHandler(session, current_user)
    if not current_user.workspace_id:
        return handler.error_response(
            message="Workspace context is required for ProductIQ endpoints",
            code="WORKSPACE_REQUIRED",
            status_code=400
        )

    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="get_attachment",
        attachment_id=attachment_id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        handler.error_response(
            message=f"Attachment {attachment_id} not found",
            code="NOT_FOUND",
            status_code=404
        )

    return handler.success_response(
        data=transform_attachment_to_response(service_result.data),
        message="Attachment info retrieved"
    )


# ============================================================================
# List Attachments
# ============================================================================
@router.get("")
async def list_attachments(
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    entity_id: Optional[UUID] = Query(None, description="Filter by entity ID"),
    file_type: Optional[str] = Query(None, description="Filter by file type"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("capex.attachment.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List attachments with pagination and filtering."""

    handler = ServiceHandler(session, current_user)
    if not current_user.workspace_id:
        return handler.error_response(
            message="Workspace context is required for ProductIQ endpoints",
            code="WORKSPACE_REQUIRED",
            status_code=400
        )

    # Build filters
    filters = {}
    if entity_type:
        filters["entity_type"] = entity_type
    if entity_id:
        filters["entity_id"] = entity_id
    if file_type:
        filters["file_type"] = file_type

    # Calculate offset
    offset = (page - 1) * page_size

    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="list_attachments_paginated",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        limit=page_size,
        offset=offset,
        **filters
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR"
        )

    # Transform items
    items = []
    for attachment in service_result.data.get("items", []):
        items.append(transform_attachment_to_response(attachment))

    total = service_result.data.get("total", 0)
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1

    return handler.success_response(
        data=items,
        message=f"Found {len(items)} attachments",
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
# Upload Attachment
# ============================================================================
@router.post("")
async def upload_attachment(
    file: UploadFile = File(...),
    entity_type: str = Form(...),
    entity_id: UUID = Form(...),
    description: Optional[str] = Form(None),
    category: Optional[str] = Form("document"),
    _: bool = Depends(PermissionChecker("capex.attachment.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Upload a new attachment."""

    handler = ServiceHandler(session, current_user)

    # Validate file
    if not file.filename:
        handler.error_response(
            message="File must have a filename",
            code="INVALID_FILE",
            status_code=400
        )

    # Check file size (10MB limit)
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        handler.error_response(
            message="File size exceeds 10MB limit",
            code="FILE_TOO_LARGE",
            status_code=400
        )

    # Reset file position for service to read
    await file.seek(0)

    # Validate form data
    form_data = {
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "description": description,
        "category": category,
        "filename": file.filename,
        "content_type": file.content_type
    }

    validated_data = AttachmentValidator.validate_upload_attachment(form_data)

    # Upload file (session already manages transaction via dependency)
    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="upload_attachment",
        file=file,
        proposal_id=entity_id if entity_type == "CapExProposal" else None,
        uploaded_by=current_user.id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        description=description,
        category=category
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "UPLOAD_ERROR"
        )

    return handler.success_response(
        data=transform_attachment_to_response(service_result.data),
        message="File uploaded successfully",
        status_code=201
    )


# ============================================================================
# Upload Multiple Attachments
# ============================================================================
@router.post("/bulk")
async def upload_multiple_attachments(
    files: List[UploadFile] = File(...),
    entity_type: str = Form(...),
    entity_id: UUID = Form(...),
    _: bool = Depends(PermissionChecker("capex.attachment.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Upload multiple attachments at once."""

    handler = ServiceHandler(session, current_user)

    # Validate files
    if not files:
        handler.error_response(
            message="No files provided",
            code="NO_FILES",
            status_code=400
        )

    if len(files) > 10:
        handler.error_response(
            message="Maximum 10 files allowed at once",
            code="TOO_MANY_FILES",
            status_code=400
        )

    uploaded = []
    failed = []

    # Process files (session already manages transaction via dependency)
    for upload_file in files:
            if not upload_file.filename:
                failed.append({
                    "filename": "unknown",
                    "error": "File must have a filename"
                })
                continue

            # Check file size
            content = await upload_file.read()
            if len(content) > 10 * 1024 * 1024:
                failed.append({
                    "filename": upload_file.filename,
                    "error": "File size exceeds 10MB limit"
                })
                continue

            # Reset file position
            await upload_file.seek(0)

            # Upload file
            service_result = await handler.execute_service(
                service_class=AttachmentService,
                method_name="upload_attachment",
                file=upload_file,
                proposal_id=entity_id if entity_type == "CapExProposal" else None,
                uploaded_by=current_user.id,
                account_id=current_user.account_id,
                workspace_id=current_user.workspace_id,
                description=f"Bulk upload: {upload_file.filename}"
            )

            if service_result.success:
                uploaded.append(transform_attachment_to_response(service_result.data))
            else:
                failed.append({
                    "filename": upload_file.filename,
                    "error": service_result.message
                })

    return handler.success_response(
        data={
            "uploaded": uploaded,
            "failed": failed,
            "total_uploaded": len(uploaded),
            "total_failed": len(failed)
        },
        message=f"Uploaded {len(uploaded)} files successfully"
    )


# ============================================================================
# Delete Attachment
# ============================================================================
@router.delete("/{attachment_id}")
async def delete_attachment(
    attachment_id: UUID,
    _: bool = Depends(PermissionChecker("capex.attachment.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Delete an attachment."""

    handler = ServiceHandler(session, current_user)

    # Execute deletion (session already manages transaction via dependency)
    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="delete_attachment",
        attachment_id=attachment_id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        deleted_by=current_user.id
    )

    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Attachment {attachment_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "DELETE_ERROR"
            )

    return handler.success_response(
        message="Attachment deleted successfully"
    )


# ============================================================================
# Get Attachment Analysis (AI Processing)
# ============================================================================
@router.get("/{attachment_id}/analysis")
async def get_attachment_analysis(
    attachment_id: UUID,
    _: bool = Depends(PermissionChecker("capex.attachment.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get AI analysis of an attachment."""

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="get_attachment_analysis",
        attachment_id=attachment_id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Attachment {attachment_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "ANALYSIS_ERROR"
            )

    return handler.success_response(
        data=service_result.data,
        message="Analysis retrieved successfully"
    )
