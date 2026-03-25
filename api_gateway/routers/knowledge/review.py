"""
Review and approval endpoints for KnowledgeIQ.

Phase 1 endpoints:
- SME review submission
- Review status and history
- Review statistics
"""

from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status, Request
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.workspace import get_current_workspace_optional
from core_platform.db.async_session import get_async_session
from api_gateway.contracts.v1.knowledge.review import (
    ReviewSubmitRequest, ReviewSubmitResponse,
    ReviewResponse, ReviewListResponse,
    ReviewStatsResponse
)
from api_gateway.middleware.rate_limit import limiter
from core_platform.entities.core.workspace import Workspace

router = APIRouter(prefix="/reviews", tags=["KnowledgeIQ Reviews"])


@router.post("/{doc_id}/submit", response_model=ReviewSubmitResponse)
@limiter.limit("20 per minute")  # Limit review submissions
async def submit_review(
    request: Request,
    doc_id: UUID,
    request_data: ReviewSubmitRequest,
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional),
    session = Depends(get_async_session),
) -> ReviewSubmitResponse:
    """
    Submit a review for a knowledge item.

    **Frontend Integration Guide:**

    **Purpose:** SME reviews that can approve, reject, or request changes to knowledge items.

    **Required Data:**
    - `doc_id`: UUID of the document to review
    - `decision`: Review decision ("approve", "reject", "request_changes", "needs_more_info")

    **Optional Data:**
    - `comments`: Review comments (max 2000 characters)
    - `scores`: Review scores object:
      ```json
      {
        "accuracy": 8.5,
        "completeness": 7.0,
        "clarity": 9.0,
        "relevance": 8.0
      }
      ```
    - `metadata`: Additional review metadata:
      ```json
      {
        "review_duration_minutes": 15,
        "reviewer_experience": "senior",
        "review_type": "technical"
      }
      ```

    **Response Data:**
    - `review_id`: UUID of the created review
    - `knowledge_item_id`: UUID of the reviewed document
    - `decision`: Review decision
    - `status`: Review status ("completed")
    - `reviewer_id`: UUID of the reviewer
    - `submitted_at`: Submission timestamp
    - `knowledge_item_status`: Updated document status (if approved/rejected)

    **Frontend Flow:**
    1. Display document for review
    2. Show review form with decision options
    3. Allow scoring and comments
    4. Submit review and show confirmation
    5. Update document status based on decision

    **Decision Impact:**
    - `approve`: Document status → "approved" or "published"
    - `reject`: Document status → "draft" (needs revision)
    - `request_changes`: Document status → "draft" (with comments)
    - `needs_more_info`: Document status unchanged (awaiting clarification)

    **Example Usage:**
    ```json
    POST /api/v1/knowledge/reviews/{doc_id}/submit
    {
      "decision": "approve",
      "comments": "Document is accurate and complete. Ready for publication.",
      "scores": {
        "accuracy": 9.0,
        "completeness": 8.5,
        "clarity": 9.0
      }
    }
    ```

    **Rate Limit:** 20 requests per minute
    **Authentication:** Required (JWT token)
    **Permissions:** User must have review permissions for the document
    """
    try:
        # Create KnowledgeIQ service
        from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ
        knowledge_iq = KnowledgeIQ(
            session=session,
            current_user_id=current_user.id,
            request_id=request.headers.get("x-request-id", "unknown"),
            workspace_id=current_workspace.id if current_workspace else None,
            account_id=current_user.account_id,
        )

        # Submit review using KnowledgeIQ
        result = await knowledge_iq.submit_review(
            doc_id=doc_id,
            decision=request_data.decision,
            scores=request_data.scores,
            comments=request_data.comments
        )

        if result.success:
            return ReviewSubmitResponse(
                review_id=result.data["review_id"],
                doc_id=doc_id,
                decision=result.data["decision"],
                status=result.data["status"],
                message=result.message
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND if "not found" in result.message.lower() else status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit review: {str(e)}"
        )


@router.get("/{doc_id}", response_model=ReviewListResponse)
async def get_document_reviews(
    doc_id: UUID,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Page size"),
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional)
) -> ReviewListResponse:
    """
    Get reviews for a specific document.

    Returns paginated list of reviews for the document.
    """
    # TODO: Implement document reviews retrieval
    # 1. Validate document exists
    # 2. Check RBAC permissions
    # 3. Get reviews for document
    # 4. Return paginated results

    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Document reviews retrieval not yet implemented"
    )


@router.get("/review/{review_id}", response_model=ReviewResponse)
async def get_review(
    review_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional)
) -> ReviewResponse:
    """
    Get specific review details.

    Returns detailed information about a review.
    """
    # TODO: Implement review retrieval
    # 1. Get review from database
    # 2. Check RBAC permissions
    # 3. Return review details

    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Review retrieval not yet implemented"
    )


@router.get("", response_model=ReviewListResponse)
async def list_reviews(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Page size"),
    status_filter: Optional[str] = Query(None, description="Filter by review status"),
    decision_filter: Optional[str] = Query(None, description="Filter by review decision"),
    reviewer_id: Optional[UUID] = Query(None, description="Filter by reviewer"),
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional)
) -> ReviewListResponse:
    """
    List reviews in workspace.

    Returns paginated list of reviews with optional filtering.
    """
    # TODO: Implement reviews listing
    # 1. Build query with filters
    # 2. Apply RBAC permissions
    # 3. Return paginated results

    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Reviews listing not yet implemented"
    )


@router.get("/stats", response_model=ReviewStatsResponse)
async def get_review_statistics(
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional)
) -> ReviewStatsResponse:
    """
    Get review statistics for workspace.

    Returns aggregated statistics about reviews.
    """
    # TODO: Implement review statistics
    # 1. Calculate review counts by status/decision
    # 2. Calculate average scores
    # 3. Calculate turnaround times
    # 4. Return statistics

    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Review statistics not yet implemented"
    )


@router.get("/pending")
async def get_pending_reviews(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Page size"),
    current_user: CurrentUser = Depends(get_current_user),
    current_workspace: Optional[Workspace] = Depends(get_current_workspace_optional)
) -> ReviewListResponse:
    """
    Get pending reviews for current user.

    **Frontend Integration Guide:**

    **Purpose:** Returns reviews that need attention from the current user.

    **Query Parameters:**
    - `page`: Page number (default: 1)
    - `page_size`: Items per page (default: 20, max: 100)

    **Response Data:**
    - `reviews`: Array of pending review objects with:
      - `id`: Review UUID
      - `knowledge_item_id`: Document UUID
      - `reviewer_id`: Reviewer UUID
      - `decision`: Review decision (null for pending)
      - `status`: Review status ("pending", "in_progress")
      - `scores`: Review scores (empty for pending)
      - `comments`: Review comments (empty for pending)
      - `created_at`: Review creation timestamp
      - `updated_at`: Last update timestamp
    - `total_count`: Total number of pending reviews
    - `page`: Current page number
    - `page_size`: Page size
    - `has_next`: Whether there are more pages

    **Frontend Flow:**
    1. Display pending reviews dashboard
    2. Show review queue with document titles
    3. Allow users to start reviews
    4. Implement pagination for large queues
    5. Show review priorities and deadlines

    **Example Usage:**
    ```
    GET /api/v1/knowledge/reviews/pending?page=1&page_size=10
    ```

    **Authentication:** Required (JWT token)
    **Permissions:** User must have review permissions
    """
    # TODO: Implement pending reviews
    # 1. Get reviews assigned to current user
    # 2. Filter by pending status
    # 3. Return paginated results

    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Pending reviews not yet implemented"
    )
