"""
CapEx Autofill Router - Clean Architecture Implementation

Clean architecture pattern:
Router → Service → AI Processing
- No Pydantic models in router signatures
- All business logic in service layer
- Uses Dict[str, Any] for request/response
- Validator handles contract validation
- Mapper transforms service results
"""

import time
import logging
from typing import Dict, Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile, Form, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.common import get_request_id
from api_gateway.utils.security import validate_file_upload, sanitize_html
from api_gateway.validators.finance.capex import AutofillValidator
from api_gateway.mappers.finance.capex.autofill import AutofillMapper
from api_gateway.constants import MAX_FILES_PER_REQUEST

from core_platform.db import get_async_db as get_async_session
from core_platform.services.finance.capex import CapExAutofillService
from core_platform.services.core.rbac_service import RbacService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["autofill"])


@router.post(
    "/autofill",
    summary="AI Document Autofill",
    description="Extract and structure information from documents using AI"
)
async def autofill(
    files: List[UploadFile] = File(...),
    proposal_type: str = Form(...),
    aop_id: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    priority: Optional[str] = Form("medium"),
    additional_context: Optional[str] = Form(None),
    field: Optional[str] = Form(None),
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    AI-powered document autofill for CapEx proposals.
    
    Clean architecture implementation:
    - Router handles HTTP concerns only
    - Validator validates input
    - Service processes documents
    - Mapper transforms results
    """
    start_time = time.time()
    
    logger.info(
        f"Autofill request from {current_user.email} with {len(files)} files",
        extra={"request_id": request_id, "user_id": str(current_user.id)}
    )
    
    # Validate number of files
    if len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": f"Too many files. Maximum {MAX_FILES_PER_REQUEST} allowed",
                "code": "TOO_MANY_FILES",
                "max_files": MAX_FILES_PER_REQUEST
            }
        )
    
    # Validate each uploaded file
    validated_files = []
    for file in files:
        validated_file = await validate_file_upload(file, required=True)
        if validated_file:
            validated_files.append(validated_file)
            logger.info(
                f"Processing file: {validated_file.filename}",
                extra={"request_id": request_id}
            )
    
    # Sanitize additional context if provided
    if additional_context:
        additional_context = sanitize_html(additional_context)
    
    # Check permissions
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.create"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": f"Access denied. {message}",
                "code": "PERMISSION_DENIED"
            }
        )
    
    # Validate file constraints (already validated above, but check business rules)
    is_valid, error_msg = AutofillValidator.validate_file_constraints(validated_files)
    if not is_valid:
        logger.warning(
            f"File validation failed: {error_msg}",
            extra={"request_id": request_id}
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": error_msg,
                "code": "FILE_VALIDATION_ERROR"
            }
        )
    
    # Validate request data
    request_data = {
        "proposal_type": proposal_type,
        "aop_id": aop_id,
        "category": category,
        "priority": priority,
        "additional_context": additional_context,
        "field": field
    }
    
    is_valid, validated_data, error_msg = AutofillValidator.validate_autofill_request(request_data)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": f"Validation error: {error_msg}",
                "code": "VALIDATION_ERROR"
            }
        )
    
    # Build user context
    user_context = {
        "user_id": str(current_user.id),
        "account_id": str(current_user.account_id),
        "workspace_id": str(current_user.workspace_id),
        "department": getattr(current_user, 'department', None),
        "role": getattr(current_user, 'role', None)
    }
    
    try:
        logger.info(f"🔍 Autofill Request Started - Processing {len(files)} files")
        logger.info(f"📋 Request context: proposal_type={proposal_type}, category={category}, priority={priority}, field={field}")
        
        # Process documents through service
        service = CapExAutofillService(session=session)
        
        # Convert files to service format
        documents = await _prepare_documents_for_service(files, additional_context)
        
        # Determine target fields
        target_fields = [field] if field else None
        
        # Process through service
        result = await service.autofill_with_confidence(
            documents=documents,
            existing_data=validated_data,
            target_fields=target_fields,
            user_context=user_context
        )
        
        # Calculate processing time
        processing_time_ms = int((time.time() - start_time) * 1000)
        
        # Transform result using mapper
        if field:
            response_data = AutofillMapper.to_field_specific_response(
                extracted_fields=result,
                metadata=result.get('metadata', {}),
                processing_time_ms=processing_time_ms,
                requested_field=field
            )
        else:
            response_data = AutofillMapper.to_autofill_response(
                extracted_fields=result,
                metadata=result.get('metadata', {}),
                processing_time_ms=processing_time_ms
            )
        
        logger.info(f"📊 Extraction completed in {processing_time_ms}ms")
        logger.info(f"📈 Overall confidence: {response_data.get('overall_confidence', 0)}%")
        
        return response_data
        
    except Exception as e:
        logger.error(f"Autofill processing error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to process documents",
                "code": "PROCESSING_ERROR"
            }
        )


# Private helper functions

async def _prepare_documents_for_service(
    files: List[UploadFile],
    additional_context: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Prepare uploaded files for service processing.
    
    Args:
        files: List of uploaded files
        additional_context: Optional additional context
        
    Returns:
        List of document dictionaries for service
    """
    documents = []
    
    for i, file in enumerate(files, 1):
        logger.info(f"📄 Processing file {i}/{len(files)}: {file.filename} (type: {file.content_type}, size: {file.size} bytes)")
        
        # Read file content
        content = await file.read()
        await file.seek(0)  # Reset file pointer
        
        # Process content based on file type
        decoded_content = await _process_file_content(content, file)
        
        documents.append({
            'content': decoded_content,
            'filename': file.filename,
            'content_type': file.content_type or 'application/octet-stream'
        })
    
    # Add additional context as document if provided
    if additional_context:
        logger.info(f"📝 Adding additional_context as document for processing")
        documents.append({
            'content': f"User provided context:\n{additional_context}",
            'filename': 'additional_context.txt',
            'content_type': 'text/plain'
        })
    
    return documents


async def _process_file_content(content: bytes, file: UploadFile) -> str:
    """
    Process file content based on file type.
    
    Args:
        content: Raw file content
        file: UploadFile object
        
    Returns:
        Processed content as string
    """
    if not isinstance(content, bytes):
        return content
    
    # Check if it's a DOCX file
    is_docx = False
    if file.content_type and 'wordprocessingml' in file.content_type.lower():
        is_docx = True
    elif file.filename.lower().endswith('.docx'):
        is_docx = True
    
    if is_docx:
        return await _extract_docx_content(content, file.filename)
    else:
        return await _extract_text_content(content, file.filename)


async def _extract_docx_content(content: bytes, filename: str) -> str:
    """Extract text content from DOCX files"""
    try:
        from io import BytesIO
        import docx
        
        # Load DOCX from bytes
        doc = docx.Document(BytesIO(content))
        
        # Extract all text from paragraphs
        texts = []
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                texts.append(paragraph.text.strip())
        
        # Also extract text from tables
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        texts.append(cell.text.strip())
        
        decoded_content = '\n'.join(texts)
        logger.info(f"✅ Extracted {len(decoded_content)} chars from DOCX file using python-docx")
        return decoded_content
        
    except Exception as e:
        logger.error(f"Failed to extract text from DOCX: {e}")
        
        # Fallback to base64 for binary files
        import base64
        logger.warning(f"📦 Falling back to base64 encoding for {filename}")
        return base64.b64encode(content).decode('ascii')


async def _extract_text_content(content: bytes, filename: str) -> str:
    """Extract text content from non-DOCX files"""
    try:
        # Try UTF-8 decoding for text files
        decoded_content = content.decode('utf-8')
        logger.info(f"✅ Successfully decoded {filename} as UTF-8 text ({len(decoded_content)} chars)")
        return decoded_content
        
    except UnicodeDecodeError:
        # For binary files, use base64 encoding
        import base64
        decoded_content = base64.b64encode(content).decode('ascii')
        logger.info(f"📦 Encoded {filename} as base64 (binary file)")
        return decoded_content