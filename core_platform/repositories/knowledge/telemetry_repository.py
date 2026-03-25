"""
Telemetry Repository - Data access layer for query tracking and analytics
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone, timedelta

from sqlalchemy import select, and_, or_, func, desc, cast, String
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.knowledge.telemetry import Telemetry
from core_platform.entities.enums import QueryFeedback
from core_platform.repositories.base_repository import BaseRepository

class TelemetryRepository(BaseRepository[Telemetry]):
    """Repository for telemetry data operations"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(Telemetry, session)
    
    async def get_by_user(
        self,
        user_id: UUID,
        limit: int = 100,
        offset: int = 0
    ) -> List[Telemetry]:
        """
        Get telemetry records for a specific user.
        
        Args:
            user_id: User ID
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of telemetry records for the user
        """
        stmt = select(Telemetry).where(
            and_(
                Telemetry.user_id == user_id,
                Telemetry.deleted_at.is_(None)
            )
        ).order_by(desc(Telemetry.created_at))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_workspace(
        self,
        workspace_id: UUID,
        limit: int = 1000,
        offset: int = 0
    ) -> List[Telemetry]:
        """
        Get telemetry records for a workspace.
        
        Args:
            workspace_id: Workspace ID
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of telemetry records for the workspace
        """
        stmt = select(Telemetry).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.deleted_at.is_(None)
            )
        ).order_by(desc(Telemetry.created_at))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_query_type(
        self,
        workspace_id: UUID,
        query_type: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[Telemetry]:
        """
        Get telemetry records by query type.
        
        Args:
            workspace_id: Workspace ID
            query_type: Query type (e.g., 'search', 'rag', 'suggestion')
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of telemetry records for the query type
        """
        stmt = select(Telemetry).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.query_type == query_type,
                Telemetry.deleted_at.is_(None)
            )
        ).order_by(desc(Telemetry.created_at))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_time_range(
        self,
        workspace_id: UUID,
        start_time: datetime,
        end_time: datetime,
        limit: int = 1000,
        offset: int = 0
    ) -> List[Telemetry]:
        """
        Get telemetry records within a time range.
        
        Args:
            workspace_id: Workspace ID
            start_time: Start time
            end_time: End time
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of telemetry records in the time range
        """
        stmt = select(Telemetry).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.created_at >= start_time,
                Telemetry.created_at <= end_time,
                Telemetry.deleted_at.is_(None)
            )
        ).order_by(desc(Telemetry.created_at))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_recent_queries(
        self,
        workspace_id: UUID,
        hours: int = 24,
        limit: int = 100
    ) -> List[Telemetry]:
        """
        Get recent queries within the last N hours.
        
        Args:
            workspace_id: Workspace ID
            hours: Number of hours to look back
            limit: Maximum results
            
        Returns:
            List of recent telemetry records
        """
        start_time = datetime.now(timezone.utc) - timedelta(hours=hours)
        return await self.get_by_time_range(
            workspace_id=workspace_id,
            start_time=start_time,
            end_time=datetime.now(timezone.utc),
            limit=limit
        )
    
    async def get_by_feedback(
        self,
        workspace_id: UUID,
        feedback: QueryFeedback,
        limit: int = 100,
        offset: int = 0
    ) -> List[Telemetry]:
        """
        Get telemetry records by feedback type.
        
        Args:
            workspace_id: Workspace ID
            feedback: Feedback type
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of telemetry records with the specified feedback
        """
        stmt = select(Telemetry).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.feedback == feedback,
                Telemetry.deleted_at.is_(None)
            )
        ).order_by(desc(Telemetry.created_at))
        
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_slow_queries(
        self,
        workspace_id: UUID,
        response_time_threshold: float = 5.0,  # seconds
        limit: int = 100
    ) -> List[Telemetry]:
        """
        Get slow queries above a response time threshold.
        
        Args:
            workspace_id: Workspace ID
            response_time_threshold: Response time threshold in seconds
            limit: Maximum results
            
        Returns:
            List of slow telemetry records
        """
        stmt = select(Telemetry).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.response_time_ms >= response_time_threshold * 1000,
                Telemetry.deleted_at.is_(None)
            )
        ).order_by(desc(Telemetry.response_time_ms))
        
        stmt = stmt.limit(limit)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_popular_queries(
        self,
        workspace_id: UUID,
        limit: int = 50,
        days: int = 30
    ) -> List[Tuple[str, int]]:
        """
        Get most popular queries by frequency.
        
        Args:
            workspace_id: Workspace ID
            limit: Maximum results
            days: Number of days to look back
            
        Returns:
            List of (query_text, count) tuples
        """
        start_time = datetime.now(timezone.utc) - timedelta(days=days)
        
        stmt = select(
            Telemetry.query_text,
            func.count(Telemetry.id).label('count')
        ).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.created_at >= start_time,
                Telemetry.deleted_at.is_(None)
            )
        ).group_by(Telemetry.query_text).order_by(desc('count')).limit(limit)
        
        result = await self.session.execute(stmt)
        return [(row.query_text, row.count) for row in result]
    
    async def get_query_analytics(
        self,
        workspace_id: UUID,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Get comprehensive query analytics for a workspace.
        
        Args:
            workspace_id: Workspace ID
            days: Number of days to analyze
            
        Returns:
            Dictionary with query analytics
        """
        start_time = datetime.now(timezone.utc) - timedelta(days=days)
        
        # Total queries
        total_stmt = select(func.count(Telemetry.id)).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.created_at >= start_time,
                Telemetry.deleted_at.is_(None)
            )
        )
        
        total_result = await self.session.execute(total_stmt)
        total_queries = total_result.scalar() or 0
        
        # Queries by type
        type_stmt = select(
            Telemetry.query_type,
            func.count(Telemetry.id).label('count')
        ).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.created_at >= start_time,
                Telemetry.deleted_at.is_(None)
            )
        ).group_by(Telemetry.query_type)
        
        type_result = await self.session.execute(type_stmt)
        queries_by_type = {row.query_type: row.count for row in type_result}
        
        # Average response time
        avg_time_stmt = select(func.avg(Telemetry.response_time_ms)).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.created_at >= start_time,
                Telemetry.deleted_at.is_(None)
            )
        )
        
        avg_time_result = await self.session.execute(avg_time_stmt)
        avg_response_time_ms = avg_time_result.scalar() or 0
        
        # Feedback distribution
        feedback_stmt = select(
            Telemetry.feedback,
            func.count(Telemetry.id).label('count')
        ).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.created_at >= start_time,
                Telemetry.feedback.isnot(None),
                Telemetry.deleted_at.is_(None)
            )
        ).group_by(Telemetry.feedback)
        
        feedback_result = await self.session.execute(feedback_stmt)
        feedback_distribution = {row.feedback.value: row.count for row in feedback_result}
        
        # Unique users
        users_stmt = select(func.count(func.distinct(Telemetry.user_id))).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.created_at >= start_time,
                Telemetry.deleted_at.is_(None)
            )
        )
        
        users_result = await self.session.execute(users_stmt)
        unique_users = users_result.scalar() or 0
        
        # Daily query counts
        daily_stmt = select(
            func.date(Telemetry.created_at).label('date'),
            func.count(Telemetry.id).label('count')
        ).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.created_at >= start_time,
                Telemetry.deleted_at.is_(None)
            )
        ).group_by(func.date(Telemetry.created_at)).order_by('date')
        
        daily_result = await self.session.execute(daily_stmt)
        daily_counts = {str(row.date): row.count for row in daily_result}
        
        return {
            "workspace_id": str(workspace_id),
            "period_days": days,
            "total_queries": total_queries,
            "unique_users": unique_users,
            "queries_by_type": queries_by_type,
            "average_response_time_ms": avg_response_time_ms,
            "feedback_distribution": feedback_distribution,
            "daily_counts": daily_counts,
            "generated_at": datetime.now(timezone.utc)
        }
    
    async def get_user_analytics(
        self,
        workspace_id: UUID,
        user_id: UUID,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Get query analytics for a specific user.
        
        Args:
            workspace_id: Workspace ID
            user_id: User ID
            days: Number of days to analyze
            
        Returns:
            Dictionary with user analytics
        """
        start_time = datetime.now(timezone.utc) - timedelta(days=days)
        
        # Total queries by user
        total_stmt = select(func.count(Telemetry.id)).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.user_id == user_id,
                Telemetry.created_at >= start_time,
                Telemetry.deleted_at.is_(None)
            )
        )
        
        total_result = await self.session.execute(total_stmt)
        total_queries = total_result.scalar() or 0
        
        # Average response time for user
        avg_time_stmt = select(func.avg(Telemetry.response_time_ms)).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.user_id == user_id,
                Telemetry.created_at >= start_time,
                Telemetry.deleted_at.is_(None)
            )
        )
        
        avg_time_result = await self.session.execute(avg_time_stmt)
        avg_response_time_ms = avg_time_result.scalar() or 0
        
        # Most common query types for user
        type_stmt = select(
            Telemetry.query_type,
            func.count(Telemetry.id).label('count')
        ).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.user_id == user_id,
                Telemetry.created_at >= start_time,
                Telemetry.deleted_at.is_(None)
            )
        ).group_by(Telemetry.query_type).order_by(desc('count'))
        
        type_result = await self.session.execute(type_stmt)
        user_query_types = {row.query_type: row.count for row in type_result}
        
        # User feedback
        feedback_stmt = select(
            Telemetry.feedback,
            func.count(Telemetry.id).label('count')
        ).where(
            and_(
                Telemetry.workspace_id == workspace_id,
                Telemetry.user_id == user_id,
                Telemetry.created_at >= start_time,
                Telemetry.feedback.isnot(None),
                Telemetry.deleted_at.is_(None)
            )
        ).group_by(Telemetry.feedback)
        
        feedback_result = await self.session.execute(feedback_stmt)
        user_feedback = {row.feedback.value: row.count for row in feedback_result}
        
        return {
            "workspace_id": str(workspace_id),
            "user_id": str(user_id),
            "period_days": days,
            "total_queries": total_queries,
            "average_response_time_ms": avg_response_time_ms,
            "query_types": user_query_types,
            "feedback": user_feedback,
            "generated_at": datetime.now(timezone.utc)
        }
    
    async def update_feedback(
        self,
        telemetry_id: UUID,
        feedback: QueryFeedback,
        feedback_metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[Telemetry]:
        """
        Update telemetry record with user feedback.
        
        Args:
            telemetry_id: Telemetry record ID
            feedback: User feedback
            feedback_metadata: Optional feedback metadata
            
        Returns:
            Updated telemetry record if found
        """
        update_data = {
            "feedback": feedback,
            "updated_at": datetime.now(timezone.utc)
        }
        
        if feedback_metadata is not None:
            update_data["feedback_metadata"] = feedback_metadata
        
        return await self.update_by_id(telemetry_id, **update_data)
    
    async def cleanup_old_records(
        self,
        workspace_id: UUID,
        days_to_keep: int = 90
    ) -> int:
        """
        Clean up old telemetry records to manage storage.
        
        Args:
            workspace_id: Workspace ID
            days_to_keep: Number of days of records to keep
            
        Returns:
            Number of records deleted
        """
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_to_keep)
        
        # Soft delete old records
        deleted_count = await self.delete_many(
            filters={
                "workspace_id": workspace_id,
                "created_at": cutoff_date
            },
            soft=True
        )
        
        return deleted_count

    async def count_knowledge_qa_queries(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        days: int = 30,
    ) -> int:
        """Count Q&A rows recorded via qa_telemetry (query_context.scope = knowledge_qa)."""
        start_time = datetime.now(timezone.utc) - timedelta(days=days)
        conds = [
            Telemetry.created_at >= start_time,
            Telemetry.query_context.isnot(None),
            cast(Telemetry.query_context["account_id"], String) == str(account_id),
            cast(Telemetry.query_context["scope"], String) == "knowledge_qa",
        ]
        if workspace_id is not None:
            conds.append(
                cast(Telemetry.query_context["workspace_id"], String) == str(workspace_id)
            )
        stmt = select(func.count(Telemetry.id)).where(and_(*conds))
        result = await self.session.execute(stmt)
        return int(result.scalar() or 0)

    async def avg_knowledge_qa_generation_ms(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        days: int = 30,
    ) -> Optional[float]:
        start_time = datetime.now(timezone.utc) - timedelta(days=days)
        conds = [
            Telemetry.created_at >= start_time,
            Telemetry.query_context.isnot(None),
            cast(Telemetry.query_context["account_id"], String) == str(account_id),
            cast(Telemetry.query_context["scope"], String) == "knowledge_qa",
            Telemetry.generation_time_ms.isnot(None),
        ]
        if workspace_id is not None:
            conds.append(
                cast(Telemetry.query_context["workspace_id"], String) == str(workspace_id)
            )
        stmt = select(func.avg(Telemetry.generation_time_ms)).where(and_(*conds))
        result = await self.session.execute(stmt)
        val = result.scalar()
        return float(val) if val is not None else None

    async def avg_knowledge_qa_confidence(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        days: int = 30,
    ) -> Optional[float]:
        start_time = datetime.now(timezone.utc) - timedelta(days=days)
        conds = [
            Telemetry.created_at >= start_time,
            Telemetry.query_context.isnot(None),
            cast(Telemetry.query_context["account_id"], String) == str(account_id),
            cast(Telemetry.query_context["scope"], String) == "knowledge_qa",
            Telemetry.confidence.isnot(None),
        ]
        if workspace_id is not None:
            conds.append(
                cast(Telemetry.query_context["workspace_id"], String) == str(workspace_id)
            )
        stmt = select(func.avg(Telemetry.confidence)).where(and_(*conds))
        result = await self.session.execute(stmt)
        val = result.scalar()
        return float(val) if val is not None else None
