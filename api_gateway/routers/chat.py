"""
Chat Router for API Gateway

Handles chat interactions with AI assistants following the layered architecture.
"""

import logging
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from api_gateway.services.core.token_service import decode_token
from core_platform.services.chat_service import ChatService
from core_platform.exceptions import (
    ValidationException,
    ResourceNotFoundException,
    UnauthorizedException
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])
security = HTTPBearer()

# ============================================================================
# Request/Response Schemas
# ============================================================================

class ChatMessageRequest(BaseModel):
    """Request schema for chat messages."""
    message: str = Field(..., description="User's message to the assistant")
    agent_type: Optional[str] = Field("general", description="Type of assistant agent")
    context: Optional[Dict[str, Any]] = Field(None, description="Additional context for the assistant")
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    include_history: bool = Field(True, description="Include conversation history in context")

class ChatMessageResponse(BaseModel):
    """Response schema for chat messages."""
    success: bool
    message_id: str
    content: str
    agent: Dict[str, str]
    timestamp: str
    session_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    suggested_actions: List[Dict[str, str]] = Field(default_factory=list)

class AgentInfo(BaseModel):
    """Information about an available agent."""
    id: str
    name: str
    description: str
    capabilities: List[str]
    domain: Optional[str] = None
    status: str = "active"

class AgentListResponse(BaseModel):
    """Response with list of available agents."""
    agents: List[AgentInfo]
    default_agent: str

class ConversationHistoryRequest(BaseModel):
    """Request for conversation history."""
    session_id: Optional[str] = None
    agent_type: Optional[str] = None
    limit: int = Field(10, gt=0, le=100)
    offset: int = Field(0, ge=0)

class ConversationHistoryResponse(BaseModel):
    """Response with conversation history."""
    messages: List[Dict[str, Any]]
    total: int
    session_id: Optional[str] = None
    has_more: bool

class UploadContextResponse(BaseModel):
    """Response for context file upload."""
    success: bool
    context_id: str
    files_processed: int
    file_details: List[Dict[str, Any]]
    message: str

# ============================================================================
# Dependencies
# ============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """Get current user from JWT token."""
    try:
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "message": "Invalid authentication credentials",
                    "code": "INVALID_TOKEN"
                }
            )
        return payload
    except Exception as e:
        logger.error(f"Token validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "message": "Could not validate credentials",
                "code": "AUTH_ERROR"
            }
        )

# ============================================================================
# Chat Endpoints
# ============================================================================

@router.post(
    "/message",
    response_model=ChatMessageResponse,
    summary="Send Chat Message",
    description="Send a message to the chat assistant and get an AI-powered response",
    responses={
        201: {"description": "Message processed successfully"},
        400: {"description": "Invalid request"},
        401: {"description": "Not authenticated"},
        500: {"description": "Server error"}
    }
)
async def send_message(
    request: ChatMessageRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Process a chat message and return AI response.
    
    Features:
    - Context-aware responses based on agent type
    - Conversation history support
    - Multi-agent specialization
    """
    try:
        # Validate message
        if not request.message or not request.message.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Message cannot be empty",
                    "code": "EMPTY_MESSAGE",
                    "field": "message"
                }
            )
        
        # Extract user information
        user_id = UUID(current_user.get("user_id", current_user.get("sub")))
        account_id = current_user.get("account_id")
        if account_id:
            account_id = UUID(account_id)
        
        # Initialize chat service
        chat_service = ChatService(
            session=session,
            current_user_id=user_id,
            request_id=f"chat-{datetime.utcnow().timestamp()}"
        )
        
        # Process message
        logger.info(f"Processing chat message for user {user_id}, agent: {request.agent_type}")
        
        response = await chat_service.process_message(
            message=request.message,
            agent_type=request.agent_type,
            user_id=user_id,
            account_id=account_id,
            context=request.context,
            session_id=request.session_id,
            include_history=request.include_history
        )
        
        # Format response
        return ChatMessageResponse(
            success=True,
            message_id=response["message_id"],
            content=response["content"],
            agent={
                "type": request.agent_type,
                "name": response.get("agent_name", "Assistant"),
                "domain": response.get("agent_domain")
            },
            timestamp=datetime.utcnow().isoformat(),
            session_id=response.get("session_id", request.session_id),
            metadata=response.get("metadata", {}),
            suggested_actions=response.get("suggested_actions", [])
        )
        
    except ValidationException as e:
        logger.warning(f"Validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR"
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat processing error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to process message. Please try again.",
                "code": "PROCESSING_ERROR"
            }
        )

@router.get(
    "/agents",
    response_model=AgentListResponse,
    summary="List Available Agents",
    description="Get list of available chat agents and their capabilities"
)
async def list_agents(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Get list of available chat agents.
    
    Returns agents available to the current user based on their permissions.
    """
    try:
        user_id = UUID(current_user.get("user_id", current_user.get("sub")))
        
        chat_service = ChatService(
            session=session,
            current_user_id=user_id
        )
        
        agents_data = await chat_service.get_available_agents(user_id)
        
        return AgentListResponse(
            agents=[
                AgentInfo(
                    id=agent["id"],
                    name=agent["name"],
                    description=agent["description"],
                    capabilities=agent["capabilities"],
                    domain=agent.get("domain"),
                    status=agent.get("status", "active")
                )
                for agent in agents_data["agents"]
            ],
            default_agent=agents_data["default_agent"]
        )
        
    except Exception as e:
        logger.error(f"Error listing agents: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to retrieve agents",
                "code": "AGENT_LIST_ERROR"
            }
        )

@router.post(
    "/history",
    response_model=ConversationHistoryResponse,
    summary="Get Conversation History",
    description="Retrieve chat conversation history"
)
async def get_conversation_history(
    request: ConversationHistoryRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Get conversation history for the current user.
    
    Can filter by session_id or agent_type.
    """
    try:
        user_id = UUID(current_user.get("user_id", current_user.get("sub")))
        
        chat_service = ChatService(
            session=session,
            current_user_id=user_id
        )
        
        history = await chat_service.get_conversation_history(
            user_id=user_id,
            session_id=request.session_id,
            agent_type=request.agent_type,
            limit=request.limit,
            offset=request.offset
        )
        
        return ConversationHistoryResponse(
            messages=history["messages"],
            total=history["total"],
            session_id=request.session_id,
            has_more=history["has_more"]
        )
        
    except Exception as e:
        logger.error(f"Error retrieving history: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to retrieve conversation history",
                "code": "HISTORY_ERROR"
            }
        )

@router.delete(
    "/history",
    summary="Clear Conversation History",
    description="Clear chat conversation history for a session or agent"
)
async def clear_conversation_history(
    session_id: Optional[str] = None,
    agent_type: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_async_session)
):
    """
    Clear conversation history.
    
    Can clear by session_id, agent_type, or all history for the user.
    """
    try:
        user_id = UUID(current_user.get("user_id", current_user.get("sub")))
        
        chat_service = ChatService(
            session=db_session,
            current_user_id=user_id
        )
        
        result = await chat_service.clear_conversation_history(
            user_id=user_id,
            session_id=session_id,
            agent_type=agent_type
        )
        
        return {
            "success": True,
            "message": result["message"],
            "cleared_count": result["cleared_count"]
        }
        
    except Exception as e:
        logger.error(f"Error clearing history: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to clear conversation history",
                "code": "CLEAR_HISTORY_ERROR"
            }
        )

@router.post(
    "/context/upload",
    response_model=UploadContextResponse,
    summary="Upload Context Files",
    description="Upload files to provide context for chat interactions"
)
async def upload_context_files(
    files: List[UploadFile] = File(...),
    description: str = Form(...),
    agent_type: Optional[str] = Form(None),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Upload files to be used as context for chat queries.
    
    Files are temporarily stored and can be referenced in subsequent queries.
    """
    try:
        # Validate file sizes
        max_size = 10 * 1024 * 1024  # 10MB per file
        max_files = 5
        
        if len(files) > max_files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": f"Maximum {max_files} files allowed",
                    "code": "TOO_MANY_FILES",
                    "field": "files"
                }
            )
        
        for file in files:
            file_size = 0
            content = await file.read()
            file_size = len(content)
            await file.seek(0)  # Reset file pointer
            
            if file_size > max_size:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail={
                        "message": f"File {file.filename} exceeds 10MB limit",
                        "code": "FILE_TOO_LARGE",
                        "field": "files"
                    }
                )
        
        user_id = UUID(current_user.get("user_id", current_user.get("sub")))
        
        chat_service = ChatService(
            session=session,
            current_user_id=user_id
        )
        
        # Process files
        result = await chat_service.process_context_files(
            files=files,
            description=description,
            agent_type=agent_type,
            user_id=user_id
        )
        
        return UploadContextResponse(
            success=True,
            context_id=result["context_id"],
            files_processed=result["files_processed"],
            file_details=result["file_details"],
            message="Files uploaded successfully. Use context_id in your chat queries."
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading context files: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to upload context files",
                "code": "UPLOAD_ERROR"
            }
        )

@router.get(
    "/suggest-agent",
    summary="Suggest Best Agent",
    description="Get suggestion for the best agent to handle a query"
)
async def suggest_agent_for_query(
    query: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Suggest the best agent for a given query.
    
    Useful for UI to pre-select the appropriate agent.
    """
    try:
        if not query or not query.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Query cannot be empty",
                    "code": "EMPTY_QUERY",
                    "field": "query"
                }
            )
        
        user_id = UUID(current_user.get("user_id", current_user.get("sub")))
        
        chat_service = ChatService(
            session=session,
            current_user_id=user_id
        )
        
        suggestion = await chat_service.suggest_agent(query=query, user_id=user_id)
        
        return {
            "success": True,
            "suggested_agent": suggestion["suggested_agent"],
            "confidence": suggestion["confidence"],
            "reason": suggestion["reason"],
            "alternatives": suggestion.get("alternatives", [])
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error suggesting agent: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to suggest agent",
                "code": "SUGGESTION_ERROR"
            }
        )

@router.get(
    "/health",
    summary="Chat Service Health",
    description="Check if chat service is available"
)
async def health_check():
    """
    Check chat service health.
    
    Returns service status and capabilities.
    """
    return {
        "status": "healthy",
        "service": "chat",
        "version": "2.0",
        "features": [
            "multi_agent",
            "conversation_history",
            "context_upload",
            "agent_suggestion"
        ],
        "timestamp": datetime.utcnow().isoformat()
    }