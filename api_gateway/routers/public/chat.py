"""
Public Chat Router

Public-facing chat endpoints for website integration.
No authentication required, but rate-limited.
"""

import logging
from typing import Dict, Any, AsyncGenerator
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status, Request, Body
from fastapi.responses import StreamingResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.public.chat import PublicChatRequest, PublicChatResponse
from api_gateway.dependencies.common import get_request_id, get_client_ip, get_user_agent
from api_gateway.middleware.rate_limit import limiter
from core_platform.services.public.beezops_chat_service import BeezOpsChatService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Public Chat"])


@router.post(
    "",
    summary="Send Chat Message (Public)",
    description="Send a message to the BeezOps Strategic Assistant (public, anonymous endpoint)",
    response_model=PublicChatResponse
)
@limiter.limit("20 per minute")  # Rate limit for public endpoint
async def send_public_chat_message(
    request: Request,
    chat_request: PublicChatRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
) -> PublicChatResponse:
    """
    Process a chat message from the BeezOps website and return AI response.

    This is a public, anonymous endpoint with rate limiting.
    No authentication required.

    Args:
        chat_request: Chat message request
        request_id: Request ID for tracing
        client_ip: Client IP address
        user_agent: User agent string

    Returns:
        Chat response with AI-generated reply

    Raises:
        400: If message is invalid
        429: If rate limit exceeded
        500: If processing fails
    """
    try:
        # Validate message length
        message = chat_request.message.strip()
        if not message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Message cannot be empty", "code": "EMPTY_MESSAGE"}
            )

        if len(message) > 2000:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Message too long (max 2000 characters)", "code": "MESSAGE_TOO_LONG"}
            )

        # Generate trace_id
        trace_id = str(uuid4())

        logger.info(
            "Processing public chat message",
            extra={
                "request_id": request_id,
                "trace_id": trace_id,
                "client_ip": client_ip,
                "session_id": chat_request.session_id,
                "message_length": len(message),
                "page_context": chat_request.page_context
            }
        )

        # Process message using service
        chat_service = BeezOpsChatService()
        result = await chat_service.process_message(
            message=message,
            session_id=chat_request.session_id,
            channel=chat_request.channel,
            page_context=chat_request.page_context,
            trace_id=trace_id
        )

        logger.info(
            "Public chat message processed successfully",
            extra={
                "request_id": request_id,
                "trace_id": trace_id,
                "session_id": result["session_id"],
                "reply_length": len(result["reply_text"])
            }
        )

        return PublicChatResponse(
            reply_text=result["reply_text"],
            session_id=result["session_id"],
            trace_id=result["trace_id"]
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Error processing public chat message: {e}",
            exc_info=True,
            extra={
                "request_id": request_id,
                "client_ip": client_ip
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to process message: {str(e)}", "code": "PROCESSING_ERROR"}
        )


@router.post(
    "/stream",
    summary="Send Chat Message (Streaming, Public)",
    description="Send a message and receive streaming SSE response (public, anonymous endpoint)"
)
@limiter.limit("20 per minute")
async def stream_public_chat_message(
    request: Request,
    chat_request: PublicChatRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
) -> StreamingResponse:
    """
    Process a chat message and stream AI response via Server-Sent Events (SSE).

    This is a public, anonymous endpoint with rate limiting.
    No authentication required.

    Returns chunks as they're generated:
    - content: Partial text from LLM
    - done: Stream complete with session_id and trace_id

    Example SSE output:
        data: {"type": "content", "chunk": "Here's the "}
        data: {"type": "content", "chunk": "answer"}
        data: {"type": "done", "session_id": "xxx", "trace_id": "yyy"}
    """
    import json
    from datetime import datetime, timezone

    try:
        # Validate message
        message = chat_request.message.strip()
        if not message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Message cannot be empty", "code": "EMPTY_MESSAGE"}
            )

        if len(message) > 2000:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Message too long (max 2000 characters)", "code": "MESSAGE_TOO_LONG"}
            )

        trace_id = str(uuid4())

        logger.info(
            "Starting streaming public chat",
            extra={
                "request_id": request_id,
                "trace_id": trace_id,
                "client_ip": client_ip,
                "session_id": chat_request.session_id
            }
        )

        chat_service = BeezOpsChatService()

        async def generate_sse() -> AsyncGenerator[str, None]:
            """Generate SSE events from chat service."""
            try:
                # For now, we'll use non-streaming and simulate streaming
                # In the future, we can enhance the service to support true streaming
                result = await chat_service.process_message(
                    message=message,
                    session_id=chat_request.session_id,
                    channel=chat_request.channel,
                    page_context=chat_request.page_context,
                    trace_id=trace_id
                )

                # Simulate streaming by chunking the response
                reply_text = result["reply_text"]
                chunk_size = 20  # Characters per chunk

                for i in range(0, len(reply_text), chunk_size):
                    chunk = reply_text[i:i + chunk_size]
                    yield f"data: {json.dumps({'type': 'content', 'chunk': chunk})}\n\n"

                # Send done event
                done_data = {
                    'type': 'done',
                    'session_id': result['session_id'],
                    'trace_id': result['trace_id']
                }
                yield f"data: {json.dumps(done_data)}\n\n"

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

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in streaming public chat: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to process message: {str(e)}", "code": "PROCESSING_ERROR"}
        )

