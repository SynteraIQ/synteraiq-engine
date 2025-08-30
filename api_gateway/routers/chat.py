"""
Clean Architecture Chat Router

Follows clean architecture principles:
- No Pydantic models in router signatures 
- Uses validators for input validation
- Uses services for business logic
- Uses mappers for response transformation
- Returns plain dictionaries
"""

import logging
from typing import Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, status, Request, Response, Body
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.validators.chat import ChatValidator
from api_gateway.mappers.chat import ChatMapper
from api_gateway.dependencies.common import get_request_id, get_client_ip, get_user_agent
from api_gateway.utils.audit import audit_logger, AuditAction
from api_gateway.middleware.cache import add_cache_headers, CacheControl
from api_gateway.middleware.rate_limit import limiter
from api_gateway.utils.background import run_in_background, task_manager
from core_platform.db.async_session import get_async_session
from core_platform.services.chat_service import ChatService
from api_gateway.dependencies.auth import get_current_user, CurrentUser

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post(
    "/message",
    summary="Send Chat Message",
    description="Send a message to the chat assistant and get a response"
)
@limiter.limit("50 per minute")  # Reasonable limit for chat interactions
async def send_message(
    request: Request,
    request_data: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Process a chat message and return AI response.
    
    This is a simplified MVP implementation:
    - No conversation history tracking
    - Each message is processed independently
    - Agent type determines the assistant behavior
    
    Args:
        request_data: Chat message request data
        current_user: Authenticated user
        session: Database session
        
    Returns:
        Chat response with AI-generated content
        
    Raises:
        400: If message is invalid
        401: If not authenticated
        500: If processing fails
    """
    # Validate input
    is_valid, validated_data, error_msg = ChatValidator.validate_chat_message(request_data)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )
    
    try:
        # Additional validation for message content
        message = validated_data["message"].strip()
        if not message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Message cannot be empty", "code": "EMPTY_MESSAGE"}
            )
        
        # Validate agent type
        agent_type = validated_data.get("agent_type", "general")
        is_valid_agent, agent_error = ChatValidator.validate_agent_type(agent_type)
        if not is_valid_agent:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": agent_error, "code": "INVALID_AGENT"}
            )
        
        # Get user and account info from CurrentUser object
        user_id = current_user.id
        account_id = current_user.account_id
        workspace_id = current_user.workspace_id
        
        logger.info(
            f"Processing chat message for user: {current_user.email}",
            extra={
                "request_id": request_id,
                "workspace_id": str(workspace_id),
                "account_id": str(account_id),
                "user_id": str(user_id),
                "agent_type": agent_type,
                "message_length": len(message)
            }
        )

        # Initialize chat service
        chat_service = ChatService(session)
        
        # Process message using service (synchronous for MVP)
        response_data = await chat_service.process_message(
            message=message,
            agent_type=agent_type,
            workspace_id=workspace_id,
            user_id=user_id,
            account_id=account_id,
            context=validated_data.get("context", {})
        )
        
        # Audit log chat interaction
        audit_logger.log(
            action=AuditAction.CHAT_MESSAGE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="chat_message",
            entity_id=None,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "agent_type": agent_type,
                "message_length": len(message),
                "workspace_id": str(workspace_id),
                "processing_type": "sync",
                "user_email": current_user.email
            }
        )
        
        # Transform to response using mapper
        return ChatMapper.to_message_response_dict(
            response_data=response_data,
            agent_type=agent_type,
            session_id=validated_data.get("session_id")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat processing error: {e}", exc_info=True)
        
        # Audit log failed chat interaction
        audit_logger.log(
            action=AuditAction.CHAT_MESSAGE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="chat_message",
            entity_id=None,
            success=False,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "error": str(e),
                "agent_type": validated_data.get("agent_type", "unknown"),
                "user_email": current_user.email
            }
        )
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to process message: {str(e)}", "code": "PROCESSING_ERROR"}
        )


@router.get(
    "/agents",
    summary="List Available Agents",
    description="Get list of available chat agents"
)
@limiter.limit("100 per minute")  # High limit for config data
async def list_agents(
    request: Request,
    current_user: CurrentUser = Depends(get_current_user),
    response: Response = None,
) -> Dict[str, Any]:
    """
    Get list of available chat agents.
    
    Returns:
        List of agent configurations
    """
    logger.info(f"Listing agents for user: {current_user.email}")
    
    # Add cache headers for agent config (semi-static data)
    # if response:
        # add_cache_headers(
        #     response,
        #     cache_control=CacheControl.private(300),  # Cache for 5 minutes
        #     etag="chat-agents-v1"
        # )
    
    # Transform to response using mapper
    return ChatMapper.to_agents_response_dict()


@router.get(
    "/health",
    summary="Chat Service Health",
    description="Check if chat service is available"
)
@limiter.limit("200 per minute")  # High limit for health checks
async def health_check(
    request: Request,
    response: Response = None,
) -> Dict[str, Any]:
    """
    Check chat service health.
    
    Returns:
        Service status
    """
    logger.info("Chat health check requested")
    
    # Add cache headers for health check
    # if response:
        # add_cache_headers(
        #     response,
        #     cache_control=CacheControl.public(30),  # Cache for 30 seconds
        #     etag=None  # Dynamic health status
        # )
    
    # Transform to response using mapper
    return ChatMapper.to_health_response_dict()


@router.get(
    "/tasks/{task_id}",
    summary="Get Chat Task Status",
    description="Get status of a background chat processing task"
)
@limiter.limit("100 per minute")  # High limit for status checks
async def get_task_status(
    request: Request,
    task_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    response: Response = None,
) -> Dict[str, Any]:
    """
    Get status of a background chat processing task.
    
    This endpoint supports future background processing capabilities.
    For now, returns a simple status check.
    
    Args:
        task_id: Task identifier
        current_user: Authenticated user
        response: HTTP response object
        
    Returns:
        Task status information
    """
    logger.info(f"Checking task status: {task_id} for user: {current_user.email}")
    
    # For MVP, use simple task status check
    # In production, this would check actual background task status
    task_result = task_manager.get_task_status(task_id) if task_manager else None
    
    if task_result:
        # Cache headers handled by middleware
        # if response and task_result.status in ["completed", "failed"]:
        #     # add_cache_headers(
        #     #     response,
        #     #     cache_control=CacheControl.private(300),  # Cache completed tasks
        #     #     etag=f"task-{task_id}-{task_result.status}"
        #     # )
        
        return {
            "task_id": task_id,
            "status": task_result.status,
            "result": task_result.result if task_result.status == "completed" else None,
            "error": task_result.error if task_result.status == "failed" else None,
            "progress": task_result.progress,
            "created_at": task_result.created_at.isoformat() if task_result.created_at else None,
            "updated_at": task_result.updated_at.isoformat() if task_result.updated_at else None,
        }
    else:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": f"Task {task_id} not found or expired",
                "code": "TASK_NOT_FOUND"
            }
        )