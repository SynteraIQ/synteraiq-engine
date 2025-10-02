"""
AOP Upload History Repository

Data access layer for AOP Upload History entities.
"""

from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime, timedelta

from sqlalchemy import select, and_, desc, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.finance.capex import AOPUploadHistory
from core_platform.repositories.base_repository import BaseRepository


class AOPUploadHistoryRepository(BaseRepository[AOPUploadHistory]):
    """Repository for AOP Upload History data operations"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(AOPUploadHistory, session)
    
    async def get_history_by_account(
        self,
        account_id: UUID,
        limit: int = 10,
        offset: int = 0,
        workspace_id: Optional[UUID] = None,
        search: Optional[str] = None
    ) -> Tuple[List[AOPUploadHistory], int, int]:
        """
        Get upload history for an account with pagination using BaseRepository pattern.
        
        Args:
            account_id: Account UUID
            limit: Maximum records to return
            offset: Number of records to skip
            workspace_id: Optional workspace filter
            search: Optional search string for filename
            
        Returns:
            Tuple of (history records, total count, total pages)
        """
        # Build filters
        filters = {"account_id": account_id}
        if workspace_id:
            filters["workspace_id"] = workspace_id
        
        # Calculate page from offset
        page = (offset // limit) + 1 if limit > 0 else 1
        
        # Use BaseRepository's find_with_pagination
        items, total, pages = await self.find_with_pagination(
            page=page,
            page_size=limit,
            filters=filters,
            search=search,
            search_fields=["filename", "original_filename"] if search else None,
            order_by=["-uploaded_at"]
        )
        
        return items, total, pages
    
    async def get_total_count(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> int:
        """
        Get total count of upload history records using BaseRepository pattern.
        
        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            
        Returns:
            Total count of records
        """
        # Use BaseRepository's count method
        filters = {"account_id": account_id}
        if workspace_id:
            filters["workspace_id"] = workspace_id
        
        return await self.count(**filters)
    
    async def get_recent_uploads(
        self,
        account_id: UUID,
        days: int = 7,
        workspace_id: Optional[UUID] = None
    ) -> List[AOPUploadHistory]:
        """
        Get recent uploads within specified days.
        
        Args:
            account_id: Account UUID
            days: Number of days to look back
            workspace_id: Optional workspace filter
            
        Returns:
            List of recent AOPUploadHistory records
        """
        since_date = datetime.utcnow() - timedelta(days=days)
        
        stmt = select(AOPUploadHistory).where(
            and_(
                AOPUploadHistory.account_id == account_id,
                AOPUploadHistory.uploaded_at >= since_date
            )
        )
        
        if workspace_id:
            stmt = stmt.where(AOPUploadHistory.workspace_id == workspace_id)
        
        stmt = stmt.order_by(desc(AOPUploadHistory.uploaded_at))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_by_status(
        self,
        account_id: UUID,
        status: str,
        limit: int = 10
    ) -> List[AOPUploadHistory]:
        """
        Get upload history by status using BaseRepository pattern.
        
        Args:
            account_id: Account UUID
            status: Upload status (SUCCESS, FAILED, PROCESSING)
            limit: Maximum records to return
            
        Returns:
            List of AOPUploadHistory records with specified status
        """
        # Use BaseRepository's find_many method
        return await self.find_many(
            filters={"account_id": account_id, "status": status},
            limit=limit,
            order_by=["-uploaded_at"]
        )
    
    async def get_upload_stats(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Get upload statistics for an account.
        
        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            
        Returns:
            Dictionary with upload statistics
        """
        base_query = select(AOPUploadHistory).where(
            AOPUploadHistory.account_id == account_id
        )
        
        if workspace_id:
            base_query = base_query.where(AOPUploadHistory.workspace_id == workspace_id)
        
        # Get total uploads
        total_stmt = select(func.count(AOPUploadHistory.id)).where(
            AOPUploadHistory.account_id == account_id
        )
        if workspace_id:
            total_stmt = total_stmt.where(AOPUploadHistory.workspace_id == workspace_id)
        
        total_result = await self.session.execute(total_stmt)
        total_uploads = total_result.scalar() or 0
        
        # Get uploads by status
        status_stmt = select(
            AOPUploadHistory.status,
            func.count(AOPUploadHistory.id)
        ).where(
            AOPUploadHistory.account_id == account_id
        )
        if workspace_id:
            status_stmt = status_stmt.where(AOPUploadHistory.workspace_id == workspace_id)
        status_stmt = status_stmt.group_by(AOPUploadHistory.status)
        
        status_result = await self.session.execute(status_stmt)
        status_counts = dict(status_result.all())
        
        # Get total projects processed
        projects_stmt = select(
            func.sum(AOPUploadHistory.projects_created),
            func.sum(AOPUploadHistory.projects_updated),
            func.sum(AOPUploadHistory.projects_skipped)
        ).where(
            AOPUploadHistory.account_id == account_id
        )
        if workspace_id:
            projects_stmt = projects_stmt.where(AOPUploadHistory.workspace_id == workspace_id)
        
        projects_result = await self.session.execute(projects_stmt)
        projects_data = projects_result.one()
        
        return {
            'total_uploads': total_uploads,
            'successful_uploads': status_counts.get('SUCCESS', 0),
            'failed_uploads': status_counts.get('FAILED', 0),
            'processing_uploads': status_counts.get('PROCESSING', 0),
            'total_projects_created': projects_data[0] or 0,
            'total_projects_updated': projects_data[1] or 0,
            'total_projects_skipped': projects_data[2] or 0
        }