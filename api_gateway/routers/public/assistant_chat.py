"""
Assistant Chat Router

SynteraIQ Website Assistant chat endpoint with knowledge base grounding.
"""

import logging
import time
from typing import Dict, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status, Request, Body
from fastapi.responses import JSONResponse

from api_gateway.contracts.v1.public.assistant_chat import (
    AssistantChatRequest,
    AssistantChatResponse
)
from api_gateway.dependencies.common import get_request_id, get_client_ip, get_user_agent
from api_gateway.middleware.rate_limit import limiter
from core_platform.services.assistant.service import AssistantService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/assistant", tags=["Assistant Chat"])


@router.post(
    "/chat",
    summary="SynteraIQ Website Assistant Chat",
    description=(
        "Chat endpoint for SynteraIQ Website Assistant with knowledge base grounding. "
        "Answers questions using ONLY the provided KB context. Returns citations from sources."
    ),
    response_model=AssistantChatResponse
)
@limiter.limit("30 per minute")  # Rate limit for assistant endpoint
async def assistant_chat(
    request: Request,
    chat_request: AssistantChatRequest = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
) -> AssistantChatResponse:
    """
    Process a chat message with SynteraIQ Website Assistant.

    The assistant answers questions using ONLY the knowledge base context.
    If the KB doesn't contain the answer, it will inform the user and suggest
    how to get help or contact support.

    Args:
        chat_request: Chat message request with session_id and message
        request_id: Request ID for tracing
        client_ip: Client IP address
        user_agent: User agent string

    Returns:
        AssistantChatResponse with:
        - session_id: Session ID for conversation continuity
        - text: AI-generated reply
        - citations: List of citations from knowledge base

    Raises:
        400: If message is invalid
        429: If rate limit exceeded
        500: If processing fails
    """
    start_time = time.time()
    trace_id = str(uuid4())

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

        logger.info(
            "Processing assistant chat message",
            extra={
                "request_id": request_id,
                "trace_id": trace_id,
                "client_ip": client_ip,
                "session_id": chat_request.session_id,
                "message_length": len(message)
            }
        )

        # Process message using service
        chat_service = AssistantService()
        result = await chat_service.process_message(
            message=message,
            session_id=chat_request.session_id,
            trace_id=trace_id
        )

        # Calculate latency
        latency_ms = int((time.time() - start_time) * 1000)

        # Structured logging
        logger.info(
            "Assistant chat message processed successfully",
            extra={
                "request_id": request_id,
                "trace_id": trace_id,
                "session_id": result["session_id"],
                "query": message[:100],  # First 100 chars
                "latency_ms": latency_ms,
                "citations_count": len(result.get("citations", [])),
                "response_length": len(result["text"])
            }
        )

        return AssistantChatResponse(
            session_id=result["session_id"],
            text=result["text"],
            citations=result.get("citations", [])
        )

    except HTTPException:
        raise
    except Exception as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error(
            f"Error processing assistant chat message: {e}",
            exc_info=True,
            extra={
                "request_id": request_id,
                "trace_id": trace_id,
                "client_ip": client_ip,
                "latency_ms": latency_ms
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to process message: {str(e)}", "code": "PROCESSING_ERROR"}
        )

