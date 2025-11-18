# api_gateway/routers/finance/capex/autofill.py
"""
CapEx Autofill Router - AI-powered document extraction and form filling.
"""

import time
import logging
from pathlib import Path
from typing import Optional, List

from fastapi import APIRouter, Depends, File, UploadFile, Form, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db import get_async_db as get_async_session
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.context_resolver import resolve_context, ResolvedContext
from core_platform.services.finance.capex import CapExAutofillService

# Import contracts
from api_gateway.contracts.v1.finance.capex.autofill import (
    AutoFillRequest,
    AutoFillResponse
)
from api_gateway.contracts.v1.base import UserContext
from api_gateway.contracts.v1.enums import ProposalType
from api_gateway.contracts.v1.base import ErrorResponse
from datetime import datetime

from ai_platform.core.document_ingestion import DocumentIngestionService


logger = logging.getLogger(__name__)

# Supported file formats for autofill
SUPPORTED_FORMATS = {
    "application/pdf": "PDF",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "DOCX",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "XLSX",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "PPTX",
    "text/plain": "TXT",
}

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".pptx", ".txt"}


async def get_document_ingestion_service() -> DocumentIngestionService:
    return DocumentIngestionService()

router = APIRouter(
    prefix="/playbooks/{playbook_slug}/autofill",
    tags=["autofill"],
)

# Single endpoint
@router.post(
    "",
    response_model=AutoFillResponse,
    summary="AI Document Autofill",
    description="Extract proposal data from documents using AI. Requires proposal creation permission. Uses path-based routing: /playbooks/{playbook_slug}/autofill",
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        500: {"model": ErrorResponse}
    }
)
async def autofill(
    ctx: ResolvedContext = Depends(resolve_context),
    files: List[UploadFile] = File(...),
    proposal_type: ProposalType = Form(...),
    aop_id: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    priority: Optional[str] = Form("medium"),
    additional_context: Optional[str] = Form(None),
    field: Optional[str] = Form(None),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    document_ingestion_service: DocumentIngestionService = Depends(get_document_ingestion_service),
) -> AutoFillResponse:
    """
    Autofill CapEx form from uploaded documents.

    Args:
        files: Documents to process (PDF, Word, Excel) - can be multiple files
        proposal_type: Type of proposal (budgeted/unbudgeted)
        aop_id: AOP project ID (required for budgeted proposals)
        category: Project category
        priority: Priority level (high/medium/low)
        additional_context: Optional context or instructions
        field: Optional specific field to autofill (if provided, only this field will be extracted)
    """


    start_time = time.time()

    # Helper function to clean up files
    async def cleanup_files(file_list: List[UploadFile]) -> None:
        """Close and clean up all uploaded files."""
        for file in file_list:
            try:
                await file.close()
            except Exception as cleanup_error:
                logger.warning(f"Error closing file {file.filename if file.filename else 'unknown'}: {cleanup_error}")

    # Validate number of files (max 10)
    if len(files) > 10:
        await cleanup_files(files)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 10 files allowed"
        )

    # Validate total file size (max 100MB combined)
    total_size = sum(file.size for file in files if file.size)
    if total_size > 100 * 1024 * 1024:
        await cleanup_files(files)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Combined file size exceeds 100MB limit"
        )

    # EARLY FILE TYPE VALIDATION - reject unsupported formats before processing
    for file in files:
        filename = file.filename or "unknown"
        content_type = file.content_type or ""

        # Check file extension
        file_ext = Path(filename).suffix.lower()
        if file_ext not in SUPPORTED_EXTENSIONS:
            await cleanup_files(files)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Unsupported file type: {filename}. "
                    f"Supported formats: PDF (.pdf), DOCX (.docx), XLSX (.xlsx), PPTX (.pptx), TXT (.txt). "
                    f"Please convert your file to one of these formats."
                )
            )

        # Check content type if provided (optional check - extension is primary)
        if content_type and content_type not in SUPPORTED_FORMATS:
            logger.warning(
                f"Content type mismatch for {filename}: {content_type} (extension: {file_ext})"
            )
            # Don't reject based on content type alone (browsers can misreport)
            # Extension check is the primary validation

    # Validate request data using contract
    try:
        request_data = AutoFillRequest(
            proposal_type=proposal_type,
            aop_id=aop_id,
            category=category,
            priority=priority,
            additional_context=additional_context,
            field=field
        )
    except ValueError as e:
        await cleanup_files(files)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

    # Build user context
    user_context = UserContext(
        user_id=str(current_user.id),
        account_id=str(current_user.account_id),
        workspace_id=str(current_user.workspace_id),
        department=getattr(current_user, 'department', None),
        role=getattr(current_user, 'role', None)
    )

    # Initialize service (without passing session - it will create its own LLM client)
    service = CapExAutofillService()

    # Ensure files are cleaned up on error
    try:
        logger.info(f"🔍 Autofill Request Started - Processing {len(files)} files")
        logger.info(f"📋 Request context: proposal_type={proposal_type}, category={category}, priority={priority}, field={field}")

        # Normalize documents via shared ingestion service
        # This enforces structure extraction - will raise ValueError if extraction fails
        try:
            documents_payloads = await document_ingestion_service.normalize(
                files=files,
                additional_context=additional_context,
            )
        except ValueError as e:
            # Structure extraction failed - provide clear error message
            # Clean up files before raising error
            await cleanup_files(files)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(e)
            ) from e
        for payload in documents_payloads:
            logger.info("📝 Raw text preview for %s: %s...", payload.filename, payload.raw_text[:500])

        logger.info('🔢 Normalized %s documents for autofill', len(documents_payloads))

        # Call the service with confidence scoring
        logger.info(f"🤖 Calling autofill service with {len(documents_payloads)} documents...")

        # If field is specified, only extract that specific field
        target_fields = [field] if field else None

        result = await service.autofill_with_confidence(
            documents=documents_payloads,
            existing_data=request_data.dict() if request_data else None,
            target_fields=target_fields
        )

        # Calculate metrics
        processing_time_ms = int((time.time() - start_time) * 1000)

        # Extract fields from the result
        fields = result.get('fields', {})
        metadata = result.get('metadata', {})

        logger.info(f"📊 Extraction completed in {processing_time_ms}ms")
        logger.info(f"📈 Overall confidence: {metadata.get('overall_confidence', 0) * 100:.1f}%")

        if field:
            logger.info(f"🎯 Requested specific field: {field}")
            if field in fields:
                logger.info(f"✅ Successfully extracted field '{field}'")
            else:
                logger.info(f"⚠️ Field '{field}' not found in documents")
        else:
            logger.info(f"🔢 Extracted {len(fields)} fields from documents")

        # Build extracted data with confidence scores
        extracted_data = {}
        confidence_scores = {}

        logger.info("📝 Extracted Fields:")
        for field_name, field_data in fields.items():
            value = field_data.get('value')
            confidence = field_data.get('confidence', 0)
            confidence_pct = round(confidence * 100, 1)
            source = field_data.get('source', 'unknown')

            # Skip invalid values
            # Check for numeric -1 as well as string '-1'
            is_invalid = (
                value is None or
                str(value) in ['NOT_FOUND', '-1', 'null', 'None'] or
                (isinstance(value, (int, float)) and value < 0)
            )

            if not is_invalid and value:
                extracted_data[field_name] = value
                confidence_scores[field_name] = confidence_pct
            else:
                # Don't store invalid values at all (don't set to None)
                # This way the .get() calls will return None naturally
                continue  # Don't add confidence for invalid fields

            # Log each extracted field with details
            if value and str(value) != 'NOT_FOUND' and str(value).strip():
                # Special handling for dict/list values in logging
                if isinstance(value, (dict, list)):
                    value_str = str(value)[:100]
                else:
                    value_str = str(value)[:100]
                logger.info(f"  ✓ {field_name}: '{value_str}{'...' if len(str(value)) > 100 else ''}' "
                          f"(confidence: {confidence_pct}%, source: {source})")
            else:
                logger.debug(f"  ✗ {field_name}: Not found or empty")

        # Get specific fields with defaults, handling nested structures
        proposal_number = extracted_data.get('proposal_number', '')
        # Auto-generate proposal number if not found or invalid
        if not proposal_number or proposal_number == 'NOT_FOUND' or proposal_number == '-1':
            timestamp = datetime.now().strftime('%Y%m%d%H%M')
            proposal_number = f'CAPEX-{timestamp}'
        # Clean up string fields - don't show NOT_FOUND or -1
        def clean_string_field(value):
            if value and str(value) not in ['NOT_FOUND', '-1', 'null', 'None']:
                return str(value)
            return ''

        project_name = clean_string_field(extracted_data.get('project_name') or extracted_data.get('name'))
        description = clean_string_field(extracted_data.get('description'))

        # Handle justification - could be string or dict
        justification_value = extracted_data.get('justification', '')
        if isinstance(justification_value, dict):
            # Extract business_need from nested structure
            justification = justification_value.get('business_need', '')
            # Also extract ROI fields from justification if present
            if not extracted_data.get('roi_percentage') and justification_value.get('roi_estimate'):
                extracted_data['roi_percentage'] = justification_value.get('roi_estimate')
            if not extracted_data.get('payback_months') and justification_value.get('payback_period'):
                extracted_data['payback_months'] = justification_value.get('payback_period')
        else:
            justification = justification_value if justification_value and str(justification_value) != 'NOT_FOUND' else ''

        # Get estimated cost, filtering out invalid values
        raw_estimated = extracted_data.get('estimated_cost')
        raw_budget = extracted_data.get('budget_requested')
        logger.debug(f"💵 Raw estimated_cost: {raw_estimated}, budget_requested: {raw_budget}")

        estimated_cost = raw_estimated or raw_budget or 0
        # Check for both string and numeric -1, and any negative values
        if estimated_cost and (estimated_cost == -1 or estimated_cost == '-1' or estimated_cost < 0):
            logger.info(f"💵 Filtering out invalid cost value: {estimated_cost}, setting to 0")
            estimated_cost = 0
        currency = clean_string_field(extracted_data.get('currency')) or 'INR'
        timeline = clean_string_field(extracted_data.get('timeline'))
        vendor = clean_string_field(extracted_data.get('vendor') or extracted_data.get('vendor_name'))

        # Get simple payback_roi value
        payback_roi = extracted_data.get('payback_roi')
        if payback_roi and str(payback_roi) not in ['NOT_FOUND', '-1', 'null', 'None']:
            # Clean up the value - could be just a number or a formatted string
            payback_roi = str(payback_roi).strip()
            logger.info(f"📊 ROI extracted: {payback_roi}")
        else:
            payback_roi = None
            logger.info(f"📊 No ROI value found")

        # Build cost breakdown if available
        cost_breakdown = None
        breakdown_value = extracted_data.get('cost_breakdown')

        logger.debug(f"💰 Cost breakdown value: {breakdown_value}, type: {type(breakdown_value)}")

        if isinstance(breakdown_value, dict) and breakdown_value:
            # Clean up the cost breakdown - remove NOT_FOUND and negative values
            cleaned_breakdown = {}
            for key, value in breakdown_value.items():
                # Skip invalid values
                if value is None or str(value) in ['NOT_FOUND', 'null']:
                    continue
                # Convert to number and check if valid
                try:
                    if isinstance(value, str):
                        num_value = float(value.replace(',', ''))
                    else:
                        num_value = float(value)

                    # Only include positive values
                    if num_value > 0:
                        cleaned_breakdown[key] = num_value
                except:
                    # Skip non-numeric values
                    continue

            if cleaned_breakdown:
                cost_breakdown = cleaned_breakdown
                logger.info(f"💰 Cost breakdown extracted: {cost_breakdown}")

        # Fallback to simple total if no breakdown available and cost is valid
        if not cost_breakdown and estimated_cost and estimated_cost > 0:
            cost_breakdown = {
                "total": estimated_cost
            }
            logger.info(f"💰 Using simple cost breakdown with total: {estimated_cost}")

        # Handle risks field - ensure it's a list
        risks_value = extracted_data.get('risks', [])
        if isinstance(risks_value, list):
            risks = [r for r in risks_value if r and str(r) != 'NOT_FOUND']
        else:
            risks = []

        #Proposal number was always being returned no matter what, So I added this validation
        # when there is a specific field, it only returns it if the field is proposal_no
        if field and field != 'proposal_no':
            logger.info(f"🎯 Clearing non-specific fields for field '{field}'")
            proposal_number = None

        return AutoFillResponse(
            proposal_number=proposal_number,
            project_name=project_name,
            description=description,
            justification=justification,
            estimated_cost=estimated_cost,
            currency=currency,
            timeline=timeline,
            vendor=vendor,
            confidence_scores=confidence_scores,
            cost_breakdown=cost_breakdown,
            payback_roi=payback_roi,
            risks=risks,
            overall_confidence=round(metadata.get('overall_confidence', 0.5) * 100, 1),  # Convert to percentage
            extraction_method="ai_enhanced",
            processing_time_ms=processing_time_ms,
            status="success"
        )

    except HTTPException:
        # Re-raise HTTP exceptions (they already have proper status codes)
        # But ensure files are cleaned up first
        await cleanup_files(files)
        raise
    except Exception as e:
        logger.error(f"Autofill processing error: {e}", exc_info=True)
        # Clean up files on any error
        await cleanup_files(files)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process document"
        )
    finally:
        # Ensure all files are closed even if no exception occurred
        await cleanup_files(files)
