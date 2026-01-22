"""
Simple OpenAI Chat Router for GMR CapEx-only deployment.

Direct OpenAI integration without RAG/retrieval - just conversational AI.
"""

import logging
import os
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Request, Body
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
import json
from datetime import datetime, timezone

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.common import get_request_id
from api_gateway.middleware.rate_limit import limiter
from core_platform.db.async_session import get_async_session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])

# OpenAI client initialization
try:
    from openai import AsyncOpenAI
    _openai_client = None

    def get_openai_client():
        """Get or create OpenAI client."""
        global _openai_client
        if _openai_client is None:
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY environment variable not set")
            _openai_client = AsyncOpenAI(api_key=api_key)
        return _openai_client
except ImportError:
    logger.error("OpenAI package not installed. Install with: pip install openai")
    _openai_client = None

    def get_openai_client():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OpenAI client not available. Install openai package."
        )


@router.post(
    "/message",
    summary="Send Chat Message",
    description="Send a message to OpenAI and get a response (simple chat, no RAG)"
)
@limiter.limit("50 per minute")
async def send_message(
    request: Request,
    request_data: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Process a chat message and return OpenAI response.

    Simple implementation without RAG/retrieval - just direct OpenAI chat.

    Args:
        request_data: Chat message request with 'message' field
        current_user: Authenticated user
        session: Database session (not used for simple chat)

    Returns:
        Chat response with AI-generated content
    """
    try:
        # Validate input
        message = request_data.get("message", "").strip()
        if not message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Message cannot be empty", "code": "EMPTY_MESSAGE"}
            )

        # Get model from env or use default
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

        # Build messages array (simple conversation)
        messages = request_data.get("messages", [])
        if not messages:
            # If no history, start with system message and user message
            messages = [
                {
                    "role": "system",
                    "content": "You are a helpful assistant for Capital Expenditure (CapEx) management. "
                               "Help users with questions about proposals, budgets, and approvals."
                },
                {
                    "role": "user",
                    "content": message
                }
            ]
        else:
            # Append new message to existing conversation
            messages.append({
                "role": "user",
                "content": message
            })

        logger.info(
            f"Processing chat message for user: {current_user.email}",
            extra={
                "request_id": request_id,
                "user_id": str(current_user.id),
                "message_length": len(message),
                "model": model
            }
        )

        # Call OpenAI
        client = get_openai_client()
        response = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.7,
            max_tokens=1000
        )

        # Extract response
        ai_message = response.choices[0].message.content
        model_used = response.model
        tokens_used = response.usage.total_tokens if response.usage else None

        logger.info(
            f"Chat response generated",
            extra={
                "request_id": request_id,
                "model": model_used,
                "tokens": tokens_used
            }
        )

        # Return response
        return {
            "success": True,
            "response": {
                "content": ai_message,
                "model": model_used,
                "tokens": tokens_used,
                "timestamp": datetime.now(timezone.utc).isoformat()
            },
            "session_id": None,  # Simple chat doesn't track sessions
            "request_id": request_id
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat processing error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to process message: {str(e)}", "code": "PROCESSING_ERROR"}
        )


@router.post(
    "/message/stream",
    summary="Send Chat Message (Streaming)",
    description="Send a message and receive streaming SSE response"
)
@limiter.limit("50 per minute")
async def stream_chat_message(
    request: Request,
    request_data: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> StreamingResponse:
    """
    Process a chat message and stream OpenAI response via Server-Sent Events.
    """
    try:
        message = request_data.get("message", "").strip()
        if not message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Message cannot be empty", "code": "EMPTY_MESSAGE"}
            )

        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

        messages = request_data.get("messages", [])
        if not messages:
            messages = [
                {
                    "role": "system",
                    "content": "You are a helpful assistant for Capital Expenditure (CapEx) management."
                },
                {
                    "role": "user",
                    "content": message
                }
            ]
        else:
            messages.append({"role": "user", "content": message})

        client = get_openai_client()

        async def generate_sse():
            """Generate SSE events from OpenAI stream."""
            try:
                stream = await client.chat.completions.create(
                    model=model,
                    messages=messages,
                    temperature=0.7,
                    max_tokens=1000,
                    stream=True
                )

                async for chunk in stream:
                    if chunk.choices and len(chunk.choices) > 0:
                        delta = chunk.choices[0].delta
                        if delta.content:
                            event = {
                                "type": "content",
                                "chunk": delta.content,
                                "timestamp": datetime.now(timezone.utc).isoformat()
                            }
                            yield f"data: {json.dumps(event)}\n\n"

                # Send done event
                done_event = {
                    "type": "done",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
                yield f"data: {json.dumps(done_event)}\n\n"

            except Exception as e:
                logger.error(f"Streaming error: {e}", exc_info=True)
                error_event = {
                    "type": "error",
                    "error": str(e),
                    "code": "STREAMING_ERROR",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
                yield f"data: {json.dumps(error_event)}\n\n"

        return StreamingResponse(
            generate_sse(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Streaming chat error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to stream message: {str(e)}", "code": "STREAMING_ERROR"}
        )


@router.get(
    "/health",
    summary="Chat Service Health",
    description="Check if chat service is available"
)
@limiter.limit("200 per minute")
async def health_check(request: Request) -> Dict[str, Any]:
    """Check chat service health."""
    try:
        # Test OpenAI client availability
        api_key = os.getenv("OPENAI_API_KEY")
        client_available = api_key is not None

        return {
            "status": "healthy" if client_available else "degraded",
            "service": "simple_openai_chat",
            "openai_configured": client_available,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    except Exception as e:
        logger.error(f"Health check error: {e}")
        return {
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }


