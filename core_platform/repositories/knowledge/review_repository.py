"""
Review Repository - Data access layer for SME review workflows
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.knowledge.review import Review
from core_platform.entities.enums import ReviewStatus, ReviewDecision
from core_platform.repositories.base_repository import BaseRepository

class ReviewRepository(BaseRepository[Review]):
    """Repository for review data operations"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(Review, session)
    
    async def get_by_knowledge_item(
        self,
        knowledge_item_id: UUID,
        include_scores: bool = True
    ) -> List[Review]:
        """
        Get reviews for a knowledge item.
        
        Args:
            knowledge_item_id: Knowledge item ID
            include_scores: Whether to include review scores
            
        Returns:
            List of reviews for the knowledge item
        """
        stmt = select(Review).where(
            and_(
                Review.knowledge_item_id == knowledge_item_id,
                Review.deleted_at.is_(None)
            )
        ).order_by(desc(Review.created_at))
        
        if include_scores:
            stmt = stmt.options(selectinload(Review.scores))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_reviewer(
        self,
        reviewer_id: UUID,
        status_filter: Optional[ReviewStatus] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Review]:
        """
        Get reviews by a specific reviewer.
        
        Args:
            reviewer_id: Reviewer user ID
            status_filter: Optional status filter
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of reviews by the reviewer
        """
        stmt = select(Review).where(
            and_(
                Review.reviewer_id == reviewer_id,
                Review.deleted_at.is_(None)
            )
        )
        
        if status_filter:
            stmt = stmt.where(Review.status == status_filter)
        
        stmt = stmt.order_by(desc(Review.created_at))
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_pending_reviews(
        self,
        workspace_id: UUID,
        reviewer_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Review]:
        """
        Get pending reviews for a workspace.
        
        Args:
            workspace_id: Workspace ID
            reviewer_id: Optional specific reviewer ID
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of pending reviews
        """
        stmt = select(Review).join(
            Review.knowledge_item
        ).where(
            and_(
                Review.knowledge_item.has(workspace_id=workspace_id),
                Review.status == ReviewStatus.PENDING,
                Review.deleted_at.is_(None)
            )
        )
        
        if reviewer_id:
            stmt = stmt.where(Review.reviewer_id == reviewer_id)
        
        stmt = stmt.order_by(Review.created_at)  # Oldest first
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_in_progress_reviews(
        self,
        workspace_id: UUID,
        reviewer_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Review]:
        """
        Get in-progress reviews for a workspace.
        
        Args:
            workspace_id: Workspace ID
            reviewer_id: Optional specific reviewer ID
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of in-progress reviews
        """
        stmt = select(Review).join(
            Review.knowledge_item
        ).where(
            and_(
                Review.knowledge_item.has(workspace_id=workspace_id),
                Review.status == ReviewStatus.IN_PROGRESS,
                Review.deleted_at.is_(None)
            )
        )
        
        if reviewer_id:
            stmt = stmt.where(Review.reviewer_id == reviewer_id)
        
        stmt = stmt.order_by(Review.updated_at)  # Most recently updated first
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_completed_reviews(
        self,
        workspace_id: UUID,
        decision_filter: Optional[ReviewDecision] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Review]:
        """
        Get completed reviews for a workspace.
        
        Args:
            workspace_id: Workspace ID
            decision_filter: Optional decision filter
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of completed reviews
        """
        stmt = select(Review).join(
            Review.knowledge_item
        ).where(
            and_(
                Review.knowledge_item.has(workspace_id=workspace_id),
                Review.status == ReviewStatus.COMPLETED,
                Review.deleted_at.is_(None)
            )
        )
        
        if decision_filter:
            stmt = stmt.where(Review.decision == decision_filter)
        
        stmt = stmt.order_by(desc(Review.completed_at))
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_decision(
        self,
        workspace_id: UUID,
        decision: ReviewDecision,
        limit: int = 100,
        offset: int = 0
    ) -> List[Review]:
        """
        Get reviews by decision type.
        
        Args:
            workspace_id: Workspace ID
            decision: Review decision
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of reviews with the specified decision
        """
        return await self.get_completed_reviews(
            workspace_id=workspace_id,
            decision_filter=decision,
            limit=limit,
            offset=offset
        )
    
    async def get_approved_reviews(
        self,
        workspace_id: UUID,
        limit: int = 100,
        offset: int = 0
    ) -> List[Review]:
        """
        Get approved reviews.
        
        Args:
            workspace_id: Workspace ID
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of approved reviews
        """
        return await self.get_by_decision(
            workspace_id=workspace_id,
            decision=ReviewDecision.APPROVED,
            limit=limit,
            offset=offset
        )
    
    async def get_rejected_reviews(
        self,
        workspace_id: UUID,
        limit: int = 100,
        offset: int = 0
    ) -> List[Review]:
        """
        Get rejected reviews.
        
        Args:
            workspace_id: Workspace ID
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of rejected reviews
        """
        return await self.get_by_decision(
            workspace_id=workspace_id,
            decision=ReviewDecision.REJECTED,
            limit=limit,
            offset=offset
        )
    
    async def get_reviews_needing_revision(
        self,
        workspace_id: UUID,
        limit: int = 100,
        offset: int = 0
    ) -> List[Review]:
        """
        Get reviews that need revision.
        
        Args:
            workspace_id: Workspace ID
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of reviews needing revision
        """
        return await self.get_by_decision(
            workspace_id=workspace_id,
            decision=ReviewDecision.NEEDS_REVISION,
            limit=limit,
            offset=offset
        )
    
    async def get_review_stats(
        self,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Get review statistics for a workspace.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            Dictionary with review statistics
        """
        # Total count
        total_stmt = select(func.count(Review.id)).join(
            Review.knowledge_item
        ).where(
            and_(
                Review.knowledge_item.has(workspace_id=workspace_id),
                Review.deleted_at.is_(None)
            )
        )
        
        total_result = await self.session.execute(total_stmt)
        total_count = total_result.scalar() or 0
        
        # Count by status
        status_counts = {}
        for status in ReviewStatus:
            status_stmt = select(func.count(Review.id)).join(
                Review.knowledge_item
            ).where(
                and_(
                    Review.knowledge_item.has(workspace_id=workspace_id),
                    Review.status == status,
                    Review.deleted_at.is_(None)
                )
            )
            status_result = await self.session.execute(status_stmt)
            status_counts[status.value] = status_result.scalar() or 0
        
        # Count by decision (only for completed reviews)
        decision_counts = {}
        for decision in ReviewDecision:
            decision_stmt = select(func.count(Review.id)).join(
                Review.knowledge_item
            ).where(
                and_(
                    Review.knowledge_item.has(workspace_id=workspace_id),
                    Review.status == ReviewStatus.COMPLETED,
                    Review.decision == decision,
                    Review.deleted_at.is_(None)
                )
            )
            decision_result = await self.session.execute(decision_stmt)
            decision_counts[decision.value] = decision_result.scalar() or 0
        
        # Average review time (for completed reviews)
        avg_time_stmt = select(
            func.avg(
                func.extract('epoch', Review.completed_at - Review.created_at)
            )
        ).join(
            Review.knowledge_item
        ).where(
            and_(
                Review.knowledge_item.has(workspace_id=workspace_id),
                Review.status == ReviewStatus.COMPLETED,
                Review.completed_at.isnot(None),
                Review.deleted_at.is_(None)
            )
        )
        
        avg_time_result = await self.session.execute(avg_time_stmt)
        avg_review_time_seconds = avg_time_result.scalar() or 0
        
        return {
            "workspace_id": str(workspace_id),
            "total_reviews": total_count,
            "by_status": status_counts,
            "by_decision": decision_counts,
            "average_review_time_seconds": avg_review_time_seconds,
            "generated_at": datetime.now(timezone.utc)
        }
    
    async def get_reviewer_stats(
        self,
        workspace_id: UUID,
        reviewer_id: UUID
    ) -> Dict[str, Any]:
        """
        Get review statistics for a specific reviewer.
        
        Args:
            workspace_id: Workspace ID
            reviewer_id: Reviewer user ID
            
        Returns:
            Dictionary with reviewer statistics
        """
        # Total reviews by this reviewer
        total_stmt = select(func.count(Review.id)).join(
            Review.knowledge_item
        ).where(
            and_(
                Review.knowledge_item.has(workspace_id=workspace_id),
                Review.reviewer_id == reviewer_id,
                Review.deleted_at.is_(None)
            )
        )
        
        total_result = await self.session.execute(total_stmt)
        total_reviews = total_result.scalar() or 0
        
        # Reviews by status
        status_counts = {}
        for status in ReviewStatus:
            status_stmt = select(func.count(Review.id)).join(
                Review.knowledge_item
            ).where(
                and_(
                    Review.knowledge_item.has(workspace_id=workspace_id),
                    Review.reviewer_id == reviewer_id,
                    Review.status == status,
                    Review.deleted_at.is_(None)
                )
            )
            status_result = await self.session.execute(status_stmt)
            status_counts[status.value] = status_result.scalar() or 0
        
        # Reviews by decision
        decision_counts = {}
        for decision in ReviewDecision:
            decision_stmt = select(func.count(Review.id)).join(
                Review.knowledge_item
            ).where(
                and_(
                    Review.knowledge_item.has(workspace_id=workspace_id),
                    Review.reviewer_id == reviewer_id,
                    Review.status == ReviewStatus.COMPLETED,
                    Review.decision == decision,
                    Review.deleted_at.is_(None)
                )
            )
            decision_result = await self.session.execute(decision_stmt)
            decision_counts[decision.value] = decision_result.scalar() or 0
        
        # Average review time
        avg_time_stmt = select(
            func.avg(
                func.extract('epoch', Review.completed_at - Review.created_at)
            )
        ).join(
            Review.knowledge_item
        ).where(
            and_(
                Review.knowledge_item.has(workspace_id=workspace_id),
                Review.reviewer_id == reviewer_id,
                Review.status == ReviewStatus.COMPLETED,
                Review.completed_at.isnot(None),
                Review.deleted_at.is_(None)
            )
        )
        
        avg_time_result = await self.session.execute(avg_time_stmt)
        avg_review_time_seconds = avg_time_result.scalar() or 0
        
        return {
            "workspace_id": str(workspace_id),
            "reviewer_id": str(reviewer_id),
            "total_reviews": total_reviews,
            "by_status": status_counts,
            "by_decision": decision_counts,
            "average_review_time_seconds": avg_review_time_seconds,
            "generated_at": datetime.now(timezone.utc)
        }
    
    async def update_review_status(
        self,
        review_id: UUID,
        status: ReviewStatus,
        updated_by: UUID
    ) -> Optional[Review]:
        """
        Update review status.
        
        Args:
            review_id: Review ID
            status: New status
            updated_by: User ID who made the update
            
        Returns:
            Updated review if found
        """
        update_data = {
            "status": status,
            "updated_by": updated_by,
            "updated_at": datetime.now(timezone.utc)
        }
        
        # Set completion timestamp if completing
        if status == ReviewStatus.COMPLETED:
            update_data["completed_at"] = datetime.now(timezone.utc)
        
        return await self.update_by_id(review_id, **update_data)
    
    async def complete_review(
        self,
        review_id: UUID,
        decision: ReviewDecision,
        updated_by: UUID,
        comments: Optional[str] = None,
        scores: Optional[Dict[str, float]] = None
    ) -> Optional[Review]:
        """
        Complete a review with decision and scores.
        
        Args:
            review_id: Review ID
            decision: Review decision
            comments: Optional review comments
            scores: Optional review scores
            updated_by: User ID who completed the review
            
        Returns:
            Updated review if found
        """
        update_data = {
            "status": ReviewStatus.COMPLETED,
            "decision": decision,
            "completed_at": datetime.now(timezone.utc),
            "updated_by": updated_by,
            "updated_at": datetime.now(timezone.utc)
        }
        
        if comments is not None:
            update_data["comments"] = comments
        if scores is not None:
            update_data["scores"] = scores
        
        return await self.update_by_id(review_id, **update_data)
