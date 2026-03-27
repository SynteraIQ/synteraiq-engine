"""
Q&A endpoints for KnowledgeIQ.

Handles question answering with RAG (Retrieval-Augmented Generation):
- Ask questions to all documents (global knowledge base)
- Ask questions to selected documents (document-specific context)
"""

from typing import List, Optional, Dict, Any, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator
import json
import asyncio

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.workspace import get_current_workspace_optional
from core_platform.db.async_session import get_async_session
from core_platform.entities.core.workspace import Workspace
from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ
from api_gateway.middleware.rate_limit import limiter
from api_gateway.routers.knowledge.qa_telemetry import record_knowledge_qa_telemetry

import logging

_qa_logger = logging.getLogger(__name__)

router = APIRouter(prefix="/qa", tags=["Q&A"])


class QuestionRequest(BaseModel):
    """Request to ask a question."""
    question: str = Field(..., min_length=1, max_length=1000, description="Question to ask")
    context: Optional[Dict[str, Any]] = Field(None, description="Additional context for the question")
    manual_ids: Optional[List[UUID]] = Field(None, description="Manual/reference document IDs for prioritized retrieval")
    max_results: int = Field(5, ge=1, le=20, description="Maximum number of results to return")
    chat_session_id: Optional[UUID] = Field(None, description="Chat session ID for conversation tracking")


class DocumentQuestionRequest(BaseModel):
    """Request to ask a question about specific documents."""
    question: str = Field(..., min_length=1, max_length=1000, description="Question to ask")
    document_ids: Optional[List[UUID]] = Field(None, description="Document IDs to search in")
    manual_ids: Optional[List[UUID]] = Field(None, description="Manual/reference document IDs for prioritized retrieval")
    context: Optional[Dict[str, Any]] = Field(None, description="Additional context for the question")
    max_results: int = Field(5, ge=1, le=20, description="Maximum number of results to return")
    chat_session_id: Optional[UUID] = Field(None, description="Chat session ID for conversation tracking")
    retrieval_mode: Literal["vector", "graph"] = Field(
        "vector",
        description="vector: Pinecone RAG only; graph: vector + knowledge-graph neighborhood context",
    )
    
    @model_validator(mode='after')
    def validate_document_or_manual_ids(self):
        """Validate that at least one of document_ids or manual_ids is provided."""
        if not self.document_ids and not self.manual_ids:
            raise ValueError("At least one of document_ids or manual_ids must be provided")
        return self


class QuestionResponse(BaseModel):
    """Response for question answering."""
    answer: str = Field(..., description="Generated answer")
    citations: List[Dict[str, Any]] = Field(..., description="Source citations")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score")
    processing_time_ms: int = Field(..., description="Processing time in milliseconds")
    context_chunks_used: int = Field(..., description="Number of chunks used for context")
    total_chunks_retrieved: int = Field(..., description="Total chunks retrieved")
    query_type: str = Field(..., description="Type of query (global or document-specific)")
    follow_up_questions: List[str] = Field(default=[], description="Suggested follow-up questions")
    chat_session_id: Optional[UUID] = Field(None, description="Chat session ID for conversation tracking")
    retrieval_mode: str = Field("vector", description="Retrieval strategy used (vector | graph)")
    retrieval_metadata: Optional[Dict[str, Any]] = Field(
        None, description="Timing and graph expansion diagnostics"
    )


@router.post("/ask", response_model=QuestionResponse)
@limiter.limit("30 per minute")  # Limit Q&A requests
async def ask_question(
    request: Request,
    question_request: QuestionRequest,
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional),
    session = Depends(get_async_session)
) -> QuestionResponse:
    """
    Ask a question to the global knowledge base.
    
    This endpoint searches across all documents in the workspace to answer the question.
    Uses RAG (Retrieval-Augmented Generation) with vector similarity search.
    
    **Purpose:** Enable users to ask questions and get answers based on all available knowledge.
    
    **Features:**
    - Vector similarity search across all documents
    - LLM-powered answer generation with citations
    - Confidence scoring
    - Source attribution
    - **Manual prioritization**: Prioritize specific reference manuals/documents
    
    **Use Cases:**
    - General knowledge queries
    - Cross-document information synthesis
    - Research assistance with reference manuals
    - Knowledge discovery
    
    **Example Questions:**
    - "What are the main project requirements?"
    - "How do I submit a proposal?"
    - "What are the approval processes?"
    
    **Manual Prioritization:**
    - Pass `manual_ids` to prioritize specific reference documents (e.g., SOPs, manuals)
    - Manual chunks are retrieved with lower threshold (more permissive)
    - Manual chunks are guaranteed to be included in citations
    - Retrieval is done in 2 phases: manuals first, then other documents
    """
    try:
        # Handle chat session management
        from core_platform.services.chat.chat_session_service import ChatSessionService
        import asyncio
        
        chat_service = ChatSessionService(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown")
        )
        
        # If no session_id provided, create a new chat session
        chat_session_id = question_request.chat_session_id
        if not chat_session_id:
            chat_session = await chat_service.create_session(
                user_id=current_user.id,
                workspace_id=current_workspace.id if current_workspace else None,
                title=None,  # Will be generated asynchronously
                context_metadata={"query_type": "global"}
            )
            chat_session_id = chat_session.id
        
        # Store user question as a message
        await chat_service.add_message(
            session_id=chat_session_id,
            role="user",
            content=question_request.question,
            citation_metadata=None
        )
        
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id if current_workspace else None,
            account_id=current_user.account_id,
        )
        
        # Merge manual_ids into context
        context = question_request.context or {}
        if question_request.manual_ids:
            context["manual_ids"] = [str(manual_id) for manual_id in question_request.manual_ids]
        
        # Ask question using KnowledgeIQ
        result = await knowledge_iq.ask_question(
            query=question_request.question,
            context=context,
            max_results=question_request.max_results
        )
        
        if result.success:
            answer_data = result.data
            if not answer_data:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="No answer data returned"
                )
            
            # Store assistant answer as a message
            await chat_service.add_message(
                session_id=chat_session_id,
                role="assistant",
                content=answer_data["answer"],
                citation_metadata={"citations": answer_data["citations"]}
            )
            
            # Generate session title asynchronously if this is a new session (no title yet)
            if not question_request.chat_session_id:
                # Fire and forget title generation
                asyncio.create_task(
                    chat_service.generate_session_title(chat_session_id, question_request.question)
                )
            
            # Debug logging for follow-up questions
            follow_up_questions = answer_data.get("follow_up_questions", [])
            try:
                await record_knowledge_qa_telemetry(
                    session,
                    account_id=current_user.account_id,
                    workspace_id=current_workspace.id if current_workspace else None,
                    user_id=current_user.id,
                    query_text=question_request.question,
                    processing_time_ms=answer_data["processing_time_ms"],
                    confidence=float(answer_data["confidence"]),
                    context_chunks_used=answer_data.get("context_chunks_used", 0),
                    total_chunks_retrieved=answer_data.get("total_chunks_retrieved", 0),
                    query_kind="global",
                )
            except Exception as exc:
                _qa_logger.warning("Failed to record Q&A telemetry: %s", exc, exc_info=True)

            return QuestionResponse(
                answer=answer_data["answer"],
                citations=answer_data["citations"],
                confidence=answer_data["confidence"],
                processing_time_ms=answer_data["processing_time_ms"],
                context_chunks_used=answer_data.get("context_chunks_used", 0),
                total_chunks_retrieved=answer_data.get("total_chunks_retrieved", 0),
                query_type="global",
                follow_up_questions=follow_up_questions,
                chat_session_id=chat_session_id,
                retrieval_mode=answer_data.get("retrieval_mode", "vector"),
                retrieval_metadata=answer_data.get("retrieval_metadata"),
            )
        else:
            # Check for specific error cases and return appropriate status codes
            if "no documents have been processed" in result.message.lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=result.message
                )
            
    except HTTPException:
        raise
    except Exception as e:
        # Log the error for debugging
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Q&A error: {e}", exc_info=True)
        
        # Return user-friendly error message
        error_msg = str(e)
        if "OPENAI_API_KEY" in error_msg:
            error_msg = "AI service is not configured. Please contact administrator."
        elif "connection" in error_msg.lower():
            error_msg = "Unable to connect to AI service. Please try again later."
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_msg
        )


@router.post("/ask-documents", response_model=QuestionResponse)
@limiter.limit("30 per minute")  # Limit Q&A requests
async def ask_question_to_documents(
    request: Request,
    question_request: DocumentQuestionRequest,
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional),
    session = Depends(get_async_session)
) -> QuestionResponse:
    """
    Ask a question about specific documents.
    
    This endpoint searches only within the specified documents to answer the question.
    Uses RAG (Retrieval-Augmented Generation) with document-filtered vector search.
    
    **Purpose:** Enable users to ask questions about specific documents or document sets.
    
    **Features:**
    - Document-filtered vector similarity search
    - LLM-powered answer generation with citations
    - Confidence scoring
    - Source attribution with document context
    - **Manual prioritization**: Prioritize specific reference manuals within the document set
    
    **Use Cases:**
    - Document-specific queries
    - Comparing information across selected documents
    - Focused research on specific topics with reference manuals
    - Document analysis and summarization
    
    **Example Questions:**
    - "What does this document say about budget requirements?"
    - "How do these two documents differ in their approach?"
    - "What are the key points in the selected documents?"
    
    **Manual Prioritization:**
    - Pass `manual_ids` alongside `document_ids` to prioritize reference manuals
    - Manual chunks are retrieved first with guaranteed inclusion
    - Useful when asking about specific documents while referencing official manuals/SOPs
    """
    try:
        # Handle chat session management
        from core_platform.services.chat.chat_session_service import ChatSessionService
        import asyncio
        
        chat_service = ChatSessionService(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown")
        )
        
        # If no session_id provided, create a new chat session
        chat_session_id = question_request.chat_session_id
        if not chat_session_id:
            chat_session = await chat_service.create_session(
                user_id=current_user.id,
                workspace_id=current_workspace.id if current_workspace else None,
                title=None,  # Will be generated asynchronously
                context_metadata={"query_type": "document-specific"}
            )
            chat_session_id = chat_session.id
        
        # Store user question as a message
        await chat_service.add_message(
            session_id=chat_session_id,
            role="user",
            content=question_request.question,
            citation_metadata=None
        )
        
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id if current_workspace else None,
            account_id=current_user.account_id,
        )
        
        # Prepare context with document IDs and manual IDs
        context = question_request.context or {}
        if question_request.document_ids:
            context["document_ids"] = [str(doc_id) for doc_id in question_request.document_ids]
        if question_request.manual_ids:
            context["manual_ids"] = [str(manual_id) for manual_id in question_request.manual_ids]
        context["retrieval_mode"] = question_request.retrieval_mode
        
        # Ask question using KnowledgeIQ
        result = await knowledge_iq.ask_question(
            query=question_request.question,
            context=context,
            max_results=question_request.max_results
        )
        
        if result.success:
            answer_data = result.data
            if not answer_data:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="No answer data returned"
                )
            
            # Store assistant answer as a message
            await chat_service.add_message(
                session_id=chat_session_id,
                role="assistant",
                content=answer_data["answer"],
                citation_metadata={"citations": answer_data["citations"]}
            )
            
            # Generate session title asynchronously if this is a new session (no title yet)
            if not question_request.chat_session_id:
                # Fire and forget title generation
                asyncio.create_task(
                    chat_service.generate_session_title(chat_session_id, question_request.question)
                )
            
            # Debug logging for follow-up questions
            follow_up_questions = answer_data.get("follow_up_questions", [])
            try:
                await record_knowledge_qa_telemetry(
                    session,
                    account_id=current_user.account_id,
                    workspace_id=current_workspace.id if current_workspace else None,
                    user_id=current_user.id,
                    query_text=question_request.question,
                    processing_time_ms=answer_data["processing_time_ms"],
                    confidence=float(answer_data["confidence"]),
                    context_chunks_used=answer_data.get("context_chunks_used", 0),
                    total_chunks_retrieved=answer_data.get("total_chunks_retrieved", 0),
                    query_kind="document-specific",
                )
            except Exception as exc:
                _qa_logger.warning("Failed to record Q&A telemetry: %s", exc, exc_info=True)

            return QuestionResponse(
                answer=answer_data["answer"],
                citations=answer_data["citations"],
                confidence=answer_data["confidence"],
                processing_time_ms=answer_data["processing_time_ms"],
                context_chunks_used=answer_data.get("context_chunks_used", 0),
                total_chunks_retrieved=answer_data.get("total_chunks_retrieved", 0),
                query_type="document-specific",
                follow_up_questions=follow_up_questions,
                chat_session_id=chat_session_id,
                retrieval_mode=answer_data.get("retrieval_mode", "vector"),
                retrieval_metadata=answer_data.get("retrieval_metadata"),
            )
        else:
            # Check for specific error cases and return appropriate status codes
            if "no documents have been processed" in result.message.lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=result.message
                )
            
    except HTTPException:
        raise
    except Exception as e:
        # Log the error for debugging
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Q&A error: {e}", exc_info=True)
        
        # Return user-friendly error message
        error_msg = str(e)
        if "OPENAI_API_KEY" in error_msg:
            error_msg = "AI service is not configured. Please contact administrator."
        elif "connection" in error_msg.lower():
            error_msg = "Unable to connect to AI service. Please try again later."
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_msg
        )


@router.post("/ask-documents-stream")
async def ask_question_to_documents_stream(
    request: Request,
    question_request: DocumentQuestionRequest,
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional),
    session = Depends(get_async_session)
):
    """
    Stream answers to questions about specific documents.
    
    Returns Server-Sent Events (SSE) stream with incremental answer tokens.
    
    **Purpose:** Enable real-time streaming of answers as they're generated.
    
    **Features:**
    - Document-filtered vector similarity search
    - LLM-powered answer generation with streaming
    - Real-time token-by-token response
    - Source attribution with document context
    
    **Events:**
    - token: Individual answer tokens
    - citations: Citation data (sent after answer complete)
    - metadata: Additional metadata (confidence, timing, etc.)
    - done: Stream completion signal
    - error: Error information
    """
    
    async def event_generator():
        """Generate SSE events for streaming response."""
        try:
            # Handle chat session management
            from core_platform.services.chat.chat_session_service import ChatSessionService
            
            chat_service = ChatSessionService(
                session=session,
                current_user_id=current_user.id,
                request_id=request.headers.get("x-request-id", "unknown")
            )
            
            # If no session_id provided, create a new chat session
            chat_session_id = question_request.chat_session_id
            if not chat_session_id:
                chat_session = await chat_service.create_session(
                    user_id=current_user.id,
                    workspace_id=current_workspace.id if current_workspace else None,
                    title=None,  # Will be generated asynchronously
                    context_metadata={"query_type": "document-specific"}
                )
                chat_session_id = chat_session.id
                
                # Send session_id to client
                yield f"data: {json.dumps({'type': 'session_id', 'session_id': str(chat_session_id)})}\n\n"
            
            # Store user question as a message
            await chat_service.add_message(
                session_id=chat_session_id,
                role="user",
                content=question_request.question,
                citation_metadata=None
            )
            
            # Create KnowledgeIQ service
            knowledge_iq = KnowledgeIQ(
                session=session,
                current_user_id=current_user.id,
                request_id=request.headers.get("x-request-id", "unknown"),
                workspace_id=current_workspace.id if current_workspace else None,
                account_id=current_user.account_id,
            )
            
            # Prepare context with document IDs and manual IDs
            context = question_request.context or {}
            if question_request.document_ids:
                context["document_ids"] = [str(doc_id) for doc_id in question_request.document_ids]
            if question_request.manual_ids:
                context["manual_ids"] = [str(manual_id) for manual_id in question_request.manual_ids]
            context["retrieval_mode"] = question_request.retrieval_mode
            
            # Stream answer using KnowledgeIQ
            full_answer = ""
            
            async for chunk in knowledge_iq.ask_question_stream(
                query=question_request.question,
                context=context,
                max_results=question_request.max_results
            ):
                if chunk["type"] == "token":
                    full_answer += chunk["content"]
                    yield f"data: {json.dumps(chunk)}\n\n"
                    await asyncio.sleep(0)  # Yield control to ensure flushing
                elif chunk["type"] == "citations":
                    yield f"data: {json.dumps(chunk)}\n\n"
                elif chunk["type"] == "metadata":
                    yield f"data: {json.dumps(chunk)}\n\n"
                elif chunk["type"] == "error":
                    yield f"data: {json.dumps(chunk)}\n\n"
                    return
            
            # Store assistant answer as a message
            if full_answer:
                await chat_service.add_message(
                    session_id=chat_session_id,
                    role="assistant",
                    content=full_answer,
                    citation_metadata={"citations": []}  # Citations sent separately
                )
            
            # Generate session title asynchronously if this is a new session
            if not question_request.chat_session_id:
                asyncio.create_task(
                    chat_service.generate_session_title(chat_session_id, question_request.question)
                )
            
            # Send done signal
            yield f"data: {json.dumps({'type': 'done', 'session_id': str(chat_session_id)})}\n\n"
            
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Streaming Q&A error: {e}", exc_info=True)
            
            error_msg = str(e)
            if "OPENAI_API_KEY" in error_msg:
                error_msg = "AI service is not configured. Please contact administrator."
            elif "connection" in error_msg.lower():
                error_msg = "Unable to connect to AI service. Please try again later."
            
            yield f"data: {json.dumps({'type': 'error', 'message': error_msg})}\n\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # Disable nginx buffering
        }
    )


@router.get("/suggestions")
@limiter.limit("20 per minute")  # Limit suggestion requests
async def get_question_suggestions(
    request: Request,
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional),
    session = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get suggested questions based on available documents.
    
    **Purpose:** Help users discover what they can ask about.
    
    **Returns:** List of suggested questions organized by category.
    """
    try:
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id if current_workspace else None,
            account_id=current_user.account_id,
        )
        
        # Get document statistics for suggestions
        # TODO: Implement document analysis for better suggestions
        suggestions = {
            "general": [
                "What are the main topics covered in the documents?",
                "Can you summarize the key information?",
                "What are the most important points?",
                "How do the documents relate to each other?"
            ],
            "specific": [
                "What does this document say about [topic]?",
                "How is [concept] explained?",
                "What are the requirements for [process]?",
                "What are the steps in [procedure]?"
            ],
            "comparative": [
                "How do these documents differ?",
                "What are the similarities between documents?",
                "Which document covers [topic] best?",
                "Compare the approaches in these documents"
            ]
        }
        
        return {"suggestions": suggestions}
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get suggestions: {str(e)}"
        )
