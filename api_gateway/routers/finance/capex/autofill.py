# api_gateway/routers/finance/capex/autofill.py
"""
CapEx Autofill Router - AI-powered document extraction and form filling.
"""

import time
import logging
import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import Optional, List, Dict, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, File, UploadFile, Form, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db import get_async_db as get_async_session
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.context_resolver import resolve_context, ResolvedContext
from core_platform.services.finance.capex import CapExAutofillService

# Import contracts
from api_gateway.contracts.v1.finance.capex.autofill import (
    AutoFillRequest,
    AutoFillResponse,
    AutoFillJobKickoffResponse,
    AutoFillJobStatusResponse,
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


@dataclass
class AutoFillJob:
    job_id: str
    status: str = "pending"
    result: Optional[AutoFillResponse] = None
    error: Optional[str] = None
    started_at: datetime = field(default_factory=datetime.utcnow)
    finished_at: Optional[datetime] = None


_JOB_STORE: Dict[str, AutoFillJob] = {}
_JOB_LOCK = asyncio.Lock()


async def get_document_ingestion_service() -> DocumentIngestionService:
    return DocumentIngestionService()


async def _save_job(job: AutoFillJob) -> None:
    async with _JOB_LOCK:
        _JOB_STORE[job.job_id] = job


async def _update_job(job_id: str, **kwargs: Any) -> Optional[AutoFillJob]:
    async with _JOB_LOCK:
        job = _JOB_STORE.get(job_id)
        if not job:
            return None
        for key, value in kwargs.items():
            setattr(job, key, value)
        return job


async def _get_job(job_id: str) -> Optional[AutoFillJob]:
    async with _JOB_LOCK:
        return _JOB_STORE.get(job_id)


def _materialize_upload_files(file_blobs: List[Dict[str, Any]]) -> List[UploadFile]:
    """Reconstruct UploadFile objects from in-memory blobs for background processing."""
    upload_files: List[UploadFile] = []
    for blob in file_blobs:
        content = blob["content"]
        file_obj = SpooledTemporaryFile()
        file_obj.write(content)
        file_obj.seek(0)
        upload_files.append(
            UploadFile(
                filename=blob["filename"],
                file=file_obj,
                content_type=blob.get("content_type", "application/octet-stream"),
            )
        )
    return upload_files


def _map_to_autofill_response(result: Dict[str, Any], processing_time_ms: int, field: Optional[str]) -> AutoFillResponse:
    """Map internal autofill result shape to API response."""
    fields = result.get('fields', {})
    metadata = result.get('metadata', {})

    extracted_data = {}
    confidence_scores = {}

    for field_name, field_data in fields.items():
        value = field_data.get('value')
        confidence = field_data.get('confidence', 0)

        is_invalid = (
            value is None
            or str(value) in ['NOT_FOUND', '-1', 'null', 'None']
            or (isinstance(value, (int, float)) and value < 0)
        )

        if not is_invalid and value:
            extracted_data[field_name] = value
            confidence_scores[field_name] = round(confidence * 100, 1)
        else:
            continue

    proposal_number = extracted_data.get('proposal_number', '')
    if not proposal_number or proposal_number == 'NOT_FOUND' or proposal_number == '-1':
        timestamp = datetime.now().strftime('%Y%m%d%H%M')
        proposal_number = f'CAPEX-{timestamp}'

    def clean_string_field(value: Any) -> str:
        if value and str(value) not in ['NOT_FOUND', '-1', 'null', 'None']:
            return str(value)
        return ''

    project_name = clean_string_field(extracted_data.get('project_name') or extracted_data.get('name'))
    description = clean_string_field(extracted_data.get('description'))

    justification_value = extracted_data.get('justification', '')
    if isinstance(justification_value, dict):
        justification = justification_value.get('business_need', '')
        if not extracted_data.get('roi_percentage') and justification_value.get('roi_estimate'):
            extracted_data['roi_percentage'] = justification_value.get('roi_estimate')
        if not extracted_data.get('payback_months') and justification_value.get('payback_period'):
            extracted_data['payback_months'] = justification_value.get('payback_period')
    else:
        justification = justification_value if justification_value and str(justification_value) != 'NOT_FOUND' else ''

    raw_estimated = extracted_data.get('estimated_cost')
    raw_budget = extracted_data.get('budget_requested')

    estimated_cost = raw_estimated or raw_budget
    if isinstance(estimated_cost, (int, float)):
        est_val = float(estimated_cost)
    elif isinstance(estimated_cost, str):
        try:
            est_val = float(estimated_cost.replace(",", ""))
        except ValueError:
            est_val = None
    else:
        est_val = None

    if est_val is None or est_val < 0 or est_val == -1:
        est_val = 0.0

    estimated_cost = est_val
    currency = clean_string_field(extracted_data.get('currency')) or 'INR'
    timeline = clean_string_field(extracted_data.get('timeline'))
    vendor = clean_string_field(extracted_data.get('vendor') or extracted_data.get('vendor_name'))

    payback_roi = extracted_data.get('payback_roi')
    if payback_roi and str(payback_roi) not in ['NOT_FOUND', '-1', 'null', 'None']:
        payback_roi = str(payback_roi).strip()
    else:
        payback_roi = None

    cost_breakdown = None
    breakdown_value = extracted_data.get('cost_breakdown')

    if isinstance(breakdown_value, dict) and breakdown_value:
        cleaned_breakdown = {}
        for key, value in breakdown_value.items():
            if value is None or str(value) in ['NOT_FOUND', 'null']:
                continue
            try:
                if isinstance(value, str):
                    num_value = float(value.replace(',', ''))
                else:
                    num_value = float(value)
                if num_value > 0:
                    cleaned_breakdown[key] = num_value
            except Exception:
                continue

        if cleaned_breakdown:
            cost_breakdown = cleaned_breakdown

    if not cost_breakdown and estimated_cost and estimated_cost > 0:
        cost_breakdown = {
            "total": estimated_cost
        }

    risks_value = extracted_data.get('risks', [])
    if isinstance(risks_value, list):
        risks = [r for r in risks_value if r and str(r) != 'NOT_FOUND']
    else:
        risks = []

    if field and field != 'proposal_no':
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
        overall_confidence=round(metadata.get('overall_confidence', 0.5) * 100, 1),
        extraction_method="ai_enhanced",
        processing_time_ms=processing_time_ms,
        status="success"
    )


async def _run_autofill_job(
    job_id: str,
    file_blobs: List[Dict[str, Any]],
    request_data: Optional[AutoFillRequest],
    additional_context: Optional[str],
    field: Optional[str],
) -> None:
    await _update_job(job_id, status="running", started_at=datetime.utcnow())
    start_time = time.time()

    try:
        upload_files = _materialize_upload_files(file_blobs)
        document_ingestion_service = DocumentIngestionService()

        documents_payloads = await document_ingestion_service.normalize(
            files=upload_files,
            additional_context=additional_context,
        )

        service = CapExAutofillService()
        target_fields = [field] if field else None

        result = await service.autofill_with_confidence(
            documents=documents_payloads,
            existing_data=request_data.dict() if request_data else None,
            target_fields=target_fields
        )

        processing_time_ms = int((time.time() - start_time) * 1000)
        response = _map_to_autofill_response(result, processing_time_ms, field)
        await _update_job(
            job_id,
            status="succeeded",
            result=response,
            finished_at=datetime.utcnow()
        )
    except Exception as exc:
        logger.error("Autofill job %s failed: %s", job_id, exc, exc_info=True)
        await _update_job(
            job_id,
            status="failed",
            error=str(exc),
            finished_at=datetime.utcnow()
        )

router = APIRouter(
    prefix="/playbooks/{playbook_slug}/autofill",
    tags=["autofill"],
)

# Async kickoff endpoint
@router.post(
    "/async",
    response_model=AutoFillJobKickoffResponse,
    summary="Start async AI Document Autofill",
    description="Starts an autofill job and returns a job ID for polling",
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        500: {"model": ErrorResponse}
    }
)
async def autofill_async(
    ctx: ResolvedContext = Depends(resolve_context),
    files: List[UploadFile] = File(...),
    proposal_type: ProposalType = Form(...),
    aop_id: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    priority: Optional[str] = Form("medium"),
    additional_context: Optional[str] = Form(None),
    field: Optional[str] = Form(None),
    current_user: CurrentUser = Depends(get_current_user),
) -> AutoFillJobKickoffResponse:
    # Validate number of files (max 10)
    if len(files) > 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 10 files allowed"
        )

    # Read files into memory (required for background processing)
    file_blobs: List[Dict[str, Any]] = []
    total_size = 0

    for file in files:
        filename = file.filename or "unknown"
        content_type = file.content_type or ""
        file_ext = Path(filename).suffix.lower()

        content = await file.read()
        await file.seek(0)
        total_size += len(content)

        if file_ext not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Unsupported file type: {filename}. "
                    f"Supported formats: PDF (.pdf), DOCX (.docx), XLSX (.xlsx), PPTX (.pptx), TXT (.txt). "
                    f"Please convert your file to one of these formats."
                )
            )

        if content_type and content_type not in SUPPORTED_FORMATS:
            logger.warning(
                f"Content type mismatch for {filename}: {content_type} (extension: {file_ext})"
            )

        file_blobs.append(
            {
                "filename": filename,
                "content_type": content_type,
                "content": content,
            }
        )

    if total_size > 100 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Combined file size exceeds 100MB limit"
        )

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
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

    job_id = str(uuid4())
    job = AutoFillJob(job_id=job_id)
    await _save_job(job)

    asyncio.create_task(
        _run_autofill_job(
            job_id=job_id,
            file_blobs=file_blobs,
            request_data=request_data,
            additional_context=additional_context,
            field=field,
        )
    )

    return AutoFillJobKickoffResponse(
        job_id=job_id,
        status=job.status
    )


@router.get(
    "/jobs/{job_id}",
    response_model=AutoFillJobStatusResponse,
    summary="Get async autofill job status",
    responses={
        404: {"model": ErrorResponse},
    }
)
async def autofill_job_status(job_id: str) -> AutoFillJobStatusResponse:
    job = await _get_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found"
        )

    return AutoFillJobStatusResponse(
        job_id=job.job_id,
        status=job.status,
        result=job.result,
        error=job.error,
        started_at=job.started_at,
        finished_at=job.finished_at,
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

        response_payload = _map_to_autofill_response(result, processing_time_ms, field)
        return response_payload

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
