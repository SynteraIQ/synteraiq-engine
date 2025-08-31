"""
Attachment File Serving Router

Serves uploaded attachment files for download/viewing.
"""

import os
import logging
from pathlib import Path
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, HTTPException, status, Depends
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.finance.capex.attachment_service import AttachmentService
from api_gateway.dependencies.auth import get_current_user, CurrentUser

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/attachments", tags=["attachments"])


@router.get("/{attachment_id}/download")
async def download_attachment(
    attachment_id: str,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> FileResponse:
    """
    Download an attachment file.
    
    Args:
        attachment_id: The attachment ID
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        FileResponse with the attachment file
    """
    try:
        # Get attachment details from database
        attachment_service = AttachmentService(session)
        result = await attachment_service.get_attachment(
            attachment_id=UUID(attachment_id),
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id
        )
        
        if not result.success or not result.data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attachment not found"
            )
        
        attachment = result.data
        
        # Check if file exists on filesystem
        if not attachment.file_path or not os.path.exists(attachment.file_path):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found on filesystem"
            )
        
        # Return file for download
        return FileResponse(
            path=str(attachment.file_path),
            filename=str(attachment.file_name),
            media_type=str(attachment.file_type)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error downloading attachment {attachment_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to download attachment"
        )


@router.get("/{attachment_id}/view")
async def view_attachment(
    attachment_id: str,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> FileResponse:
    """
    View an attachment file in browser (for images, PDFs, etc.).
    
    Args:
        attachment_id: The attachment ID
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        FileResponse with the attachment file for viewing
    """
    try:
        # Get attachment details from database
        attachment_service = AttachmentService(session)
        result = await attachment_service.get_attachment(
            attachment_id=UUID(attachment_id),
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id
        )
        
        if not result.success or not result.data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attachment not found"
            )
        
        attachment = result.data
        
        # Check if file exists on filesystem
        if not attachment.file_path or not os.path.exists(attachment.file_path):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found on filesystem"
            )
        
        # Return file for viewing (inline)
        return FileResponse(
            path=str(attachment.file_path),
            media_type=str(attachment.file_type),
            headers={"Content-Disposition": "inline"}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error viewing attachment {attachment_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to view attachment"
        )
