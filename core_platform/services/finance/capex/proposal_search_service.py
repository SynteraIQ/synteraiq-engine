"""
CapEx Proposal Search Service

Provides search functionality for CapEx proposals with advanced filtering,
sorting, and text search capabilities.
"""

from typing import List, Dict, Optional, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, and_, func, Column
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_search_service import BaseSearchService, SearchRequest
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.finance import CapExProposal
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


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

    async def transform_result(self, entity: CapExProposal) -> Any:
        """Transform CapExProposal to enriched data with department and user details"""
        from sqlalchemy import and_
        from core_platform.entities.core.department import Department
        from core_platform.entities.core.user import User
        from core_platform.entities.workflow import WorkflowRun
        from datetime import datetime, timezone
        
        # Fetch department information
        department_name = None
        if entity.department_id:
            dept_stmt = select(Department).where(Department.id == entity.department_id)
            dept_result = await self.session.execute(dept_stmt)
            department = dept_result.scalar_one_or_none()
            if department:
                department_name = department.name
        
        # Fetch submitter (user) information
        submitted_by_name = None
        if entity.submitted_by:
            user_stmt = select(User).where(User.id == entity.submitted_by)
            user_result = await self.session.execute(user_stmt)
            user = user_result.scalar_one_or_none()
            if user:
                # Get display name (full name or email)
                if user.first_name or user.last_name:
                    submitted_by_name = f"{user.first_name or ''} {user.last_name or ''}".strip()
                if not submitted_by_name:
                    submitted_by_name = user.email
            else:
                logger.warning(f"User not found for submitted_by ID: {entity.submitted_by}")
        
        # Fetch workflow run information if exists
        workflow_run = None
        if entity.id:
            workflow_stmt = select(WorkflowRun).where(
                and_(
                    WorkflowRun.entity_type == "capex_proposal",
                    WorkflowRun.entity_id == entity.id
                )
            ).order_by(WorkflowRun.created_at.desc()).limit(1)
            workflow_result = await self.session.execute(workflow_stmt)
            workflow_run = workflow_result.scalar_one_or_none()
        
        # Calculate TAT (Turn Around Time)
        tat_display = None
        if entity.submitted_at:
            now = datetime.now(timezone.utc)
            submitted_at = entity.submitted_at
            if submitted_at.tzinfo is None:
                submitted_at = submitted_at.replace(tzinfo=timezone.utc)
            time_diff = now - submitted_at
            days = time_diff.days
            hours = time_diff.seconds // 3600
            if days > 0:
                tat_display = f"{days}d {hours}h"
            else:
                minutes = (time_diff.seconds % 3600) // 60
                if hours > 0:
                    tat_display = f"{hours}h {minutes}m"
                else:
                    tat_display = f"{minutes}m"
        
        # Count attachments
        attachment_count = len(entity.attachments) if hasattr(entity, 'attachments') and entity.attachments else 0
        
        # Build enriched data structure
        enriched_data = {
            'proposal': entity,
            'department_id': str(entity.department_id) if entity.department_id else None,
            'department_name': department_name,
            'submitted_by_name': submitted_by_name,
            'workflow_run_id': str(workflow_run.id) if workflow_run else None,
            'workflow_run': workflow_run,
            'tat_display': tat_display,
            'attachment_count': attachment_count
        }
        
        return enriched_data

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

        # Include related entities if they exist
        query = query.options(
            selectinload(CapExProposal.department),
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

    async def enrich_results(self, items: List[Any]) -> List[Any]:
        """Add computed fields to proposals"""
        # Items are entities - enrichment happens in the mapper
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
        
        result = await self.session.execute(amount_query)
        amount_range = result.one()
        
        metadata["amount_range"] = {
            "min": float(amount_range.min or 0),
            "max": float(amount_range.max or 0)
        }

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
        department_id: Optional[UUID] = None,
        # Amount range
        amount_min: Optional[float] = None,
        amount_max: Optional[float] = None,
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
        if priority:
            filters["priority"] = priority
        if department_id:
            filters["department_id"] = str(department_id)
        if amount_min or amount_max:
            filters["amount"] = {}
            if amount_min:
                filters["amount"]["gte"] = amount_min
            if amount_max:
                filters["amount"]["lte"] = amount_max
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
    
    @staticmethod
    def build_search_request_from_body(
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        search_body: Dict[str, Any] = None
    ) -> SearchRequest:
        """Build SearchRequest from request body (POST endpoint)"""
        if not search_body:
            search_body = {}
        
        return SearchRequest(
            account_id=account_id,
            workspace_id=workspace_id,
            search_term=search_body.get("search_term", ""),
            filters=search_body.get("filters", {}),
            sort_by=search_body.get("sort_by", "created_at"),
            sort_order=search_body.get("sort_order", "desc"),
            page=search_body.get("page", 1),
            page_size=search_body.get("page_size", 20)
        )


def build_search_request(
    account_id: UUID,
    workspace_id: Optional[UUID] = None,
    search: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    category: Optional[str] = None,
    amount_min: Optional[float] = None,
    amount_max: Optional[float] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
    **kwargs
) -> Dict[str, Any]:
    """
    Build search request for CapEx proposals.
    
    This helper function constructs the search request dict
    that can be passed to the search service.
    """
    from datetime import datetime
    from core_platform.services.base_search_service import SearchRequest
    
    filters = {}
    
    if status:
        filters["status"] = status
    if priority:
        filters["priority"] = priority
    if category:
        filters["category"] = category
    if amount_min is not None or amount_max is not None:
        filters["amount"] = {}
        if amount_min is not None:
            filters["amount"]["gte"] = amount_min
        if amount_max is not None:
            filters["amount"]["lte"] = amount_max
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