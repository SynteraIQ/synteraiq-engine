"""
CapEx Autofill Router

Endpoint for intelligent CapEx proposal autofilling using LLM.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Depends, File, Form, UploadFile, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
import logging
import json

from core_platform.database import get_async_session
from core_platform.services.autofill_service import CapExAutofillService
from api_gateway.auth import get_account_id, get_user_id
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/capex/autofill",
    tags=["capex-autofill"],
    responses={404: {"description": "Not found"}},
)


class AutofillResponse(BaseModel):
    """Response model for autofill endpoint"""
    success: bool
    data: Dict[str, Any]
    metadata: Dict[str, Any]
    suggestions: Optional[List[Dict[str, Any]]] = None


@router.post(
    "/",
    response_model=AutofillResponse,
    summary="Autofill CapEx Proposal",
    description="Intelligently autofill CapEx proposal fields from uploaded documents"
)
async def autofill_proposal(
    # Optional files for extraction
    files: List[UploadFile] = File(default=[], description="Documents to extract data from"),
    
    # Optional existing data
    existing_data: str = Form(default="{}", description="Existing form data as JSON string"),
    
    # Optional context
    context: str = Form(default="", description="Additional context or requirements"),
    project_type: str = Form(default="general", description="Type of project: software, hardware, infrastructure, general"),
    
    # Target fields to fill
    target_fields: str = Form(
        default="name,description,justification,budget_requested,vendor_details,payback_roi,cost_breakdown,timeline",
        description="Comma-separated list of fields to autofill"
    ),
    
    # Dependencies
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Intelligently autofill CapEx proposal fields using LLM and document extraction.
    
    This endpoint analyzes uploaded documents (PDFs, images, text) and extracts
    relevant information to populate CapEx proposal fields automatically.
    
    Supported document types:
    - Invoices and quotes
    - Proposals and SOWs
    - Requirements documents
    - Screenshots and scanned documents
    
    Extracted fields include:
    - Project name and description
    - Business justification
    - Budget and cost breakdown
    - Vendor details
    - ROI and payback period
    - Timeline and milestones
    
    The service uses intelligent extraction with:
    - Document type detection
    - Multi-document reconciliation
    - Field validation and enhancement
    - Confidence scoring
    
    Args:
        files: Documents to analyze
        existing_data: Existing form data to merge with
        context: Additional context for extraction
        project_type: Type of project for context
        target_fields: Specific fields to extract
        
    Returns:
        AutofillResponse with extracted data and metadata
    """
    try:
        # Initialize service
        autofill_service = CapExAutofillService()
        
        # Process uploaded files
        documents = []
        for file in files:
            # Read file content
            content = await file.read()
            
            # Handle different file types
            if file.content_type == "application/pdf":
                # For MVP, convert PDF to text (would use proper PDF extraction in production)
                content_str = content.decode('utf-8', errors='ignore')
            elif file.content_type and file.content_type.startswith("image/"):
                # For images, would use OCR in production
                content_str = f"[Image file: {file.filename}]"
            else:
                # Text-based files
                content_str = content.decode('utf-8', errors='ignore')
            
            documents.append({
                "filename": file.filename,
                "content": content_str,
                "type": file.content_type,
                "size": len(content)
            })
        
        # Parse existing data
        try:
            existing_form_data = json.loads(existing_data) if existing_data else {}
        except json.JSONDecodeError:
            existing_form_data = {}
        
        # Add context to existing data
        if context:
            existing_form_data["_context"] = context
        if project_type:
            existing_form_data["_project_type"] = project_type
        
        # Perform autofill
        if documents:
            result = await autofill_service.autofill_from_documents(
                documents=documents,
                existing_data=existing_form_data
            )
        else:
            # No documents provided, return empty result
            result = {
                "metadata": {
                    "extraction_timestamp": None,
                    "documents_processed": 0,
                    "confidence_score": 0.0,
                    "message": "No documents provided for extraction"
                }
            }
        
        # Filter to requested fields
        if target_fields and target_fields != "*":
            requested_fields = [f.strip() for f in target_fields.split(",")]
            filtered_data = {
                field: result.get(field)
                for field in requested_fields
                if field in result
            }
        else:
            filtered_data = result
        
        # Generate suggestions based on extracted data
        suggestions = []
        
        # Suggest priority based on budget
        if result.get("budget_requested"):
            budget = result["budget_requested"]
            if budget > 1000000:
                suggestions.append({
                    "field": "priority",
                    "value": "critical",
                    "reason": "High budget value exceeds $1M"
                })
            elif budget > 500000:
                suggestions.append({
                    "field": "priority",
                    "value": "high",
                    "reason": "Significant budget value exceeds $500K"
                })
        
        # Suggest category based on description
        if result.get("description"):
            desc_lower = result["description"].lower()
            if any(term in desc_lower for term in ["software", "application", "system", "database"]):
                suggestions.append({
                    "field": "category",
                    "value": "IT",
                    "reason": "Description indicates IT/Software project"
                })
            elif any(term in desc_lower for term in ["equipment", "machinery", "device", "hardware"]):
                suggestions.append({
                    "field": "category",
                    "value": "EQUIPMENT",
                    "reason": "Description indicates equipment purchase"
                })
        
        # Suggest approval requirements
        if result.get("budget_requested", 0) > 100000:
            suggestions.append({
                "field": "approval_note",
                "value": "Requires executive approval for amounts over $100K",
                "reason": "Budget threshold policy"
            })
        
        return AutofillResponse(
            success=True,
            data=filtered_data,
            metadata=result.get("metadata", {}),
            suggestions=suggestions
        )
        
    except Exception as e:
        logger.error(f"Autofill error: {str(e)}")
        return AutofillResponse(
            success=False,
            data={},
            metadata={
                "error": str(e),
                "documents_processed": 0,
                "confidence_score": 0.0
            },
            suggestions=None
        )


@router.post(
    "/validate",
    summary="Validate Autofilled Data",
    description="Validate and enhance autofilled proposal data"
)
async def validate_autofilled_data(
    data: Dict[str, Any],
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Validate and enhance autofilled data.
    
    Performs:
    - Field validation
    - Business rule checks
    - Data enhancement
    - Consistency verification
    
    Args:
        data: Autofilled data to validate
        
    Returns:
        Validation results with corrections and suggestions
    """
    try:
        validation_results = {
            "valid": True,
            "errors": [],
            "warnings": [],
            "enhancements": {}
        }
        
        # Validate required fields
        required_fields = ["name", "budget_requested", "description"]
        for field in required_fields:
            if field not in data or not data[field]:
                validation_results["errors"].append(f"Required field '{field}' is missing")
                validation_results["valid"] = False
        
        # Validate budget
        if "budget_requested" in data:
            try:
                budget = float(data["budget_requested"])
                if budget <= 0:
                    validation_results["errors"].append("Budget must be greater than 0")
                    validation_results["valid"] = False
                elif budget > 10000000:
                    validation_results["warnings"].append("Budget exceeds $10M - requires special approval")
            except (ValueError, TypeError):
                validation_results["errors"].append("Invalid budget format")
                validation_results["valid"] = False
        
        # Validate dates
        if "expected_completion_date" in data:
            from datetime import datetime
            try:
                completion_date = datetime.fromisoformat(data["expected_completion_date"])
                if completion_date < datetime.now():
                    validation_results["warnings"].append("Completion date is in the past")
            except:
                validation_results["errors"].append("Invalid date format for completion date")
        
        # Enhance data
        if validation_results["valid"]:
            # Add calculated fields
            if "budget_requested" in data and "payback_period" in data:
                try:
                    budget = float(data["budget_requested"])
                    payback = float(data.get("payback_period", 0))
                    if payback > 0:
                        validation_results["enhancements"]["estimated_annual_return"] = budget / payback
                except:
                    pass
            
            # Suggest missing fields
            if "priority" not in data and "budget_requested" in data:
                budget = float(data.get("budget_requested", 0))
                if budget > 500000:
                    validation_results["enhancements"]["suggested_priority"] = "high"
                else:
                    validation_results["enhancements"]["suggested_priority"] = "medium"
        
        return validation_results
        
    except Exception as e:
        logger.error(f"Validation error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Validation failed: {str(e)}"
        )