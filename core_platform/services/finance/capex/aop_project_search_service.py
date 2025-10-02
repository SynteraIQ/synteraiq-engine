"""
AOP Project Search Service

Provides search functionality for AOP projects with advanced filtering,
sorting, and text search capabilities.
"""

from typing import List, Dict, Optional, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, and_, Column
from sqlalchemy.orm import selectinload, joinedload
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_search_service import BaseSearchService, SearchRequest
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.finance import AOPProject, AOPProjectYear
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class AOPProjectSearchService(BaseSearchService[AOPProject]):
    """Search service for AOP projects"""

    def __init__(self, session: AsyncSession):
        super().__init__(session, AOPProject)

    def get_service_name(self) -> str:
        """Return service name for logging"""
        return "AOPProjectSearchService"

    def get_entity_name(self) -> str:
        """Get entity name for field mappings"""
        return "AOPProject"

    def transform_result(self, entity: AOPProject) -> Any:
        """Return entity as-is - router will handle transformation using AOPMapper"""
        # Just return the entity - the router's transform_project_entities_to_response
        # will handle it the same way as list projects
        return entity

    def get_base_query(self, account_id: UUID, workspace_id: Optional[UUID] = None):
        """Get base query with related data"""
        query = select(AOPProject).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        )

        if workspace_id:
            query = query.where(AOPProject.workspace_id == workspace_id)

        # Include related entities
        query = query.options(
            selectinload(AOPProject.years),
            joinedload(AOPProject.department_entity)
        )

        return query

    def get_searchable_fields(self) -> List[str]:
        """Fields that can be text searched"""
        return ["project_no", "name", "description", "wbs_number", "location"]

    def get_sortable_fields(self) -> Dict[str, Column]:
        """Mapping of sort fields to columns"""
        return {
            "created_at": AOPProject.created_at,
            "project_no": AOPProject.project_no,
            "name": AOPProject.name,
            "status": AOPProject.status,
            "priority": AOPProject.priority,
            "type": AOPProject.type,
            "nature": AOPProject.nature
        }

    async def enrich_results(self, items: List[Any]) -> List[Any]:
        """Add computed fields to projects"""
        # Items are entities - enrichment happens in the mapper
        return items

    async def get_search_metadata(self, account_id: UUID, workspace_id: Optional[UUID] = None) -> ServiceResult[Dict[str, Any]]:
        """Get metadata for search filters"""
        base_result = await super().get_search_metadata(account_id, workspace_id)
        
        if not base_result.success:
            return base_result
            
        metadata = base_result.data
        
        # Add AOP-specific filters
        metadata["statuses"] = [
            "draft", "submitted", "approved", "rejected", "in_progress", "completed"
        ]
        metadata["priorities"] = ["low", "medium", "high", "critical"]
        metadata["types"] = ["growth", "maintenance", "replacement", "compliance"]
        metadata["natures"] = ["new", "enhancement", "replacement"]
        
        return ServiceResult.success_result(
            message="Search metadata retrieved successfully",
            data=metadata
        )
    
    @staticmethod
    def build_search_request_from_params(
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        # Text search
        search: Optional[str] = None,
        # Filters
        status: Optional[str] = None,
        priority: Optional[str] = None,
        type: Optional[str] = None,
        nature: Optional[str] = None,
        # Sorting and pagination
        sort_by: str = "created_at",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20
    ) -> SearchRequest:
        """Build SearchRequest from query parameters (GET endpoint)"""
        filters = {}
        
        if status:
            filters["status"] = status
        if priority:
            filters["priority"] = priority
        if type:
            filters["type"] = type
        if nature:
            filters["nature"] = nature
        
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


def build_search_request(
    account_id: UUID,
    workspace_id: Optional[UUID] = None,
    search: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    type: Optional[str] = None,
    nature: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
    **kwargs
) -> Dict[str, Any]:
    """
    Build search request for AOP projects.
    
    This helper function constructs the search request dict
    that can be passed to the search service.
    """
    from core_platform.services.base_search_service import SearchRequest
    
    filters = {}
    
    if status:
        filters["status"] = status
    if priority:
        filters["priority"] = priority
    if type:
        filters["type"] = type
    if nature:
        filters["nature"] = nature
    if date_from or date_to:
        filters["created_at"] = {}
        if date_from:
            filters["created_at"]["gte"] = date_from.isoformat()
        if date_to:
            filters["created_at"]["lte"] = date_to.isoformat()
    
    # Add any additional filters from kwargs
    for key, value in kwargs.items():
        if value is not None and key not in filters:
            filters[key] = value
    
    return SearchRequest(
        account_id=account_id,
        workspace_id=workspace_id,
        search_term=search,
        filters=filters,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size
    )