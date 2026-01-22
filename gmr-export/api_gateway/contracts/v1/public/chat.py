"""
Public Chat API Contracts

Contracts for public website chat endpoints (anonymous, rate-limited).
"""

from typing import Optional
from pydantic import BaseModel, Field


class PublicChatRequest(BaseModel):
    """Request for public chat endpoint."""
    message: str = Field(..., min_length=1, max_length=2000, description="User message")
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    channel: str = Field(default="web", description="Channel identifier (e.g., 'web', 'mobile')")
    page_context: Optional[str] = Field(None, description="Current page/route context")


class PublicChatResponse(BaseModel):
    """Response from public chat endpoint."""
    reply_text: str = Field(..., description="AI-generated reply")
    session_id: str = Field(..., description="Session ID for conversation continuity")
    trace_id: Optional[str] = Field(None, description="Trace ID for server logs")

