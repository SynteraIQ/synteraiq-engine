"""
Chat Router for API Gateway

Simple chat endpoint for MVP - processes messages without conversation history.
"""

import logging
from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.token_service import decode_token
from core_platform.services.chat_service import ChatService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])
security = HTTPBearer()

# ============================================================================
# Request/Response Schemas
# ============================================================================

class ChatMessageRequest(BaseModel):
    """Request schema for chat messages."""
    message: str
    agent_type: Optional[str] = "general"
    context: Optional[Dict[str, Any]] = None
    session_id: Optional[str] = None  # For future use

class ChatMessageResponse(BaseModel):
    """Response schema for chat messages."""
    success: bool
    response: Dict[str, Any]
    session_id: Optional[str] = None  # For future use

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
                detail="Invalid authentication credentials"
            )
        return payload
    except Exception as e:
        logger.error(f"Token validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials"
        )

# ============================================================================
# Chat Endpoints
# ============================================================================

@router.post(
    "/message",
    response_model=ChatMessageResponse,
    summary="Send Chat Message",
    description="Send a message to the chat assistant and get a response"
)
async def send_message(
    request: ChatMessageRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Process a chat message and return AI response.
    
    This is a simplified MVP implementation:
    - No conversation history tracking
    - Each message is processed independently
    - Agent type determines the assistant behavior
    
    Args:
        request: Chat message request
        current_user: Authenticated user
        session: Database session
        
    Returns:
        Chat response with AI-generated content
        
    Raises:
        400: If message is invalid
        401: If not authenticated
        500: If processing fails
    """
    try:
        # Validate message
        if not request.message or not request.message.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Message cannot be empty"
            )
        
        # Get user and account info
        user_id = UUID(current_user.get("user_id", current_user.get("sub")))
        account_id = current_user.get("account_id")
        workspace_id = current_user.get("workspace_id")
        if account_id:
            account_id = UUID(account_id)
        
        logger.info(f"Workspace ID: {workspace_id}")
        logger.info(f"Account ID: {account_id}")
        logger.info(f"User ID: {user_id}")

        # Initialize chat service
        chat_service = ChatService(session)
        
        # Process message based on agent type
        response = await chat_service.process_message(
            message=request.message,
            agent_type=request.agent_type,
            workspace_id=workspace_id,
            user_id=user_id,
            account_id=account_id,
            context=request.context
        )
        
        # Format response
        return ChatMessageResponse(
            success=True,
            response={
                "id": f"msg-{datetime.utcnow().timestamp()}",
                "text": response["content"],
                "timestamp": datetime.utcnow().isoformat(),
                "agent": request.agent_type,
                "metadata": response.get("metadata", {})
            },
            session_id=request.session_id  # Echo back for future use
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat processing error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process message: {str(e)}"
        )

@router.get(
    "/agents",
    summary="List Available Agents",
    description="Get list of available chat agents"
)
async def list_agents(
    current_user: dict = Depends(get_current_user)
):
    """
    Get list of available chat agents.
    
    Returns:
        List of agent configurations
    """
    return {
        "agents": [
            {
                "id": "general",
                "name": "General Assistant",
                "description": "General purpose chat assistant",
                "capabilities": ["general_qa", "help", "guidance"]
            },
            {
                "id": "capex",
                "name": "CapEx Assistant",
                "description": "Capital expenditure proposal assistant",
                "capabilities": ["capex_creation", "capex_validation", "capex_guidance"]
            },
            {
                "id": "aop",
                "name": "AOP Assistant",
                "description": "Annual operating plan assistant",
                "capabilities": ["aop_upload", "aop_validation", "budget_analysis"]
            }
        ]
    }

@router.get(
    "/health",
    summary="Chat Service Health",
    description="Check if chat service is available"
)
async def health_check():
    """
    Check chat service health.
    
    Returns:
        Service status
    """
    return {
        "status": "healthy",
        "service": "chat",
        "timestamp": datetime.utcnow().isoformat()
    }