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
from api_gateway.dependencies.context_resolver import resolve_context, ResolvedContext
from core_platform.db.async_session import get_async_session
from api_gateway.validators.finance.capex.attachment import AttachmentValidator
from api_gateway.mappers.finance.capex.attachment import AttachmentMapper
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.utils.pagination_helper import build_paginated_response

from core_platform.services.finance.capex import AttachmentService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/playbooks/{playbook_slug}/attachments", tags=["attachments"])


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
# Download Attachment (Presigned URL or Direct Download)
# ============================================================================
@router.get("/{attachment_id}/download")
async def download_attachment(
    attachment_id: UUID,
    expiration: Optional[int] = Query(3600, ge=300, le=86400, description="URL expiration in seconds (5 min - 24 hours)"),
    # Authentication only - READ is public to all authenticated users
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Download an attachment file or get a presigned URL.

    For S3-stored files, returns a JSON response with a presigned download URL.
    For locally-stored files, returns the file directly via FileResponse.

    Response (S3):
        {
            "download_url": "https://s3.amazonaws.com/...",
            "filename": "document.pdf",
            "content_type": "application/pdf",
            "file_size": 12345,
            "expires_in": 3600,
            "storage_type": "s3"
        }

    Response (Local): FileResponse with binary content
    """

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=AttachmentService,
        method_name="generate_download_url",
        attachment_id=attachment_id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        expiration=expiration
    )

    if not service_result.success:
        error_code = service_result.errors[0] if service_result.errors else "DOWNLOAD_ERROR"
        status_code = 404 if error_code in ["ATTACHMENT_NOT_FOUND", "FILE_NOT_FOUND"] else 403 if error_code == "UNAUTHORIZED" else 500
        raise HTTPException(
            status_code=status_code,
            detail={"message": service_result.message, "code": error_code}
        )

    storage_type = service_result.data.get("storage_type")

    # For S3 files, return presigned URL in JSON
    if storage_type == "s3":
        return AttachmentMapper.to_presigned_url_dict({
            "download_url": service_result.data.get("download_url"),
            "filename": service_result.data.get("filename"),
            "content_type": service_result.data.get("content_type"),
            "file_size": service_result.data.get("file_size"),
            "expires_in_seconds": service_result.data.get("expires_in", expiration),
            "storage_type": "s3"
        })

    # For local files, return FileResponse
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
    # Authentication only - READ is public to all authenticated users
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get attachment metadata without downloading the file."""

    handler = ServiceHandler(session, current_user)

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
    # Authentication only - READ is public to all authenticated users
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List attachments with pagination and filtering."""

    handler = ServiceHandler(session, current_user)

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

    return build_paginated_response(
        handler=handler,
        data=items,
        message=f"Found {len(items)} attachments",
        page=page,
        page_size=page_size,
        total=total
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
    # Authentication only - READ is public to all authenticated users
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
