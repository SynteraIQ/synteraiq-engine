"""
Chat Contracts - API request/response models

Defines Pydantic models for chat-related API operations.
"""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse


class ChatMessageRequest(BaseRequest):
    """Request model for chat messages"""
    message: str = Field(..., min_length=1, max_length=5000, description="Chat message")
    agent_type: Optional[str] = Field("general", description="Type of agent to use")
    context: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional context")
    session_id: Optional[str] = Field(None, description="Session ID for conversation tracking")


class ChatMessageResponse(BaseResponse):
    """Response model for chat messages"""
    success: bool
    response: Dict[str, Any]
    session_id: Optional[str] = None


class ChatAgentInfo(BaseModel):
    """Information about a chat agent"""
    id: str
    name: str
    description: str
    capabilities: List[str]


class ChatAgentsResponse(BaseResponse):
    """Response for listing chat agents"""
    agents: List[ChatAgentInfo]


class ChatHealthResponse(BaseResponse):
    """Response for chat health check"""
    status: str
    service: str
    timestamp: str