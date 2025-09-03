"""
Generic Search Service Implementations for Different Domains

Shows how to extend BaseSearchService for specific entities:
- AOP Upload History Search
- Proposal Search
- Approval Search
- Workflow Search
"""

from typing import List, Dict, Optional, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, and_, or_, func, Column
from sqlalchemy.orm import selectinload, joinedload
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_search_service import (
    BaseSearchService, 
    SearchRequest
)
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.finance import (
    AOPUploadHistory, 
    AOPProject,
    CapExProposal
)
from core_platform.entities.core import User
from core_platform.entities.workflow import WorkflowRun
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


# ============================================================================
# AOP Upload History Search Service
# ============================================================================

class AOPUploadHistorySearchService(BaseSearchService[AOPUploadHistory]):
    """Search service for AOP upload history"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(session, AOPUploadHistory)
    
    def get_service_name(self) -> str:
        """Return service name for logging"""
        return "AOPUploadHistorySearchService"
    
    def get_entity_name(self) -> str:
        """Get entity name for field mappings"""
        return "AOPUploadHistory"
    
    def transform_result(self, entity: AOPUploadHistory) -> Dict[str, Any]:
        """Transform entity to response format"""
        from core_platform.services.search import ResultTransformer
        result = ResultTransformer.transform_entity_to_dict(
            entity,
            exclude_fields=["deleted_at", "created_by", "updated_by"]
        )
        
        # Add computed fields that UI expects
        result['total_projects'] = (
            (result.get('projects_created') or 0) + 
            (result.get('projects_updated') or 0) + 
            (result.get('projects_skipped') or 0)
        )
        result['has_errors'] = (result.get('error_count') or 0) > 0
        
        # Add uploader info if available
        if hasattr(entity, 'uploader') and entity.uploader:
            result['uploader_name'] = f"{entity.uploader.first_name} {entity.uploader.last_name}".strip() or entity.uploader.email
            result['uploader_email'] = entity.uploader.email
        
        return result
        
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
        
        # Don't include uploader here as it's not a relationship on the entity
        # We'll fetch user info separately in enrich_results if needed
        
        return query
    
    def get_searchable_fields(self) -> List[str]:
        """Fields that can be text searched"""
        return ["filename", "original_filename", "processing_notes", "status", "message"]
    
    def get_sortable_fields(self) -> Dict[str, Column]:
        """Mapping of sort fields to columns"""
        return {
            "uploaded_at": AOPUploadHistory.uploaded_at,
            "file_size": AOPUploadHistory.file_size,
            "filename": AOPUploadHistory.filename,
            "status": AOPUploadHistory.status,
            "projects_processed": (
                AOPUploadHistory.projects_created + 
                AOPUploadHistory.projects_updated
            )
        }
    
    async def enrich_results(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Add uploader information to results"""
        # Items are now dictionaries from transform_result
        for item in items:
            # Set default values if not present
            if 'uploader_name' not in item:
                item['uploader_name'] = "Unknown User"
            if 'uploader_email' not in item:
                item['uploader_email'] = None
        return items
    
    async def get_search_metadata(self, account_id: UUID, workspace_id: Optional[UUID] = None) -> ServiceResult[Dict[str, Any]]:
        """Get enhanced metadata for upload search"""
        # Get base metadata
        base_result = await super().get_search_metadata(account_id, workspace_id)
        
        if not base_result.success:
            return base_result
        
        metadata = base_result.data
        
        try:
            # Add upload-specific metadata
            base_filter = [
                AOPUploadHistory.account_id == account_id,
                AOPUploadHistory.deleted_at.is_(None)
            ]
            
            if workspace_id:
                base_filter.append(AOPUploadHistory.workspace_id == workspace_id)
            
            # Get status distribution
            status_query = select(
                AOPUploadHistory.status,
                func.count(AOPUploadHistory.id).label('count')
            ).where(
                and_(*base_filter)
            ).group_by(AOPUploadHistory.status)
            
            status_result = await self.session.execute(status_query)
            metadata["statuses"] = [
                {
                    "value": row.status,
                    "label": row.status.replace('_', ' ').title(),
                    "count": row.count
                }
                for row in status_result
            ]
            
            # Get file type distribution (simplified for now)
            metadata["file_types"] = [
                {"value": "XLSX", "label": "Excel (.xlsx)", "filter": "*.xlsx"},
                {"value": "CSV", "label": "CSV (.csv)", "filter": "*.csv"}
            ]
            
            # Date range presets
            metadata["date_presets"] = [
                {"value": "today", "label": "Today"},
                {"value": "yesterday", "label": "Yesterday"},
                {"value": "last7days", "label": "Last 7 days"},
                {"value": "last30days", "label": "Last 30 days"},
                {"value": "thisMonth", "label": "This month"},
                {"value": "custom", "label": "Custom range"}
            ]
            
            return ServiceResult.success_result(
                message="Upload search metadata retrieved",
                data=metadata
            )
            
        except Exception as e:
            logger.error(f"Error getting upload metadata: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get upload metadata",
                errors=[str(e)]
            )


# ============================================================================
# Proposal Search Service
# ============================================================================

class ProposalSearchService(BaseSearchService[CapExProposal]):
    """Search service for CapEx proposals"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(session, CapExProposal)
    
    def get_service_name(self) -> str:
        """Return service name for logging"""
        return "ProposalSearchService"
    
    def get_entity_name(self) -> str:
        """Get entity name for field mappings"""
        return "CapExProposal"
    
    def transform_result(self, entity: CapExProposal) -> Dict[str, Any]:
        """Transform entity to response format"""
        from core_platform.services.search import ResultTransformer
        result = ResultTransformer.transform_entity_to_dict(
            entity,
            exclude_fields=["deleted_at", "created_by", "updated_by"]
        )
        # Add computed fields
        if hasattr(entity, 'attachments'):
            result['attachment_count'] = len(entity.attachments)
        if hasattr(entity, 'workflow_runs') and entity.workflow_runs:
            latest_run = max(entity.workflow_runs, key=lambda x: x.started_at)
            result['workflow_status'] = latest_run.status
            result['workflow_stage'] = latest_run.current_stage
        return result
        
    def get_base_query(self, account_id: UUID, workspace_id: Optional[UUID] = None):
        """Get base query with eager loading"""
        query = select(CapExProposal).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.deleted_at.is_(None)
            )
        )
        
        if workspace_id:
            query = query.where(CapExProposal.workspace_id == workspace_id)
        
        # Include related entities
        query = query.options(
            selectinload(CapExProposal.department),
            selectinload(CapExProposal.workflow_runs),
            selectinload(CapExProposal.attachments)
        )
        
        return query
    
    def get_searchable_fields(self) -> List[str]:
        """Fields that can be text searched"""
        return [
            "proposal_no", 
            "name", 
            "description", 
            "justification",
            "benefits"
        ]
    
    def get_sortable_fields(self) -> Dict[str, Column]:
        """Mapping of sort fields to columns"""
        return {
            "created_at": CapExProposal.created_at,
            "updated_at": CapExProposal.updated_at,
            "proposal_no": CapExProposal.proposal_no,
            "name": CapExProposal.name,
            "amount": CapExProposal.amount,
            "status": CapExProposal.status,
            "priority": CapExProposal.priority,
            "submission_date": CapExProposal.submission_date
        }
    
    async def enrich_results(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Add computed fields to proposals"""
        # Items are already transformed to dicts in transform_result
        # Computed fields are already added there, so just return
        return items
    
    async def get_search_metadata(self, account_id: UUID, workspace_id: Optional[UUID] = None) -> ServiceResult[Dict[str, Any]]:
        """Get proposal-specific metadata"""
        base_result = await super().get_search_metadata(account_id, workspace_id)
        
        if not base_result.success:
            return base_result
        
        metadata = base_result.data
        
        # Add proposal-specific filters
        metadata["categories"] = ["budgeted", "unbudgeted"]
        metadata["priorities"] = ["low", "medium", "high", "critical"]
        metadata["statuses"] = [
            "draft", "pending_approval", "approved", 
            "rejected", "on_hold", "cancelled"
        ]
        
        # Amount ranges
        amount_query = select(
            func.min(CapExProposal.amount).label('min'),
            func.max(CapExProposal.amount).label('max')
        ).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.deleted_at.is_(None)
            )
        )
        
        if workspace_id:
            amount_query = amount_query.where(CapExProposal.workspace_id == workspace_id)
        
        amount_result = await self.session.execute(amount_query)
        amount_row = amount_result.one()
        
        metadata["amount_range"] = {
            "min": float(amount_row.min or 0),
            "max": float(amount_row.max or 0)
        }
        
        return ServiceResult.success_result(
            message="Proposal search metadata retrieved",
            data=metadata
        )


# ============================================================================
# AOP Project Search Service
# ============================================================================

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
    
    def transform_result(self, entity: AOPProject) -> Dict[str, Any]:
        """Transform entity to response format"""
        from core_platform.services.search import ResultTransformer
        return ResultTransformer.transform_entity_to_dict(
            entity,
            exclude_fields=["deleted_at", "created_by", "updated_by"]
        )
        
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
    
    async def enrich_results(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Add computed fields to projects"""
        # Items are already dictionaries from transform_result
        # Could add department names, user names, etc.
        return items


# ============================================================================
# Workflow Search Service
# ============================================================================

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
    
    def transform_result(self, entity: WorkflowRun) -> Dict[str, Any]:
        """Transform entity to response format"""
        from core_platform.services.search import ResultTransformer
        result = ResultTransformer.transform_entity_to_dict(
            entity,
            exclude_fields=["deleted_at", "created_by", "updated_by"]
        )
        # Add computed fields
        if entity.completed_at and entity.started_at:
            result['duration_seconds'] = (entity.completed_at - entity.started_at).total_seconds()
        return result
        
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
        
        # Include related entities
        query = query.options(
            selectinload(WorkflowRun.workflow_definition),
            selectinload(WorkflowRun.stages)
        )
        
        return query
    
    def get_searchable_fields(self) -> List[str]:
        """Fields that can be text searched"""
        return ["entity_id", "current_stage", "error_message"]
    
    def get_sortable_fields(self) -> Dict[str, Column]:
        """Mapping of sort fields to columns"""
        return {
            "started_at": WorkflowRun.started_at,
            "completed_at": WorkflowRun.completed_at,
            "status": WorkflowRun.status,
            "current_stage": WorkflowRun.current_stage,
            "priority": WorkflowRun.priority
        }
    
    async def enrich_results(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Add computed fields to workflow runs"""
        # Items are already transformed to dicts in transform_result
        # Duration is already calculated there, so just return
        return items


# ============================================================================
# Helper function to create search request from common parameters
# ============================================================================

def build_search_request(
    account_id: UUID,
    workspace_id: Optional[UUID] = None,
    search: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
    **kwargs
) -> SearchRequest:
    """
    Build a SearchRequest from common API parameters
    
    This helper function makes it easy to convert API parameters
    to the SearchRequest format needed by search services.
    """
    request = SearchRequest(
        account_id=account_id,
        workspace_id=workspace_id,
        search_term=search,
        page=page,
        page_size=page_size
    )
    
    # Add status filter
    if status:
        request.filters.append({
            "field": "status",
            "operator": "eq",
            "value": status
        })
    
    # Add priority filter
    if priority:
        request.filters.append({
            "field": "priority",
            "operator": "eq",
            "value": priority
        })
    
    # Add date range filters
    if date_from:
        request.filters.append({
            "field": "created_at",
            "operator": "gte",
            "value": date_from.isoformat() if hasattr(date_from, 'isoformat') else date_from
        })
    if date_to:
        request.filters.append({
            "field": "created_at",
            "operator": "lte",
            "value": date_to.isoformat() if hasattr(date_to, 'isoformat') else date_to
        })
    
    # Set sorting
    request.sort_by = sort_by
    request.sort_order = sort_order
    
    # Add any additional filters from kwargs
    for key, value in kwargs.items():
        if value is not None:
            request.filters.append({
                "field": key,
                "operator": "eq",
                "value": value
            })
    
    return request