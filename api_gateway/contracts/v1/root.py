"""
Root endpoint contracts.
"""

from pydantic import BaseModel, Field


class RootResponse(BaseModel):
    """Root endpoint response."""
    message: str = Field(..., description="Welcome message")
    version: str = Field(..., description="API version")
    docs: str = Field(..., description="Documentation URL")
    health: str = Field(..., description="Health check URL")


class LegacyHealthResponse(BaseModel):
    """Legacy health endpoint response."""
    status: str = Field(..., description="Health status")
    message: str = Field(..., description="Health message")
    timestamp: str = Field(..., description="Current timestamp")
    caller: str = Field(..., description="Caller information")