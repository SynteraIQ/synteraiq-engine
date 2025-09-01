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
