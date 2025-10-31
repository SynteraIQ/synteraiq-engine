"""
AOP Upload History Repository

Data access layer for AOP Upload History entities.
"""

from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime, timedelta

from sqlalchemy import select, and_, or_, desc, asc, func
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
    
    async def search(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
        status: Optional[str] = None,
        search_term: Optional[str] = None,
        sort_by: str = "uploaded_at",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20
    ) -> Tuple[List[AOPUploadHistory], int]:
        """
        Search upload history with filters, sorting, and pagination.
        
        This is the DATA ACCESS layer - builds and executes SQL queries.
        Business logic lives in the service layer.
        
        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            fiscal_year: Filter by fiscal year
            status: Filter by status
            search_term: Search in filename or notes
            sort_by: Field to sort by
            sort_order: Sort order (asc, desc)
            page: Page number (1-based)
            page_size: Items per page
            
        Returns:
            Tuple of (records, total_count)
        """
        # Build base query
        query = select(AOPUploadHistory).where(
            and_(
                AOPUploadHistory.account_id == account_id,
                AOPUploadHistory.deleted_at.is_(None)
            )
        )

        # Apply filters
        if workspace_id:
            query = query.where(AOPUploadHistory.workspace_id == workspace_id)

        if fiscal_year:
            query = query.where(AOPUploadHistory.fiscal_year == fiscal_year)

        if status:
            query = query.where(AOPUploadHistory.status == status)

        if search_term:
            search_pattern = f"%{search_term}%"
            query = query.where(
                or_(
                    AOPUploadHistory.filename.ilike(search_pattern),
                    AOPUploadHistory.original_filename.ilike(search_pattern),
                    AOPUploadHistory.processing_notes.ilike(search_pattern),
                    AOPUploadHistory.message.ilike(search_pattern)
                )
            )

        # Count total before pagination
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.session.execute(count_query)
        total_count = count_result.scalar() or 0

        # Apply sorting
        sort_field_map = {
            "uploaded_at": AOPUploadHistory.uploaded_at,
            "file_size": AOPUploadHistory.file_size,
            "filename": AOPUploadHistory.filename,
            "status": AOPUploadHistory.status,
            "projects_created": AOPUploadHistory.projects_created,
            "projects_updated": AOPUploadHistory.projects_updated,
            "success_rate": AOPUploadHistory.success_rate,
            "processing_time": AOPUploadHistory.processing_time
        }
        
        sort_field = sort_field_map.get(sort_by, AOPUploadHistory.uploaded_at)
        if sort_order.lower() == "asc":
            query = query.order_by(asc(sort_field))
        else:
            query = query.order_by(desc(sort_field))

        # Apply pagination
        offset = (page - 1) * page_size
        query = query.limit(page_size).offset(offset)

        # Execute query
        result = await self.session.execute(query)
        records = result.scalars().all()

        return list(records), total_count