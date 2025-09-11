"""
Q&A endpoints for KnowledgeIQ.

Handles question answering with RAG (Retrieval-Augmented Generation):
- Ask questions to all documents (global knowledge base)
- Ask questions to selected documents (document-specific context)
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel, Field

from api_gateway.dependencies.auth import get_current_user
from api_gateway.dependencies.workspace import get_current_workspace
from core_platform.db.async_session import get_async_session
from core_platform.entities.core.user import User
from core_platform.entities.core.workspace import Workspace
from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ
from api_gateway.middleware.rate_limit import limiter

router = APIRouter(prefix="/qa", tags=["Q&A"])


class QuestionRequest(BaseModel):
    """Request to ask a question."""
    question: str = Field(..., min_length=1, max_length=1000, description="Question to ask")
    context: Optional[Dict[str, Any]] = Field(None, description="Additional context for the question")
    max_results: int = Field(5, ge=1, le=20, description="Maximum number of results to return")


class DocumentQuestionRequest(BaseModel):
    """Request to ask a question about specific documents."""
    question: str = Field(..., min_length=1, max_length=1000, description="Question to ask")
    document_ids: List[UUID] = Field(..., min_items=1, max_items=10, description="Document IDs to search in")
    context: Optional[Dict[str, Any]] = Field(None, description="Additional context for the question")
    max_results: int = Field(5, ge=1, le=20, description="Maximum number of results to return")


class QuestionResponse(BaseModel):
    """Response for question answering."""
    answer: str = Field(..., description="Generated answer")
    citations: List[Dict[str, Any]] = Field(..., description="Source citations")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score")
    processing_time_ms: int = Field(..., description="Processing time in milliseconds")
    context_chunks_used: int = Field(..., description="Number of chunks used for context")
    total_chunks_retrieved: int = Field(..., description="Total chunks retrieved")
    query_type: str = Field(..., description="Type of query (global or document-specific)")


@router.post("/ask", response_model=QuestionResponse)
@limiter.limit("10 per minute")  # Limit Q&A requests
async def ask_question(
    request: Request,
    question_request: QuestionRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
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
    
    **Use Cases:**
    - General knowledge queries
    - Cross-document information synthesis
    - Research assistance
    - Knowledge discovery
    
    **Example Questions:**
    - "What are the main project requirements?"
    - "How do I submit a proposal?"
    - "What are the approval processes?"
    """
    try:
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id
        )
        
        # Ask question using KnowledgeIQ
        result = await knowledge_iq.ask_question(
            query=question_request.question,
            context=question_request.context,
            max_results=question_request.max_results
        )
        
        if result.success:
            answer_data = result.data
            
            return QuestionResponse(
                answer=answer_data["answer"],
                citations=answer_data["citations"],
                confidence=answer_data["confidence"],
                processing_time_ms=answer_data["processing_time_ms"],
                context_chunks_used=answer_data.get("context_chunks_used", 0),
                total_chunks_retrieved=answer_data.get("total_chunks_retrieved", 0),
                query_type="global"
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
@limiter.limit("10 per minute")  # Limit Q&A requests
async def ask_question_to_documents(
    request: Request,
    question_request: DocumentQuestionRequest,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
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
    
    **Use Cases:**
    - Document-specific queries
    - Comparing information across selected documents
    - Focused research on specific topics
    - Document analysis and summarization
    
    **Example Questions:**
    - "What does this document say about budget requirements?"
    - "How do these two documents differ in their approach?"
    - "What are the key points in the selected documents?"
    """
    try:
        # Create KnowledgeIQ service
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id
        )
        
        # Prepare context with document IDs
        context = question_request.context or {}
        context["document_ids"] = [str(doc_id) for doc_id in question_request.document_ids]
        
        # Ask question using KnowledgeIQ
        result = await knowledge_iq.ask_question(
            query=question_request.question,
            context=context,
            max_results=question_request.max_results
        )
        
        if result.success:
            answer_data = result.data
            
            return QuestionResponse(
                answer=answer_data["answer"],
                citations=answer_data["citations"],
                confidence=answer_data["confidence"],
                processing_time_ms=answer_data["processing_time_ms"],
                context_chunks_used=answer_data.get("context_chunks_used", 0),
                total_chunks_retrieved=answer_data.get("total_chunks_retrieved", 0),
                query_type="document-specific"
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


@router.get("/suggestions")
@limiter.limit("20 per minute")  # Limit suggestion requests
async def get_question_suggestions(
    request: Request,
    current_user: User = Depends(get_current_user),
    current_workspace: Workspace = Depends(get_current_workspace),
    session = Depends(get_async_session)
) -> Dict[str, List[str]]:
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
            workspace_id=current_workspace.id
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


@router.post("/public/ask", response_model=QuestionResponse)
async def ask_question_public(
    question_request: QuestionRequest,
    session = Depends(get_async_session)
) -> QuestionResponse:
    """
    Temporary public Q&A endpoint - bypasses all auth.
    Ask a question to the global knowledge base.
    """
    try:
        # Create KnowledgeIQ service with test user/workspace
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=UUID("098f30b0-8a90-4d6a-9385-da8837cd9138"),  # test user
            request_id="unknown",
            workspace_id=UUID("a4e992f6-6978-48f1-8b33-1edf38fbd948")  # test workspace
        )
        
        # Ask question using KnowledgeIQ
        result = await knowledge_iq.ask_question(
            query=question_request.question,
            context=question_request.context,
            max_results=question_request.max_results
        )
        
        if result.success:
            answer_data = result.data
            
            return QuestionResponse(
                answer=answer_data["answer"],
                citations=answer_data["citations"],
                confidence=answer_data["confidence"],
                processing_time_ms=answer_data["processing_time_ms"],
                context_chunks_used=answer_data.get("context_chunks_used", 0),
                total_chunks_retrieved=answer_data.get("total_chunks_retrieved", 0),
                query_type="global"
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


@router.post("/public/ask-documents", response_model=QuestionResponse)
async def ask_question_to_documents_public(
    question_request: DocumentQuestionRequest,
    session = Depends(get_async_session)
) -> QuestionResponse:
    """
    Temporary public Q&A endpoint for specific documents - bypasses all auth.
    Ask a question about specific documents.
    """
    try:
        # Create KnowledgeIQ service with test user/workspace
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=UUID("098f30b0-8a90-4d6a-9385-da8837cd9138"),  # test user
            request_id="unknown",
            workspace_id=UUID("a4e992f6-6978-48f1-8b33-1edf38fbd948")  # test workspace
        )
        
        # Prepare context with document IDs
        context = question_request.context or {}
        context["document_ids"] = [str(doc_id) for doc_id in question_request.document_ids]
        
        # Ask question using KnowledgeIQ
        result = await knowledge_iq.ask_question(
            query=question_request.question,
            context=context,
            max_results=question_request.max_results
        )
        
        if result.success:
            answer_data = result.data
            
            return QuestionResponse(
                answer=answer_data["answer"],
                citations=answer_data["citations"],
                confidence=answer_data["confidence"],
                processing_time_ms=answer_data["processing_time_ms"],
                context_chunks_used=answer_data.get("context_chunks_used", 0),
                total_chunks_retrieved=answer_data.get("total_chunks_retrieved", 0),
                query_type="document-specific"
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
