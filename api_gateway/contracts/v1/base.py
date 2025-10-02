from __future__ import annotations
from typing import Optional, Any, Dict, Generic, TypeVar, List, Literal
from datetime import datetime, timezone
from pydantic import BaseModel, Field, ConfigDict, field_validator

# Type variable for generics
T = TypeVar("T")

# ---------- Requests ----------

class BaseRequest(BaseModel):
    # Pydantic v2 config
    model_config = ConfigDict(
        str_strip_whitespace=True,
        use_enum_values=True,
        extra="ignore",  # ignore unknown fields for better client compatibility
    )

    # Common, optional helpers you can leverage broadly
    idempotency_key: Optional[str] = Field(
        default=None, min_length=8, max_length=128,
        description="Provide to make this request safe to retry"
    )
    client_version: Optional[str] = Field(
        default=None, description="Client build/version for analytics"
    )
    
    @field_validator('*', mode='before')
    @classmethod
    def empty_str_to_none(cls, v):
        """Convert empty strings to None"""
        if v == '':
            return None
        return v
    
    def to_service_dict(self, exclude_unset: bool = False) -> Dict[str, Any]:
        """
        Convert to dict for service layer, excluding request metadata.
        
        Args:
            exclude_unset: Only include fields that were explicitly set
            
        Returns:
            Dict with request metadata excluded
        """
        # Always exclude request metadata fields
        base_excludes = {'idempotency_key', 'client_version'}
        
        return self.model_dump(
            exclude=base_excludes,
            exclude_unset=exclude_unset,
            exclude_none=False  # Keep explicit None values
        )


# ---------- Pagination ----------

class PaginationRequest(BaseRequest):
    """Base request with pagination parameters"""
    page: int = Field(1, ge=1, description="Page number")
    page_size: int = Field(20, ge=1, le=100, description="Items per page")
    sort_by: Optional[str] = Field(None, description="Field to sort by")
    sort_order: Optional[Literal["asc", "desc"]] = Field("asc", description="Sort order")


# ---------- Responses ----------

def _utcnow():
    return datetime.now(timezone.utc)

class BaseResponse(BaseModel):
    success: bool = True
    message: Optional[str] = None
    timestamp: datetime = Field(default_factory=_utcnow)
    request_id: Optional[str] = Field(
        default=None, description="Echoed request correlation id (if available)"
    )
    trace_id: Optional[str] = Field(
        default=None, description="Distributed tracing id (if available)"
    )

class ValidationErrorDetail(BaseModel):
    """Details about a validation error"""
    field: str
    message: str
    code: Optional[str] = None
    value: Optional[Any] = None

class ErrorResponse(BaseResponse):
    success: bool = False
    error_code: str
    error_details: Optional[Dict[str, Any]] = None
    validation_errors: Optional[List[ValidationErrorDetail]] = None


# ---------- Pagination Response ----------

class PaginatedResponse(BaseResponse, Generic[T]):
    """Base response with pagination metadata"""
    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool = Field(default=False)
    has_previous: bool = Field(default=False)
    
    @field_validator('total_pages', mode='before')
    @classmethod
    def calculate_total_pages(cls, v, info):
        """Calculate total pages from total and page_size"""
        if v is None and 'total' in info.data and 'page_size' in info.data:
            total = info.data['total']
            page_size = info.data['page_size']
            return (total + page_size - 1) // page_size if page_size > 0 else 0
        return v


# ---------- Timestamped Contract ----------

class TimestampedContract(BaseModel):
    """
    Contract that includes standard timestamp fields.
    Useful for entities that track creation and modification times.
    """
    created_at: datetime = Field(..., description="When the entity was created")
    updated_at: Optional[datetime] = Field(None, description="When the entity was last updated")
    
    model_config = ConfigDict(
        str_strip_whitespace=True,
        use_enum_values=True,
        extra="forbid",
    )


# ---------- Optional: a typed envelope ----------

class Envelope(BaseResponse, Generic[T]):
    """
    A generic response envelope. Use as Envelope[YourPayload].
    Example:
        return Envelope[PublicSignupResponse](data=payload_obj)
    """
    data: Optional[T] = None


# ---------- Enhanced Response Contracts ----------

class EnhancedTimestampedResponse(BaseModel):
    """
    Base response model with enhanced timestamp formatting for UI.
    
    Provides both ISO timestamps and UI-friendly display formats
    to eliminate frontend formatting logic.
    """
    # Basic timestamps (ISO format for API consistency)
    created_at: datetime = Field(..., description="When the entity was created (ISO format)")
    updated_at: Optional[datetime] = Field(None, description="When the entity was last updated (ISO format)")
    
    # Enhanced display formats (computed by backend)
    created_at_display: str = Field(default="", description="Display format: Dec 1, 2024 at 10:30 AM")
    created_at_relative: str = Field(default="", description="Relative time: 2 hours ago")
    updated_at_display: str = Field(default="", description="Display format: Dec 1, 2024 at 10:30 AM")
    updated_at_relative: str = Field(default="", description="Relative time: 2 hours ago")
    
    model_config = ConfigDict(
        str_strip_whitespace=True,
        use_enum_values=True,
        extra="forbid",
    )


class AuditableResponse(EnhancedTimestampedResponse):
    """
    Response model for auditable entities with user tracking.
    
    Extends EnhancedTimestampedResponse with user information
    and provides both IDs and display names.
    """
    # User IDs (for API relations)
    created_by: Optional[str] = Field(None, description="User ID who created this record")
    updated_by: Optional[str] = Field(None, description="User ID who last updated this record")
    
    # Enhanced user display (computed by backend)
    created_by_name: str = Field(default="System", description="Display name of creator")
    updated_by_name: str = Field(default="System", description="Display name of last updater")
    

class StatusResponse(BaseModel):
    """
    Base response model for entities with status information.
    
    Provides both raw status and semantic UI information.
    """
    # Raw status (for API logic)
    status: str = Field(..., description="Entity status")
    
    # Enhanced status display (computed by backend)
    status_semantic: str = Field(default="info", description="Semantic status (success, warning, error, info)")
    status_label: str = Field(default="", description="User-friendly status label")


class FileResponse(BaseModel):
    """
    Base response model for entities with file information.
    
    Provides file metadata with UI-friendly formatting.
    """
    # File metadata
    filename: str = Field(..., description="Original filename")
    file_size: int = Field(..., description="File size in bytes")
    file_type: Optional[str] = Field(None, description="File MIME type or extension")
    
    # Enhanced file display (computed by backend)
    file_size_display: str = Field(default="0 B", description="Human-readable file size (e.g., 2.5 MB)")


class CurrencyResponse(BaseModel):
    """
    Base response model for entities with currency amounts.
    
    Provides currency formatting appropriate for the locale.
    """
    # Raw amounts (for calculations)
    amount: Optional[float] = Field(None, description="Amount in base currency")
    currency: str = Field(default="INR", description="Currency code")
    
    # Enhanced display formatting (computed by backend)
    amount_display: str = Field(default="INR 0.00", description="Formatted currency display")


class FiscalYearResponse(BaseModel):
    """
    Base response model for entities with fiscal year information.
    
    Provides fiscal year with appropriate display formatting.
    """
    # Raw fiscal year
    fiscal_year: Optional[str] = Field(None, description="Fiscal year identifier")
    
    # Enhanced display
    fiscal_year_display: str = Field(default="FY ----", description="Display format: FY 2024-25")


class ProcessingResponse(BaseModel):
    """
    Base response model for entities that track processing metrics.
    
    Provides processing statistics with user-friendly display.
    """
    # Processing statistics
    total_processed: int = Field(default=0, description="Total items processed")
    total_successful: int = Field(default=0, description="Successfully processed items")
    total_failed: int = Field(default=0, description="Failed processing items")
    success_rate: float = Field(default=0.0, description="Success rate as percentage (0-100)")
    processing_time: Optional[int] = Field(None, description="Processing time in milliseconds")
    
    # Enhanced display
    processing_time_display: str = Field(default="0ms", description="Human-readable processing time")
    success_rate_display: str = Field(default="0%", description="Formatted success rate")


class ComprehensiveEntityResponse(
    AuditableResponse, 
    StatusResponse, 
    FileResponse, 
    CurrencyResponse, 
    FiscalYearResponse, 
    ProcessingResponse
):
    """
    Comprehensive response model that combines all common UI patterns.
    
    Use this as a base for complex entities that need multiple display formats.
    All fields are optional so entities can pick what they need.
    
    Example:
        class AOPUploadHistoryResponse(ComprehensiveEntityResponse):
            # Add entity-specific fields
            project_count: int
            upload_notes: Optional[str]
    """
    # Make inherited fields optional for flexibility
    filename: Optional[str] = Field(None, description="Original filename")
    file_size: Optional[int] = Field(None, description="File size in bytes")
    amount: Optional[float] = Field(None, description="Amount in base currency")
    
    # Override defaults to be more generic
    file_size_display: Optional[str] = Field(None, description="Human-readable file size")
    amount_display: Optional[str] = Field(None, description="Formatted currency display")


# ---------- User Context ----------

class UserContext(BaseModel):
    """User context information for processing requests"""
    user_id: Optional[str] = Field(None, description="User ID")
    account_id: Optional[str] = Field(None, description="Account ID")
    workspace_id: Optional[str] = Field(None, description="Workspace ID")
    department: Optional[str] = Field(None, description="User department")
    role: Optional[str] = Field(None, description="User role")
    permissions: List[str] = Field(default_factory=list, description="User permissions")
    
    model_config = ConfigDict(
        str_strip_whitespace=True,
        use_enum_values=True,
        extra="forbid",
    )


# Export all available classes
__all__ = [
    # Base classes
    "BaseRequest", 
    "BaseResponse",
    "ValidationErrorDetail",
    "ErrorResponse",
    "PaginatedResponse",
    "TimestampedContract",
    "Envelope",
    "UserContext",
    
    # Enhanced response classes
    "EnhancedTimestampedResponse",
    "AuditableResponse", 
    "StatusResponse",
    "FileResponse",
    "CurrencyResponse",
    "FiscalYearResponse",
    "ProcessingResponse",
    "ComprehensiveEntityResponse",
]
