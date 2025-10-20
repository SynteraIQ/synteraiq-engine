"""
Workflow Definition Search Service

Provides search functionality for workflow definitions with advanced filtering,
sorting, and text search capabilities.
"""

from typing import List, Dict, Optional, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, and_, Column
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_search_service import BaseSearchService, SearchRequest
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.workflow import WorkflowDefinition
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkflowDefinitionSearchService(BaseSearchService[WorkflowDefinition]):
    """Search service for workflow definitions"""

    def __init__(self, session: AsyncSession):
        super().__init__(session, WorkflowDefinition)

    def get_service_name(self) -> str:
        """Return service name for logging"""
        return "WorkflowDefinitionSearchService"

    def get_entity_name(self) -> str:
        """Get entity name for field mappings"""
        return "WorkflowDefinition"

    def transform_result(self, entity: WorkflowDefinition) -> Any:
        """Return entity as-is - router will handle transformation"""
        # Just return the entity - the router will handle transformation
        # for consistency with list endpoints
        return entity

    def get_base_query(self, account_id: UUID, workspace_id: Optional[UUID] = None):
        """Get base query with related data"""
        query = select(WorkflowDefinition).where(
            and_(
                WorkflowDefinition.account_id == account_id,
                WorkflowDefinition.deleted_at.is_(None)
            )
        )

        if workspace_id:
            query = query.where(WorkflowDefinition.workspace_id == workspace_id)

        # No eager loading needed for this entity
        
        return query

    def get_searchable_fields(self) -> List[str]:
        """Fields that can be text searched"""
        return ["name", "slug", "description", "tags"]

    def get_sortable_fields(self) -> Dict[str, Column]:
        """Mapping of sort fields to columns"""
        return {
            "created_at": WorkflowDefinition.created_at,
            "updated_at": WorkflowDefinition.updated_at,
            "name": WorkflowDefinition.name,
            "slug": WorkflowDefinition.slug,
            "version": WorkflowDefinition.version,
            "status": WorkflowDefinition.status,
            "is_active": WorkflowDefinition.is_active
        }

    async def enrich_results(self, items: List[Any]) -> List[Any]:
        """Enrich workflow definition results"""
        # Items are entities - enrichment happens in the mapper
        return items

    async def get_search_metadata(self, account_id: UUID, workspace_id: Optional[UUID] = None) -> ServiceResult[Dict[str, Any]]:
        """Get workflow definition-specific metadata"""
        base_result = await super().get_search_metadata(account_id, workspace_id)
        
        if not base_result.success:
            return base_result
            
        metadata = base_result.data
        
        # Add workflow definition-specific filters
        metadata["statuses"] = [
            "draft", "published", "archived", "deprecated"
        ]
        
        metadata["workflow_types"] = [
            "approval", "review", "processing", "notification"
        ]
        
        metadata["categories"] = [
            "finance", "hr", "operations", "sales", "marketing"
        ]
        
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
        category: Optional[str] = None,
        is_active: Optional[bool] = None,
        version: Optional[str] = None,
        # Date range
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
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
        if category:
            filters["category"] = category
        if is_active is not None:
            filters["is_active"] = is_active
        if version:
            filters["version"] = version
        if date_from or date_to:
            filters["created_at"] = {}
            if date_from:
                filters["created_at"]["gte"] = date_from.isoformat()
            if date_to:
                filters["created_at"]["lte"] = date_to.isoformat()
        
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
    workflow_type: Optional[str] = None,
    category: Optional[str] = None,
    is_active: Optional[bool] = None,
    version: Optional[int] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
    **kwargs
) -> Dict[str, Any]:
    """
    Build search request for workflow definitions.
    
    This helper function constructs the search request dict
    that can be passed to the search service.
    """
    from datetime import datetime
    from core_platform.services.base_search_service import SearchRequest
    
    filters = {}
    
    if status:
        filters["status"] = status
    if workflow_type:
        filters["workflow_type"] = workflow_type
    if category:
        filters["category"] = category
    if is_active is not None:
        filters["is_active"] = is_active
    if version is not None:
        filters["version"] = version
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