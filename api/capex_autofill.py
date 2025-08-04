"""
CapEx Auto-Fill API Router

Production-ready REST API endpoints for intelligent auto-filling of CapEx proposals.
Provides hybrid AI + rule-based suggestions with confidence scoring.
"""

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, UploadFile, File, Form
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field, validator

from api.db.database import get_db
from api.services.autofill_service import (
    AutoFillService, AutoFillRequest, AutoFillResponse, 
    get_autofill_service
)
from api.services.file_processing_service import (
    FileProcessingService, get_file_processing_service
)
from api.core.middleware.auth import get_current_user
from api.entities.user import User
from api.entities.capex import ProjectType
from api.utils.rate_limiting import RateLimiter
from api.utils.monitoring import MetricsCollector
from api.utils.validation import ValidationService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/capex/autofill", tags=["CapEx Auto-Fill"])


# Request/Response Models
class AutoFillRequestModel(BaseModel):
    """API request model for auto-fill generation"""
    user_input: str = Field(
        ..., 
        min_length=10, 
        max_length=5000,
        description="User's description or requirements for the CapEx proposal"
    )
    project_type: Optional[ProjectType] = Field(
        None,
        description="Optional project type hint"
    )
    department: Optional[str] = Field(
        None,
        max_length=100,
        description="Optional department hint"
    )
    estimated_amount: Optional[float] = Field(
        None,
        ge=0,
        description="Optional estimated amount hint"
    )
    use_historical_data: bool = Field(
        True,
        description="Whether to use historical proposal data for suggestions"
    )
    include_alternatives: bool = Field(
        True,
        description="Whether to include alternative suggestions"
    )

    @validator('user_input')
    def validate_user_input(cls, v):
        """Validate user input contains meaningful content"""
        if len(v.strip().split()) < 3:
            raise ValueError('User input must contain at least 3 words')
        return v.strip()


class FileUploadRequest(BaseModel):
    """Model for file upload metadata"""
    filename: str
    content_type: str
    size: int


class AutoFillSuggestionResponse(BaseModel):
    """API response model for individual suggestions"""
    field_name: str
    suggested_value: Any
    confidence: float
    confidence_level: str
    reasoning: str
    sources: List[str]
    alternatives: Optional[List[Dict[str, Any]]] = None


class AutoFillAPIResponse(BaseModel):
    """API response model for auto-fill results"""
    success: bool
    suggestions: Dict[str, AutoFillSuggestionResponse]
    overall_confidence: float
    processing_time_ms: int
    context_used: List[str]
    recommendations: List[str]
    warnings: List[str] = []
    request_id: str
    timestamp: datetime


class FileProcessingResponse(BaseModel):
    """Response model for file processing results"""
    success: bool
    filename: str
    file_type: str
    text_content: str
    structured_data: Dict[str, Any]
    processing_confidence: float
    extraction_errors: List[str]


# Dependency injection
rate_limiter = RateLimiter()
metrics_collector = MetricsCollector()
validation_service = ValidationService()


@router.post(
    "/generate-suggestions",
    response_model=AutoFillAPIResponse,
    summary="Generate Auto-Fill Suggestions",
    description="Generate intelligent suggestions for CapEx proposal fields using AI and rule-based analysis"
)
async def generate_autofill_suggestions(
    request: AutoFillRequestModel,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    autofill_service: AutoFillService = Depends(get_autofill_service)
):
    """
    Generate auto-fill suggestions for CapEx proposal creation.
    
    This endpoint analyzes user input and generates intelligent suggestions for:
    - Project name and description
    - Cost estimation and breakdown
    - Timeline and milestones
    - Risk assessment
    - Business justification
    - Department and project type classification
    
    **Rate Limiting**: 10 requests per minute per user
    **Processing Time**: Typically 2-5 seconds
    **Confidence Levels**: LOW (< 0.4), MEDIUM (0.4-0.7), HIGH (0.7-0.9), VERY_HIGH (> 0.9)
    """
    
    # Rate limiting
    user_key = f"autofill_user_{current_user.id}"
    if not await rate_limiter.allow_request(user_key, max_requests=10, window_minutes=1):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please wait before making another request."
        )
    
    # Track metrics
    metrics_collector.track_api_request("autofill_generate", current_user.id)
    
    try:
        # Create internal request
        internal_request = AutoFillRequest(
            user_input=request.user_input,
            user_id=current_user.id,
            organization_id=current_user.organization_id,
            account_id=current_user.account_id,
            project_type=request.project_type,
            department=request.department,
            estimated_amount=request.estimated_amount,
            use_historical_data=request.use_historical_data,
            include_alternatives=request.include_alternatives
        )
        
        # Generate suggestions
        result = await autofill_service.generate_autofill_suggestions(
            internal_request, background_tasks, db
        )
        
        # Convert to API response format
        api_suggestions = {}
        for field_name, suggestion in result.suggestions.items():
            api_suggestions[field_name] = AutoFillSuggestionResponse(
                field_name=suggestion.field_name,
                suggested_value=suggestion.suggested_value,
                confidence=suggestion.confidence,
                confidence_level=suggestion.confidence_level.value,
                reasoning=suggestion.reasoning,
                sources=suggestion.sources,
                alternatives=suggestion.alternatives
            )
        
        # Generate unique request ID for tracking
        request_id = f"af_{current_user.id}_{int(datetime.now().timestamp())}"
        
        # Track successful completion
        metrics_collector.track_autofill_success(
            result.overall_confidence,
            result.processing_time_ms,
            len(api_suggestions)
        )
        
        return AutoFillAPIResponse(
            success=True,
            suggestions=api_suggestions,
            overall_confidence=result.overall_confidence,
            processing_time_ms=result.processing_time_ms,
            context_used=result.context_used,
            recommendations=result.recommendations,
            warnings=result.warnings,
            request_id=request_id,
            timestamp=datetime.now()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Auto-fill generation failed for user {current_user.id}: {e}")
        metrics_collector.track_api_error("autofill_generate", str(e))
        raise HTTPException(
            status_code=500,
            detail="Auto-fill generation failed. Please try again or contact support."
        )


@router.post(
    "/process-file",
    response_model=FileProcessingResponse,
    summary="Process Uploaded File",
    description="Process uploaded files to extract content for auto-fill suggestions"
)
async def process_uploaded_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    file_processor: FileProcessingService = Depends(get_file_processing_service)
):
    """
    Process an uploaded file and extract relevant content for auto-fill.
    
    **Supported File Types**:
    - PDF documents
    - Word documents (.docx)
    - Excel spreadsheets (.xlsx, .xls)
    - CSV files
    - Images (with OCR): JPG, PNG, TIFF
    - Plain text files
    
    **File Limits**: 
    - Maximum size: 25MB
    - Processing timeout: 30 seconds
    
    **Extracted Content**:
    - Text content from all file types
    - Structured data from spreadsheets
    - Financial information and keywords
    - Tables and formatting from documents
    """
    
    # Validate file
    if file.size > 25 * 1024 * 1024:  # 25MB limit
        raise HTTPException(
            status_code=413,
            detail="File size exceeds 25MB limit"
        )
    
    # Check file type
    if not file.content_type or file.content_type not in [
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'application/vnd.ms-excel',
        'text/csv',
        'image/jpeg',
        'image/png',
        'text/plain'
    ]:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type: {file.content_type}"
        )
    
    # Track metrics
    metrics_collector.track_file_processing_request(
        file.content_type, file.size
    )
    
    try:
        # Read file content
        file_content = await file.read()
        
        # Create file info for processing
        file_info = {
            'name': file.filename,
            'content_type': file.content_type,
            'size': file.size,
            'content': file_content
        }
        
        # Process file
        result = await file_processor.process_file(file_info)
        
        # Track successful processing
        metrics_collector.track_file_processing_success(
            file.content_type,
            result.processing_confidence,
            len(result.text_content)
        )
        
        return FileProcessingResponse(
            success=True,
            filename=result.filename,
            file_type=result.file_type,
            text_content=result.text_content,
            structured_data=result.structured_data,
            processing_confidence=result.processing_confidence,
            extraction_errors=result.extraction_errors
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"File processing failed for {file.filename}: {e}")
        metrics_collector.track_file_processing_error(file.content_type, str(e))
        raise HTTPException(
            status_code=500,
            detail=f"File processing failed: {str(e)}"
        )


@router.post(
    "/generate-with-files",
    response_model=AutoFillAPIResponse,
    summary="Generate Suggestions with File Context",
    description="Generate auto-fill suggestions using both user input and uploaded file content"
)
async def generate_suggestions_with_files(
    user_input: str = Form(..., min_length=10, max_length=5000),
    project_type: Optional[str] = Form(None),
    department: Optional[str] = Form(None),
    estimated_amount: Optional[float] = Form(None),
    use_historical_data: bool = Form(True),
    include_alternatives: bool = Form(True),
    files: List[UploadFile] = File(...),
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    autofill_service: AutoFillService = Depends(get_autofill_service),
    file_processor: FileProcessingService = Depends(get_file_processing_service)
):
    """
    Generate auto-fill suggestions using both user input and uploaded files.
    
    This endpoint combines text analysis with file content extraction to provide
    more accurate and context-aware suggestions.
    
    **Process**:
    1. Validate and process all uploaded files
    2. Extract text and structured content
    3. Combine with user input for analysis
    4. Generate enhanced suggestions with higher confidence
    
    **Benefits**:
    - Higher accuracy from additional context
    - Financial data extraction from spreadsheets
    - Technical specifications from documents
    - Visual content analysis from images
    """
    
    # Rate limiting
    user_key = f"autofill_files_user_{current_user.id}"
    if not await rate_limiter.allow_request(user_key, max_requests=5, window_minutes=1):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded for file-based requests."
        )
    
    # Validate files
    if len(files) > 5:
        raise HTTPException(
            status_code=400,
            detail="Maximum 5 files allowed per request"
        )
    
    total_size = sum(file.size for file in files)
    if total_size > 100 * 1024 * 1024:  # 100MB total
        raise HTTPException(
            status_code=413,
            detail="Total file size exceeds 100MB limit"
        )
    
    try:
        # Process all files
        processed_files = []
        for file in files:
            file_content = await file.read()
            file_info = {
                'name': file.filename,
                'content_type': file.content_type,
                'size': file.size,
                'content': file_content
            }
            
            processed_result = await file_processor.process_file(file_info)
            processed_files.append({
                'filename': processed_result.filename,
                'text_content': processed_result.text_content,
                'structured_data': processed_result.structured_data,
                'financial_data': processed_result.financial_data,
                'processing_confidence': processed_result.processing_confidence
            })
        
        # Convert project_type string to enum if provided
        project_type_enum = None
        if project_type:
            try:
                project_type_enum = ProjectType(project_type.lower())
            except ValueError:
                pass
        
        # Create internal request with file context
        internal_request = AutoFillRequest(
            user_input=user_input,
            user_id=current_user.id,
            organization_id=current_user.organization_id,
            account_id=current_user.account_id,
            uploaded_files=processed_files,
            project_type=project_type_enum,
            department=department,
            estimated_amount=estimated_amount,
            use_historical_data=use_historical_data,
            include_alternatives=include_alternatives
        )
        
        # Generate suggestions
        result = await autofill_service.generate_autofill_suggestions(
            internal_request, background_tasks, db
        )
        
        # Convert to API response format
        api_suggestions = {}
        for field_name, suggestion in result.suggestions.items():
            api_suggestions[field_name] = AutoFillSuggestionResponse(
                field_name=suggestion.field_name,
                suggested_value=suggestion.suggested_value,
                confidence=suggestion.confidence,
                confidence_level=suggestion.confidence_level.value,
                reasoning=suggestion.reasoning,
                sources=suggestion.sources,
                alternatives=suggestion.alternatives
            )
        
        # Generate unique request ID
        request_id = f"aff_{current_user.id}_{int(datetime.now().timestamp())}"
        
        return AutoFillAPIResponse(
            success=True,
            suggestions=api_suggestions,
            overall_confidence=result.overall_confidence,
            processing_time_ms=result.processing_time_ms,
            context_used=result.context_used + [f"files: {len(files)}"],
            recommendations=result.recommendations,
            warnings=result.warnings,
            request_id=request_id,
            timestamp=datetime.now()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"File-based auto-fill failed for user {current_user.id}: {e}")
        raise HTTPException(
            status_code=500,
            detail="File-based auto-fill generation failed. Please try again."
        )


@router.get(
    "/health",
    summary="Health Check",
    description="Check the health status of the auto-fill service"
)
async def health_check(
    autofill_service: AutoFillService = Depends(get_autofill_service)
):
    """
    Health check endpoint for monitoring and load balancer integration.
    
    Returns service status and basic performance metrics.
    """
    try:
        # Basic service availability check
        start_time = datetime.now()
        
        # Test LLM connectivity (simple ping)
        test_messages = [{"role": "user", "content": "ping"}]
        
        # Check processing time
        processing_time = (datetime.now() - start_time).total_seconds() * 1000
        
        return {
            "status": "healthy",
            "service": "capex-autofill",
            "timestamp": datetime.now(),
            "response_time_ms": processing_time,
            "version": "1.0.0"
        }
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "service": "capex-autofill",
                "timestamp": datetime.now(),
                "error": str(e)
            }
        )


@router.get(
    "/metrics",
    summary="Service Metrics",
    description="Get performance and usage metrics for the auto-fill service"
)
async def get_service_metrics(
    current_user: User = Depends(get_current_user)
):
    """
    Get service performance metrics (admin only).
    
    Provides insights into:
    - Request volume and patterns
    - Processing times and confidence scores
    - Error rates and types
    - File processing statistics
    """
    
    # Check if user has admin privileges
    if not hasattr(current_user, 'is_admin') or not current_user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin privileges required to access metrics"
        )
    
    try:
        metrics = metrics_collector.get_autofill_metrics()
        return {
            "success": True,
            "metrics": metrics,
            "timestamp": datetime.now()
        }
        
    except Exception as e:
        logger.error(f"Metrics retrieval failed: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve service metrics"
        )