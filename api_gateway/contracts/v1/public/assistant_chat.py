"""
Assistant Chat API Contracts

Contracts for SynteraIQ Website Assistant chat endpoint with knowledge base grounding.
"""

from typing import List, Optional
from pydantic import BaseModel, Field


class AssistantChatRequest(BaseModel):
    """Request for assistant chat endpoint."""
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    message: str = Field(..., min_length=1, max_length=2000, description="User message")


class Citation(BaseModel):
    """Citation from knowledge base grounding."""
    title: str = Field(..., description="Title or name of the source document")
    snippet: str = Field(..., description="Relevant text snippet from the source")
    source: str = Field(..., description="Source identifier (e.g., file name, URL)")


class AssistantChatResponse(BaseModel):
    """Response from assistant chat endpoint."""
    session_id: str = Field(..., description="Session ID for conversation continuity")
    text: str = Field(..., description="AI-generated reply")
    citations: List[Citation] = Field(default_factory=list, description="Citations from knowledge base")


