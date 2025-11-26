"""
Clean Architecture Chat Router

Follows clean architecture principles:
- No Pydantic models in router signatures
- Uses validators for input validation
- Uses services for business logic
- Uses mappers for response transformation
- Returns plain dictionaries
"""

import json
import logging
from typing import Optional, Dict, Any, AsyncGenerator
from uuid import UUID
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status, Request, Response, Body
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.validators.chat import ChatValidator
from api_gateway.mappers.chat import ChatMapper
from api_gateway.dependencies.common import get_request_id, get_client_ip, get_user_agent
from api_gateway.utils.audit import audit_logger, AuditAction
from api_gateway.middleware.cache import add_cache_headers, CacheControl
from api_gateway.middleware.rate_limit import limiter
from api_gateway.utils.background import run_in_background, task_manager
from core_platform.db.async_session import get_async_session
from core_platform.services.chat_service import ChatService, ChatServiceError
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

        # Normalize session_id: treat "None" (string) as None
        session_id = validated_data.get("session_id")
        if session_id == "None" or session_id == "null":
            session_id = None
        if session_id:
            # Validate session_id is a valid UUID if provided
            try:
                from uuid import UUID
                UUID(str(session_id))
            except (ValueError, TypeError):
                logger.warning(
                    "Invalid session_id format, treating as None",
                    extra={"request_id": request_id, "session_id": session_id}
                )
                session_id = None

        # Get user and account info from CurrentUser object
        user_id = current_user.id
        account_id = current_user.account_id
        workspace_id = current_user.workspace_id

        # If no session_id provided, get or create session based on workspace
        from core_platform.services.chat.chat_session_service import ChatSessionService

        # Determine playbook_id from workspace
        # TODO: In future, look up workspace's playbook from config
        # For now, all workspaces use "capex" playbook (this is a CapEx platform)
        playbook_id = "capex" if workspace_id else None

        if not session_id:
            # Get or create playbook-scoped session (per user + workspace)
            chat_session_service = ChatSessionService(
                session=session,
                current_user_id=current_user.id,
                request_id=request_id
            )

            chat_session = await chat_session_service.get_or_create_playbook_session(
                user_id=user_id,
                workspace_id=workspace_id,
                account_id=account_id,
                playbook_id=playbook_id or "unified"
            )

            session_id = chat_session.id
            await session.commit()  # Commit session creation

        logger.info(
            f"Processing chat message for user: {current_user.email}",
            extra={
                "request_id": request_id,
                "workspace_id": str(workspace_id) if workspace_id else None,
                "account_id": str(account_id),
                "user_id": str(user_id),
                "playbook_id": playbook_id,
                "session_id": str(session_id) if session_id else None,
                "message_length": len(message)
            }
        )

        chat_service = ChatService(session, current_user_id=current_user.id, request_id=request_id)

        # Build context with playbook_id for agent resolution
        request_context = validated_data.get("context", {})
        request_context["playbook_id"] = playbook_id

        try:
            response_data = await chat_service.process_message(
                message=message,
                workspace_id=workspace_id,
                user_id=user_id,
                account_id=account_id,
                context=request_context,
                session_id=session_id
            )
        except ChatServiceError as exc:
            logger.warning(
                "Chat service error",
                extra={
                    "request_id": request_id,
                    "user_id": str(user_id),
                    "workspace_id": str(workspace_id),
                    "code": exc.code,
                },
            )
            raise HTTPException(
                status_code=exc.status_code,
                detail={
                    "message": exc.message,
                    "code": exc.code,
                    "details": exc.details,
                },
            ) from exc

        # Audit log chat interaction
        audit_logger.log(
            action=AuditAction.DATA_EXPORT,  # Using generic data action for chat
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="chat_message",
            entity_id=None,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "message_length": len(message),
                "workspace_id": str(workspace_id) if workspace_id else None,
                "processing_type": "sync",
                "user_email": current_user.email
            }
        )

        # Transform to response using mapper
        mapped_response = ChatMapper.to_message_response_dict(
            response_data=response_data,
            session_id=str(session_id) if session_id else ""
        )

        logger.info(
            f"🚀 API_ROUTER: Returning final response to client",
            extra={
                "mapped_response_keys": list(mapped_response.keys()),
                "has_response_key": "response" in mapped_response,
                "response_has_dynamic_components": "dynamic_components" in mapped_response.get("response", {}),
                "final_dynamic_components": mapped_response.get("response", {}).get("dynamic_components"),
                "final_dynamic_components_count": len(mapped_response.get("response", {}).get("dynamic_components", [])),
                "request_id": request_id,
            }
        )

        return mapped_response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat processing error: {e}", exc_info=True)

        # Audit log failed chat interaction
        audit_logger.log(
            action=AuditAction.DATA_EXPORT,  # Using generic data action for chat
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
                "user_email": current_user.email
            }
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to process message: {str(e)}", "code": "PROCESSING_ERROR"}
        )


@router.post(
    "/message/stream",
    summary="Send Chat Message (Streaming)",
    description="Send a message and receive streaming SSE response as it's generated"
)
@limiter.limit("50 per minute")
async def stream_chat_message(
    request: Request,
    request_data: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> StreamingResponse:
    """
    Process a chat message and stream AI response via Server-Sent Events (SSE).

    Returns chunks as they're generated:
    - content: Partial text from LLM
    - tool_start: Tool execution notification
    - tool_result: Tool result with dynamic components
    - suggestions: Follow-up suggestions
    - done: Stream complete with session/message IDs

    Example SSE output:
        data: {"type": "content", "chunk": "Here's the "}
        data: {"type": "content", "chunk": "budget summary"}
        data: {"type": "tool_result", "dynamic_components": [...]}
        data: {"type": "done", "session_id": "xxx"}
    """
    # Validate input
    is_valid, validated_data, error_msg = ChatValidator.validate_chat_message(request_data)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )

    message = validated_data["message"].strip()
    if not message:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": "Message cannot be empty", "code": "EMPTY_MESSAGE"}
        )

    # Normalize session_id
    session_id = validated_data.get("session_id")
    if session_id == "None" or session_id == "null":
        session_id = None
    if session_id:
        try:
            UUID(str(session_id))
        except (ValueError, TypeError):
            session_id = None

    user_id = current_user.id
    account_id = current_user.account_id
    workspace_id = current_user.workspace_id
    playbook_id = "capex" if workspace_id else None

    # Get or create session if needed
    from core_platform.services.chat.chat_session_service import ChatSessionService

    if not session_id:
        chat_session_service = ChatSessionService(
            session=session,
            current_user_id=current_user.id,
            request_id=request_id
        )
        chat_session = await chat_session_service.get_or_create_playbook_session(
            user_id=user_id,
            workspace_id=workspace_id,
            account_id=account_id,
            playbook_id=playbook_id or "unified"
        )
        session_id = chat_session.id
        await session.commit()

    logger.info(
        f"Starting streaming chat for user: {current_user.email}",
        extra={
            "request_id": request_id,
            "workspace_id": str(workspace_id) if workspace_id else None,
            "session_id": str(session_id) if session_id else None,
        }
    )

    chat_service = ChatService(session, current_user_id=current_user.id, request_id=request_id)

    request_context = validated_data.get("context", {})
    request_context["playbook_id"] = playbook_id

    async def generate_sse() -> AsyncGenerator[str, None]:
        """Generate SSE events from chat service stream."""
        try:
            async for chunk in chat_service.process_message_stream(
                message=message,
                workspace_id=workspace_id,
                user_id=user_id,
                account_id=account_id,
                context=request_context,
                session_id=session_id
            ):
                # Format as SSE: data: {json}\n\n
                yield f"data: {json.dumps(chunk)}\n\n"

        except Exception as e:
            logger.error(f"Streaming error: {e}", exc_info=True)
            error_chunk = {
                "type": "error",
                "error": str(e),
                "code": "STREAMING_ERROR",
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            yield f"data: {json.dumps(error_chunk)}\n\n"

    return StreamingResponse(
        generate_sse(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        }
    )


@router.get(
    "/tools",
    summary="List Accessible Chat Tools",
    description="Return chat tools the current user can invoke"
)
@limiter.limit("60 per minute")
async def list_chat_tools(
    request: Request,
    playbook_id: Optional[str] = None,
    locale: Optional[str] = None,
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    logger.info(
        "Listing accessible chat tools",
        extra={
            "user_id": str(current_user.id),
            "account_id": str(current_user.account_id),
            "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
            "request_id": request_id,
        }
    )

    playbook_uuid: Optional[UUID] = None
    if playbook_id:
        try:
            playbook_uuid = UUID(playbook_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Invalid playbook_id", "code": "INVALID_PLAYBOOK_ID"}
            )

    chat_service = ChatService(
        session=session,
        current_user_id=current_user.id,
        request_id=request_id
    )

    try:
        tools_response = await chat_service.list_accessible_tools(
            user_id=current_user.id,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            playbook_id=playbook_uuid,
            locale=locale,
        )
    except ChatServiceError as exc:
        logger.warning(
            "Chat service error while listing tools",
            extra={
                "request_id": request_id,
                "user_id": str(current_user.id),
                "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
                "code": exc.code,
            },
        )
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "message": exc.message,
                "code": exc.code,
                "details": exc.details,
            },
        ) from exc

    return ChatMapper.to_tool_list_response(tools_response.get("tools", []))


@router.post(
    "/tools/{tool_name}",
    summary="Execute Chat Tool",
    description="Execute a registered chat tool on behalf of the current user"
)
@limiter.limit("30 per minute")
async def execute_chat_tool(
    request: Request,
    tool_name: str,
    request_data: Dict[str, Any] = Body(default={}),
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    is_valid, validated_data, error_msg = ChatValidator.validate_tool_execution(request_data or {})
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )

    chat_service = ChatService(
        session=session,
        current_user_id=current_user.id,
        request_id=request_id
    )

    playbook_id = validated_data.get("playbook_id")
    locale = validated_data.get("locale")
    payload = validated_data.get("payload", {})

    logger.info(
        "Executing chat tool",
        extra={
            "tool": tool_name,
            "user_id": str(current_user.id),
            "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
            "request_id": request_id,
        }
    )

    try:
        result = await chat_service.execute_tool(
            tool_name=tool_name,
            payload=payload,
            user_id=current_user.id,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            playbook_id=playbook_id,
            locale=locale,
        )
    except ChatServiceError as exc:
        logger.warning(
            "Chat service error while executing tool",
            extra={
                "tool": tool_name,
                "request_id": request_id,
                "user_id": str(current_user.id),
                "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
                "code": exc.code,
            },
        )
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "message": exc.message,
                "code": exc.code,
                "details": exc.details,
            },
        ) from exc

    if not result.get("success"):
        error_code = result.get("code", "TOOL_EXECUTION_ERROR")
        status_map = {
            "PERMISSION_DENIED": status.HTTP_403_FORBIDDEN,
            "TOOL_NOT_FOUND": status.HTTP_404_NOT_FOUND,
            "INVALID_PAYLOAD": status.HTTP_422_UNPROCESSABLE_ENTITY,
        }
        raise HTTPException(
            status_code=status_map.get(error_code, status.HTTP_400_BAD_REQUEST),
            detail={
                "message": result.get("error", "Tool execution failed"),
                "code": error_code,
                "details": result.get("details", {}),
            }
        )

    return ChatMapper.to_tool_execution_response(result)


@router.get(
    "/agents",
    summary="List Available Agents",
    description="Get list of available chat agents"
)
@limiter.limit("100 per minute")  # High limit for config data
async def list_agents(
    request: Request,
    current_user: CurrentUser = Depends(get_current_user),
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
            "result": task_result.result if str(task_result.status) == "completed" else None,
            "error": task_result.error if str(task_result.status) == "failed" else None,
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


# ========== Chat Session Management Endpoints ==========

@router.post(
    "/sessions",
    summary="Create Chat Session",
    description="Create a new chat session"
)
@limiter.limit("50 per minute")
async def create_chat_session(
    request: Request,
    request_data: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Create a new chat session.

    Args:
        request_data: Session creation data (workspace_id, title, context_metadata)
        current_user: Authenticated user
        session: Database session

    Returns:
        Created chat session
    """
    from core_platform.services.chat.chat_session_service import ChatSessionService
    from api_gateway.contracts.v1.chat import ChatSessionModel

    try:
        # Validate required fields
        workspace_id = request_data.get("workspace_id")
        if not workspace_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "workspace_id is required", "code": "MISSING_WORKSPACE_ID"}
            )

        title = request_data.get("title")
        context_metadata = request_data.get("context_metadata", {})

        logger.info(f"Creating chat session for user {current_user.id} in workspace {workspace_id}")

        # Create session using service
        chat_service = ChatSessionService(
            session=session,
            current_user_id=current_user.id,
            request_id=request_id
        )

        chat_session = await chat_service.create_session(
            user_id=current_user.id,
            workspace_id=workspace_id,
            title=title,
            context_metadata=context_metadata
        )

        # Convert to response model
        session_model = ChatSessionModel.from_orm(chat_session)

        return {
            "session": session_model.dict()
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create chat session: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to create session: {str(e)}", "code": "SESSION_CREATION_ERROR"}
        )


@router.get(
    "/sessions",
    summary="List Chat Sessions",
    description="List chat sessions for the current user in their current workspace"
)
@limiter.limit("100 per minute")
async def list_chat_sessions(
    request: Request,
    limit: int = 50,
    offset: int = 0,
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List chat sessions for the authenticated user in their current workspace.

    Args:
        limit: Maximum results (default: 50, max: 100)
        offset: Result offset for pagination
        current_user: Authenticated user (includes workspace_id from token)
        session: Database session

    Returns:
        List of chat sessions for the user in their current workspace
    """
    from core_platform.services.chat.chat_session_service import ChatSessionService
    from api_gateway.contracts.v1.chat import ChatSessionModel

    try:
        # Validate limit
        if limit < 1 or limit > 100:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Limit must be between 1 and 100", "code": "INVALID_LIMIT"}
            )

        logger.info(f"Listing chat sessions for user {current_user.id} in workspace {current_user.workspace_id}")

        # Get sessions using service
        chat_service = ChatSessionService(
            session=session,
            current_user_id=current_user.id,
            request_id=request_id
        )

        # Use workspace_id from current_user token
        sessions = await chat_service.list_user_sessions(
            user_id=current_user.id,
            workspace_id=current_user.workspace_id,  # From JWT token
            limit=limit,
            offset=offset
        )

        # Convert to response models
        session_models = [ChatSessionModel.from_orm(s).dict() for s in sessions]

        return {
            "sessions": session_models,
            "total": len(session_models)
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to list chat sessions: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to list sessions: {str(e)}", "code": "SESSION_LIST_ERROR"}
        )


@router.post(
    "/context-session",
    summary="Open Context Chat Session",
    description="Get or create a chat session scoped to a specific row/entity"
)
@limiter.limit("50 per minute")
async def open_context_session(
    request: Request,
    request_data: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Ensure a context-scoped chat session exists and return suggestions."""
    from pydantic import ValidationError
    from core_platform.services.chat.chat_session_service import ChatSessionService
    from api_gateway.contracts.v1.chat import (
        OpenContextSessionRequest,
        ChatSessionModel,
    )

    try:
        req_model = OpenContextSessionRequest(**request_data)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": "Invalid context payload", "code": "VALIDATION_ERROR", "errors": exc.errors()},
        ) from exc

    row_context = {
        "context_type": req_model.context_type,
        "context_id": req_model.context_id,
        "title": req_model.title,
        "metadata": req_model.metadata,
    }

    chat_session_service = ChatSessionService(
        session=session,
        current_user_id=current_user.id,
        request_id=request_id,
    )
    chat_service = ChatService(session, current_user_id=current_user.id, request_id=request_id)

    chat_session = await chat_session_service.get_or_create_context_session(
        user_id=current_user.id,
        workspace_id=current_user.workspace_id,
        context_type=req_model.context_type,
        context_id=req_model.context_id,
        title=req_model.title,
        context_metadata=req_model.metadata,
    )

    suggestions = await chat_service.get_suggestions(
        user_id=current_user.id,
        workspace_id=current_user.workspace_id,
        context={"row_context": row_context},
    )

    return {
        "session": ChatSessionModel.from_orm(chat_session).dict(),
        "suggestions": suggestions,
        "context": row_context,
    }


@router.get(
    "/sessions/{session_id}",
    summary="Get Chat Session",
    description="Get a chat session with its messages"
)
@limiter.limit("100 per minute")
async def get_chat_session(
    request: Request,
    session_id: str,
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get a chat session with its messages.

    Args:
        session_id: Chat session ID
        current_user: Authenticated user
        session: Database session

    Returns:
        Chat session with messages
    """
    from core_platform.services.chat.chat_session_service import ChatSessionService
    from api_gateway.contracts.v1.chat import ChatSessionWithMessagesModel
    from uuid import UUID

    try:
        logger.info(f"Getting chat session {session_id} for user {current_user.id}")

        # Get session using service
        chat_service = ChatSessionService(
            session=session,
            current_user_id=current_user.id,
            request_id=request_id
        )

        chat_session = await chat_service.get_session_with_messages(UUID(session_id))

        if not chat_session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"message": "Chat session not found", "code": "SESSION_NOT_FOUND"}
            )

        # Verify ownership
        if chat_session.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"message": "Not authorized to access this session", "code": "UNAUTHORIZED"}
            )

        # Convert to response model
        session_model = ChatSessionWithMessagesModel.from_orm(chat_session)

        return {
            "session": session_model.dict()
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get chat session: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to get session: {str(e)}", "code": "SESSION_GET_ERROR"}
        )


@router.put(
    "/sessions/{session_id}/title",
    summary="Update Chat Session Title",
    description="Update the title of a chat session"
)
@limiter.limit("50 per minute")
async def update_chat_session_title(
    request: Request,
    session_id: str,
    request_data: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Update the title of a chat session.

    Args:
        session_id: Chat session ID
        request_data: Update data (title)
        current_user: Authenticated user
        session: Database session

    Returns:
        Updated chat session
    """
    from core_platform.services.chat.chat_session_service import ChatSessionService
    from api_gateway.contracts.v1.chat import ChatSessionModel
    from uuid import UUID

    try:
        # Validate required fields
        title = request_data.get("title")
        if not title or not title.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "title is required and cannot be empty", "code": "MISSING_TITLE"}
            )

        logger.info(f"Updating title for chat session {session_id}")

        # Update session using service
        chat_service = ChatSessionService(
            session=session,
            current_user_id=current_user.id,
            request_id=request_id
        )

        updated_session = await chat_service.update_session_title(
            session_id=UUID(session_id),
            title=title.strip(),
            user_id=current_user.id
        )

        if not updated_session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"message": "Chat session not found", "code": "SESSION_NOT_FOUND"}
            )

        # Convert to response model
        session_model = ChatSessionModel.from_orm(updated_session)

        return {
            "session": session_model.dict()
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update chat session title: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to update title: {str(e)}", "code": "SESSION_UPDATE_ERROR"}
        )


@router.delete(
    "/sessions/{session_id}",
    summary="Delete Chat Session",
    description="Delete a chat session and all its messages"
)
@limiter.limit("50 per minute")
async def delete_chat_session(
    request: Request,
    session_id: str,
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Delete a chat session and all its messages.

    Args:
        session_id: Chat session ID
        current_user: Authenticated user
        session: Database session

    Returns:
        Deletion status
    """
    from core_platform.services.chat.chat_session_service import ChatSessionService
    from uuid import UUID

    try:
        logger.info(f"Deleting chat session {session_id}")

        # Delete session using service
        chat_service = ChatSessionService(
            session=session,
            current_user_id=current_user.id,
            request_id=request_id
        )

        deleted = await chat_service.delete_session(
            session_id=UUID(session_id),
            user_id=current_user.id
        )

        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"message": "Chat session not found", "code": "SESSION_NOT_FOUND"}
            )

        return {
            "success": True,
            "message": "Chat session deleted successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete chat session: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to delete session: {str(e)}", "code": "SESSION_DELETE_ERROR"}
        )
