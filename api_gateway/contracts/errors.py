# api_gateway/contracts/common/errors.py
"""
Common Error Response Contracts
"""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Single error detail"""
    field: Optional[str] = Field(None, description="Field that caused the error")
    message: str = Field(..., description="Error message")
    code: Optional[str] = Field(None, description="Error code")


class ErrorResponse(BaseModel):
    """Standard error response contract"""
    success: bool = Field(False, description="Always false for errors")
    message: str = Field(..., description="Main error message")
    errors: Optional[List[ErrorDetail]] = Field(None, description="Detailed errors")
    request_id: Optional[str] = Field(None, description="Request tracking ID")
    timestamp: Optional[str] = Field(None, description="Error timestamp")