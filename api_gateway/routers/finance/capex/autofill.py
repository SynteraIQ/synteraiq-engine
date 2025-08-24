# api_gateway/routers/finance/capex/autofill.py
"""
CapEx Autofill Router - AI-powered document extraction and form filling.
"""

import time
import logging
from typing import Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile, Form, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db import get_async_db as get_async_session
from api_gateway.dependencies import get_current_user
from core_platform.entities.core import User
from core_platform.services.finance.capex_autofill_service_simple import (
    CapExAutofillService,
    CapExForm
)

# Import contracts
from api_gateway.contracts.v1.finance.capex.autofill import (
    AutoFillRequest,
    AutoFillResponse
)
from api_gateway.contracts.v1.base import UserContext
from api_gateway.contracts.v1.enums import ProposalType
from api_gateway.contracts.v1.base import ErrorResponse

logger = logging.getLogger(__name__)

router = APIRouter(
    tags=["autofill"],
)

# Single endpoint
@router.post(
    "/autofill",
    response_model=AutoFillResponse,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        500: {"model": ErrorResponse}
    }
)
async def autofill(
    files: List[UploadFile] = File(...),
    proposal_type: ProposalType = Form(...),
    aop_id: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    priority: Optional[str] = Form("medium"),
    additional_context: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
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
    """
    start_time = time.time()
    
    # Validate number of files (max 10)
    if len(files) > 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 10 files allowed"
        )
    
    # Validate total file size (max 100MB combined)
    total_size = sum(file.size for file in files if file.size)
    if total_size > 100 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Combined file size exceeds 100MB limit"
        )
    
    # Validate request data using contract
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
        workspace_id=str(current_user.workspace_id),
        role_id=str(current_user.role_id) if hasattr(current_user, 'role_id') else None
    )
    
    # Initialize service
    service = CapExAutofillService(session)
    
    try:
        # Process documents with enriched context
        form = await service.autofill_from_documents(
            files=files,
            user_context={
                **user_context.dict(),
                **request_data.dict()
            }
        )
        
        # Calculate metrics
        processing_time_ms = int((time.time() - start_time) * 1000)
        confidences = list(form.confidence_scores.values())
        overall_confidence = sum(confidences) / len(confidences) if confidences else 0
        
        # Build ROI analysis if available
        roi_analysis = None
        if form.roi_percentage or form.payback_months:
            roi_analysis = {
                "percentage": form.roi_percentage,
                "payback_months": form.payback_months
            }
        
        # Build cost breakdown if available (placeholder for now)
        cost_breakdown = None
        if form.estimated_cost:
            # This could be enhanced with actual breakdown from service
            cost_breakdown = {
                "total": form.estimated_cost
            }
        
        # Convert confidence scores to percentages for display
        confidence_percentages = {
            field: round(score * 100, 1) 
            for field, score in form.confidence_scores.items()
        }
        
        return AutoFillResponse(
            proposal_number=form.proposal_number,
            project_name=form.project_name,
            description=form.description,
            justification=form.justification,
            estimated_cost=form.estimated_cost,
            currency=form.currency,
            timeline=form.timeline,
            vendor=form.vendor,
            confidence_scores=confidence_percentages,
            cost_breakdown=cost_breakdown,
            roi_analysis=roi_analysis,
            risks=form.risks,
            overall_confidence=round(overall_confidence * 100, 1),  # Convert to percentage
            extraction_method="ai_enhanced",
            processing_time_ms=processing_time_ms,
            status="success"
        )
        
    except Exception as e:
        logger.error(f"Autofill processing error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process document"
        )