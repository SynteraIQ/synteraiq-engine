"""
Workflow Search Service

Provides search functionality for workflow runs with advanced filtering,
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
from core_platform.entities.workflow import WorkflowRun
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkflowSearchService(BaseSearchService[WorkflowRun]):
    """Search service for workflow runs"""

    def __init__(self, session: AsyncSession):
        super().__init__(session, WorkflowRun)

    def get_service_name(self) -> str:
        """Return service name for logging"""
        return "WorkflowSearchService"

    def get_entity_name(self) -> str:
        """Get entity name for field mappings"""
        return "WorkflowRun"

    def transform_result(self, entity: WorkflowRun) -> Any:
        """Return entity as-is - router will handle transformation"""
        # Just return the entity - the router will handle transformation
        # for consistency with list endpoints
        return entity

    def get_base_query(self, account_id: UUID, workspace_id: Optional[UUID] = None):
        """Get base query with related data"""
        query = select(WorkflowRun).where(
            and_(
                WorkflowRun.account_id == account_id,
                WorkflowRun.deleted_at.is_(None)
            )
        )

        if workspace_id:
            query = query.where(WorkflowRun.workspace_id == workspace_id)

        # Include related entities if they exist
        query = query.options(
            selectinload(WorkflowRun.workflow_definition)
        )

        return query

    def get_searchable_fields(self) -> List[str]:
        """Fields that can be text searched"""
        return ["entity_id", "current_stage", "error_message"]

    def get_sortable_fields(self) -> Dict[str, Column]:
        """Mapping of sort fields to columns"""
        return {
            "created_at": WorkflowRun.created_at,
            "started_at": WorkflowRun.started_at,
            "completed_at": WorkflowRun.completed_at,
            "current_stage": WorkflowRun.current_stage,
            "status": WorkflowRun.status
        }

    async def enrich_results(self, items: List[Any]) -> List[Any]:
        """Enrich workflow run results"""
        # Items are entities - enrichment happens in the mapper
        return items

    async def get_search_metadata(self, account_id: UUID, workspace_id: Optional[UUID] = None) -> ServiceResult[Dict[str, Any]]:
        """Get workflow-specific metadata"""
        base_result = await super().get_search_metadata(account_id, workspace_id)
        
        if not base_result.success:
            return base_result
            
        metadata = base_result.data
        
        # Add workflow-specific filters
        metadata["statuses"] = [
            "pending", "in_progress", "completed", "failed", "cancelled"
        ]
        
        metadata["workflow_types"] = [
            "proposal_approval", "aop_approval", "budget_revision"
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
        workflow_type: Optional[str] = None,
        entity_id: Optional[UUID] = None,
        current_stage: Optional[str] = None,
        definition_id: Optional[UUID] = None,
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
        if workflow_type:
            filters["workflow_type"] = workflow_type
        if entity_id:
            filters["entity_id"] = str(entity_id)
        if current_stage:
            filters["current_stage"] = current_stage
        if definition_id:
            filters["definition_id"] = str(definition_id)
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
    entity_id: Optional[str] = None,
    current_stage: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
    **kwargs
) -> Dict[str, Any]:
    """
    Build search request for workflow runs.
    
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
    if entity_id:
        filters["entity_id"] = entity_id
    if current_stage:
        filters["current_stage"] = current_stage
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