"""
Chat Contracts - API request/response models

Defines Pydantic models for chat-related API operations.
"""

from enum import Enum
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse


class ChatMessageRequest(BaseRequest):
    """Request model for chat messages"""
    message: str = Field(..., min_length=1, max_length=5000, description="Chat message")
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


class ChatToolSchema(BaseModel):
    """Describes a tool that chat agents can invoke."""
    name: str
    description: str
    required_permissions: List[str] = Field(default_factory=list)
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    output_schema: Dict[str, Any] = Field(default_factory=dict)


class ListChatToolsResponse(BaseResponse):
    """Response envelope for available chat tools."""
    tools: List[ChatToolSchema]


class ExecuteChatToolRequest(BaseRequest):
    """Request payload for executing a chat tool."""
    payload: Dict[str, Any] = Field(default_factory=dict, description="Tool input payload")
    playbook_id: Optional[UUID] = Field(default=None, description="Optional playbook context")
    locale: Optional[str] = Field(default=None, description="Preferred locale for formatting")


class ExecuteChatToolResponse(BaseResponse):
    """Response payload after executing a chat tool."""
    success: bool = True
    result: Optional[Dict[str, Any]] = Field(default=None, description="Tool result when successful")
    error: Optional[str] = Field(default=None, description="Error message if execution failed")
    code: Optional[str] = Field(default=None, description="Machine-readable error code when failed")
    details: Optional[Dict[str, Any]] = Field(default=None, description="Additional error details")


# ========== Chat Session Management Contracts ==========

class ChatMessageModel(BaseModel):
    """Model for a chat message"""
    id: UUID
    chat_session_id: UUID
    role: str
    content: str
    citation_metadata: Optional[Dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ChatSessionModel(BaseModel):
    """Model for a chat session"""
    id: UUID
    user_id: UUID
    # workspace_id is optional to support account-level or global sessions
    workspace_id: Optional[UUID] = None
    title: Optional[str] = None
    context_metadata: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ChatSessionWithMessagesModel(ChatSessionModel):
    """Model for a chat session with its messages"""
    messages: List[ChatMessageModel] = Field(default_factory=list)

    class Config:
        from_attributes = True


class CreateChatSessionRequest(BaseModel):
    """Request to create a new chat session"""
    workspace_id: UUID = Field(..., description="Workspace ID")
    title: Optional[str] = Field(None, max_length=500, description="Optional session title")
    context_metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Optional context metadata")


class CreateChatSessionResponse(BaseResponse):
    """Response for creating a chat session"""
    session: ChatSessionModel


class UpdateChatSessionTitleRequest(BaseModel):
    """Request to update chat session title"""
    title: str = Field(..., min_length=1, max_length=500, description="New session title")


class UpdateChatSessionTitleResponse(BaseResponse):
    """Response for updating chat session title"""
    session: ChatSessionModel


class ListChatSessionsRequest(BaseModel):
    """Request to list chat sessions"""
    workspace_id: Optional[UUID] = Field(None, description="Optional workspace filter")
    limit: int = Field(50, ge=1, le=100, description="Maximum number of results")
    offset: int = Field(0, ge=0, description="Result offset for pagination")


class ListChatSessionsResponse(BaseResponse):
    """Response for listing chat sessions"""
    sessions: List[ChatSessionModel]
    total: int = Field(..., description="Total count of sessions")


class OpenContextSessionRequest(BaseModel):
    """Request for opening a context-scoped chat session"""
    context_type: str = Field(..., min_length=1, description="Type of context (e.g., proposal, approval)")
    context_id: str = Field(..., min_length=1, description="Unique identifier for the context entity")
    title: Optional[str] = Field(None, description="Friendly title for the context entity")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata for the context")


class OpenContextSessionResponse(BaseResponse):
    """Response for opening a context-scoped chat session"""
    session: ChatSessionModel
    suggestions: List[str] = Field(default_factory=list, description="Context-aware suggestions")
    context: Dict[str, Any] = Field(default_factory=dict, description="Echoed context payload")


class GetChatSessionResponse(BaseResponse):
    """Response for getting a chat session with messages"""
    session: ChatSessionWithMessagesModel


class DeleteChatSessionResponse(BaseResponse):
    """Response for deleting a chat session"""
    success: bool = Field(..., description="Whether deletion was successful")
    message: str = Field(..., description="Status message")


# ========== Streaming Contracts ==========

class StreamingChunkType(str, Enum):
    """Types of streaming chunks - using Enum for type safety"""
    CONTENT = "content"          # Text content chunk
    TOOL_START = "tool_start"    # Tool execution starting
    TOOL_RESULT = "tool_result"  # Tool execution result
    SUGGESTIONS = "suggestions"  # Follow-up suggestions
    ERROR = "error"              # Error occurred
    DONE = "done"                # Stream complete


class StreamingChatChunk(BaseModel):
    """
    Model for SSE streaming chat response chunks.

    Each chunk represents a partial response that can be:
    - Content: Partial text from LLM
    - Tool: Tool execution notification
    - Suggestions: Follow-up suggestions
    - Done: Stream completion signal
    """
    type: str = Field(..., description="Chunk type: content, tool_start, tool_result, suggestions, error, done")

    # For content chunks
    chunk: Optional[str] = Field(None, description="Partial text content")

    # For tool chunks
    tool_name: Optional[str] = Field(None, description="Name of tool being executed")
    tool_result: Optional[Dict[str, Any]] = Field(None, description="Tool execution result")

    # For dynamic components (can come with tool_result or at end)
    dynamic_components: Optional[List[Dict[str, Any]]] = Field(None, description="Dynamic UI components")

    # For suggestions
    suggestions: Optional[List[str]] = Field(None, description="Follow-up suggestions")

    # For error chunks
    error: Optional[str] = Field(None, description="Error message")
    code: Optional[str] = Field(None, description="Error code")

    # For done chunks
    session_id: Optional[str] = Field(None, description="Chat session ID")
    message_id: Optional[str] = Field(None, description="Message ID for the complete response")

    # Metadata
    timestamp: Optional[str] = Field(None, description="ISO timestamp of chunk")
