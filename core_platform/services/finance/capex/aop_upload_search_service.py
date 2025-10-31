"""
AOP Upload Search Service - Advanced search functionality for upload history

Provides comprehensive search, filtering, and analytics for AOP upload history.
Uses the modular search system for consistency and maintainability.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime, timedelta
from enum import Enum

from sqlalchemy import select, and_, or_, func, desc
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_search_service import BaseSearchService, SearchRequest, SearchResponse
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.finance import AOPUploadHistory
from core_platform.entities.core import User
from core_platform.utils.logging import get_logger
from core_platform.services.search import ResultTransformer

# Import mapper for transformation
from api_gateway.mappers.finance.capex.aop_mapper import AOPMapper
from api_gateway.contracts.v1.finance.capex.aop import AOPUploadHistoryResponse

logger = get_logger(__name__)


class UploadStatus(str, Enum):
    """Upload status enum"""
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"
    PROCESSING = "processing"


class AOPUploadHistorySearchService(BaseSearchService[AOPUploadHistory]):
    """Service for searching and analyzing AOP upload history"""
    
    def __init__(self, session: AsyncSession):
        """Initialize service with session"""
        super().__init__(session, AOPUploadHistory)
        
    def get_service_name(self) -> str:
        """Return service name for logging"""
        return "AOPUploadHistorySearchService"
    
    def get_entity_name(self) -> str:
        """Get entity name for field mappings"""
        return "AOPUploadHistory"
    
    def get_base_query(self, account_id: UUID, workspace_id: Optional[UUID] = None):
        """Get base query with tenant isolation"""
        query = select(AOPUploadHistory).where(
            and_(
                AOPUploadHistory.account_id == account_id,
                AOPUploadHistory.deleted_at.is_(None)
            )
        )
        
        if workspace_id:
            query = query.where(AOPUploadHistory.workspace_id == workspace_id)
        
        # No eager loading needed for this entity
        
        return query
    
    def get_searchable_fields(self) -> List[str]:
        """Get searchable fields for text search"""
        return ["filename", "original_filename", "processing_notes", "message"]
    
    def get_sortable_fields(self) -> Dict[str, Any]:
        """Get sortable fields mapping"""
        return {
            "uploaded_at": AOPUploadHistory.uploaded_at,
            "file_size": AOPUploadHistory.file_size,
            "filename": AOPUploadHistory.filename,
            "status": AOPUploadHistory.status,
            "projects_created": AOPUploadHistory.projects_created,
            "projects_updated": AOPUploadHistory.projects_updated,
            "success_rate": AOPUploadHistory.success_rate,
            "processing_time": AOPUploadHistory.processing_time
        }
    
    def transform_result(self, entity: AOPUploadHistory) -> Dict[str, Any]:
        """Transform entity to response format using mapper"""
        # Convert entity to dict for serialization
        response_obj = AOPMapper.to_upload_history_response(entity, user_lookup={})
        item_dict = response_obj.model_dump()
        
        # Remove base response fields that shouldn't be in items
        for field in ['success', 'message', 'timestamp', 'request_id', 'trace_id']:
            item_dict.pop(field, None)
        
        return item_dict
    
    async def enrich_results(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Enrich results with additional data"""
        # Results are already enriched in transform_result
        return items
    
    async def _get_user_lookup(self, entities: List[AOPUploadHistory]) -> Dict[str, str]:
        """Get user lookup dictionary for display names"""
        user_ids = set()
        for entity in entities:
            if hasattr(entity, 'uploaded_by') and entity.uploaded_by:
                user_ids.add(entity.uploaded_by)
            if hasattr(entity, 'created_by') and entity.created_by:
                user_ids.add(entity.created_by)
        
        if not user_ids:
            return {}
        
        try:
            # Get users from database
            stmt = select(User.id, User.email, User.first_name, User.last_name).where(
                User.id.in_(list(user_ids))
            )
            result = await self.session.execute(stmt)
            
            user_lookup = {}
            for row in result:
                user_name = row.email
                if row.first_name:
                    user_name = f"{row.first_name} {row.last_name or ''}".strip()
                user_lookup[str(row.id)] = user_name
            
            return user_lookup
        except Exception as e:
            logger.warning(f"Failed to get user lookup: {e}")
            return {}
    
    async def _transform_entities_to_response(self, entities: List[Any], user_lookup: Dict[str, str] = None) -> List[Dict[str, Any]]:
        """Transform entities to response format using mapper"""
        transformed_items = []
        
        for entity in entities:
            # If it's a dictionary from search, wrap it to look like an entity
            if isinstance(entity, dict):
                class DictWrapper:
                    def __init__(self, data):
                        self._data = data
                    
                    def __getattr__(self, name):
                        value = self._data.get(name)
                        
                        # Provide defaults for fields the mapper expects
                        if value is None:
                            if name in ['error_details', 'errors']:
                                return []
                            elif name in ['projects_skipped', 'projects_created', 'projects_updated', 'error_count', 'file_size']:
                                return 0
                            elif name in ['processed_at', 'uploaded_at', 'created_at']:
                                return None
                            elif name in ['processing_notes', 'filename', 'original_filename']:
                                return ""
                        
                        # Convert string timestamps to datetime objects if needed
                        if value and name in ['processed_at', 'uploaded_at', 'created_at'] and isinstance(value, str):
                            try:
                                return datetime.fromisoformat(value.replace('Z', '+00:00'))
                            except:
                                return None
                        
                        return value
                
                entity = DictWrapper(entity)
            
            # Use the mapper to transform
            response_obj = AOPMapper.to_upload_history_response(entity, user_lookup)
            item_dict = response_obj.model_dump()
            
            # Remove base response fields that shouldn't be in items
            for field in ['success', 'message', 'timestamp', 'request_id', 'trace_id']:
                item_dict.pop(field, None)
            
            transformed_items.append(item_dict)
        
        return transformed_items
    
    
    async def search_uploads(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        search_term: Optional[str] = None,
        filters: Optional[List[Dict[str, Any]]] = None,
        sort_by: str = "uploaded_at",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20,
        return_formatted: bool = True  # New parameter to control formatting
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Search upload history using the modular search system
        
        This method provides backward compatibility with existing code
        while using the new modular search infrastructure.
        """
        # Build search request
        request = SearchRequest(
            account_id=account_id,
            workspace_id=workspace_id,
            search_term=search_term,
            filters=filters or [],
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size
        )
        
        # Execute search using base class
        result = await self.search(request)
        
        if not result.success:
            return result
        
        response_data = result.data
        items = response_data["items"]
        
        # Transform items if requested (for router endpoints)
        if return_formatted:
            # Get user lookup for display names
            user_lookup = await self._get_user_lookup(items)
            # Transform entities to response format
            items = await self._transform_entities_to_response(items, user_lookup)
        
        return ServiceResult.success_result(
            message=result.message,
            data={
                "uploads": items,
                "pagination": {
                    "page": response_data["page"],
                    "page_size": response_data["page_size"],
                    "total_count": response_data["total_count"],
                    "total_pages": response_data["total_pages"],
                    "has_next": response_data["has_next"],
                    "has_prev": response_data["has_prev"]
                },
                "applied_filters": response_data["applied_filters"],
                "metadata": response_data.get("metadata", {})
            }
        )
    
    async def get_upload_statistics(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        time_period: str = "last30days"
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get upload statistics for dashboard
        
        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            time_period: Time period for statistics
            
        Returns:
            ServiceResult with upload statistics
        """
        try:
            # Calculate date range
            now = datetime.now()
            if time_period == "today":
                start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elif time_period == "yesterday":
                start_date = (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            elif time_period == "last7days":
                start_date = now - timedelta(days=7)
            elif time_period == "last30days":
                start_date = now - timedelta(days=30)
            elif time_period == "last90days":
                start_date = now - timedelta(days=90)
            else:
                start_date = None
            
            # Base filter
            base_filter = [
                AOPUploadHistory.account_id == account_id,
                AOPUploadHistory.deleted_at.is_(None)
            ]
            
            if workspace_id:
                base_filter.append(AOPUploadHistory.workspace_id == workspace_id)
            
            if start_date:
                base_filter.append(AOPUploadHistory.uploaded_at >= start_date)
            
            # Get overall statistics
            stats_query = select(
                func.count(AOPUploadHistory.id).label('total_uploads'),
                func.sum(AOPUploadHistory.projects_created).label('total_created'),
                func.sum(AOPUploadHistory.projects_updated).label('total_updated'),
                func.sum(AOPUploadHistory.error_count).label('total_errors'),
                func.avg(AOPUploadHistory.file_size).label('avg_file_size'),
                func.avg(AOPUploadHistory.success_rate).label('avg_success_rate')
            ).where(and_(*base_filter))
            
            stats_result = await self.session.execute(stats_query)
            stats = stats_result.one()
            
            # Get status distribution
            status_query = select(
                AOPUploadHistory.status,
                func.count(AOPUploadHistory.id).label('count')
            ).where(
                and_(*base_filter)
            ).group_by(AOPUploadHistory.status)
            
            status_result = await self.session.execute(status_query)
            status_distribution = {
                row.status: row.count for row in status_result
            }
            
            return ServiceResult.success_result(
                message="Upload statistics retrieved successfully",
                data={
                    "total_uploads": stats.total_uploads or 0,
                    "total_projects_created": stats.total_created or 0,
                    "total_projects_updated": stats.total_updated or 0,
                    "total_errors": stats.total_errors or 0,
                    "average_file_size": float(stats.avg_file_size or 0),
                    "average_success_rate": float(stats.avg_success_rate or 0),
                    "status_distribution": status_distribution,
                    "time_period": time_period
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting upload statistics: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get upload statistics",
                errors=[str(e)]
            )
    
    async def get_upload_trends(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        days: int = 30,
        group_by: str = "day"
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get upload trends over time
        
        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            days: Number of days to analyze
            group_by: Grouping period (day, week, month)
            
        Returns:
            ServiceResult with trend data
        """
        try:
            start_date = datetime.now() - timedelta(days=days)
            
            # Base filter
            base_filter = [
                AOPUploadHistory.account_id == account_id,
                AOPUploadHistory.deleted_at.is_(None),
                AOPUploadHistory.uploaded_at >= start_date
            ]
            
            if workspace_id:
                base_filter.append(AOPUploadHistory.workspace_id == workspace_id)
            
            # Determine date truncation based on grouping
            if group_by == "day":
                date_trunc = func.date(AOPUploadHistory.uploaded_at)
            elif group_by == "week":
                date_trunc = func.date_trunc('week', AOPUploadHistory.uploaded_at)
            else:  # month
                date_trunc = func.date_trunc('month', AOPUploadHistory.uploaded_at)
            
            # Get trend data
            trend_query = select(
                date_trunc.label('period'),
                func.count(AOPUploadHistory.id).label('upload_count'),
                func.sum(AOPUploadHistory.projects_created).label('projects_created'),
                func.sum(AOPUploadHistory.projects_updated).label('projects_updated'),
                func.avg(AOPUploadHistory.success_rate).label('avg_success_rate')
            ).where(
                and_(*base_filter)
            ).group_by(
                date_trunc
            ).order_by(date_trunc)
            
            trend_result = await self.session.execute(trend_query)
            
            trends = []
            for row in trend_result:
                trends.append({
                    "period": row.period.isoformat() if row.period else None,
                    "upload_count": row.upload_count,
                    "projects_created": row.projects_created or 0,
                    "projects_updated": row.projects_updated or 0,
                    "avg_success_rate": float(row.avg_success_rate or 0)
                })
            
            return ServiceResult.success_result(
                message="Upload trends retrieved successfully",
                data={
                    "trends": trends,
                    "period": f"Last {days} days",
                    "group_by": group_by
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting upload trends: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get upload trends",
                errors=[str(e)]
            )
    
    async def search_formatted(self, request: SearchRequest) -> ServiceResult[Dict[str, Any]]:
        """
        Search with automatic formatting of results.
        This is what routers should call to get formatted data.
        """
        # Execute base search
        result = await self.search(request)
        
        if not result.success:
            return result
        
        # Get items and format them
        items = result.data.get("items", [])
        
        # Get user lookup for display names
        user_lookup = await self._get_user_lookup(items)
        # Transform entities to response format
        formatted_items = await self._transform_entities_to_response(items, user_lookup)
        
        # Return with formatted items as "uploads" for consistency
        return ServiceResult.success_result(
            message=result.message,
            data={
                "uploads": formatted_items,  # Router expects "uploads"
                "items": formatted_items,     # Also provide as "items" for compatibility
                "pagination": {
                    "page": result.data["page"],
                    "page_size": result.data["page_size"],
                    "total_count": result.data["total_count"],
                    "total_pages": result.data["total_pages"],
                    "has_next": result.data["has_next"],
                    "has_prev": result.data["has_prev"]
                },
                "applied_filters": result.data["applied_filters"],
                "metadata": result.data.get("metadata", {})
            }
        )
    
    @staticmethod
    def build_search_request_from_params(
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        # Text search
        search: Optional[str] = None,
        # Filters
        status: Optional[str] = None,
        # Date range
        uploaded_after: Optional[datetime] = None,
        uploaded_before: Optional[datetime] = None,
        # Sorting and pagination
        sort_by: str = "uploaded_at",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20
    ) -> SearchRequest:
        """Build SearchRequest from query parameters (GET endpoint)"""
        filters = {}
        
        if status:
            filters["status"] = status
        if uploaded_after:
            filters["date_from"] = uploaded_after.isoformat()
        if uploaded_before:
            filters["date_to"] = uploaded_before.isoformat()
        
        return SearchRequest(
            account_id=account_id,
            workspace_id=workspace_id,
            search_term=search or "",
            filters=filters,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size
        )