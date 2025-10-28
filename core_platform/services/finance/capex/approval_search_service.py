"""
CapEx Approval Search Service

Provides search functionality for CapEx approvals with advanced filtering,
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
from core_platform.entities.workflow import WorkflowRun
from core_platform.entities.finance.capex import CapExProposal
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ApprovalSearchService(BaseSearchService[WorkflowRun]):
    """Search service for CapEx approval requests (workflow runs)"""

    def __init__(self, session: AsyncSession):
        super().__init__(session, WorkflowRun)

    def get_service_name(self) -> str:
        """Return service name for logging"""
        return "ApprovalSearchService"

    def get_entity_name(self) -> str:
        """Get entity name for field mappings"""
        return "WorkflowRun"

    async def transform_result(self, entity: WorkflowRun) -> Any:
        """Transform WorkflowRun to enriched approval data with proposal details"""
        from core_platform.entities.finance import CapExProposal
        from core_platform.entities.core.department import Department
        from core_platform.services.core.user_service import UserService

        # Fetch the related proposal with department relationship and attachments
        proposal = None
        if entity.entity_type == "capex_proposal" and entity.entity_id:
            stmt = select(CapExProposal).where(
                CapExProposal.id == entity.entity_id
            ).options(
                selectinload(CapExProposal.attachments)
            )
            result = await self.session.execute(stmt)
            proposal = result.scalar_one_or_none()

        # Get amount (already in Lakhs)
        amount = float(proposal.amount) if proposal and proposal.amount else 0.0

        # Fetch department information
        department_name = None
        if proposal and proposal.department_id:
            dept_stmt = select(Department).where(Department.id == proposal.department_id)
            dept_result = await self.session.execute(dept_stmt)
            department = dept_result.scalar_one_or_none()
            if department:
                department_name = department.name

        # Fetch requester (submitter) information
        requester_name = None
        requester_email = None
        if proposal and proposal.submitted_by:
            user_service = UserService(self.session)
            user_result = await user_service.get_users_batch([proposal.submitted_by])
            if user_result.success and user_result.data:
                user = user_result.data.get(proposal.submitted_by)
                if user:
                    # Get display name (full name or email)
                    if user.get('first_name') or user.get('last_name'):
                        requester_name = f"{user.get('first_name', '')} {user.get('last_name', '')}".strip()
                    if not requester_name:
                        requester_name = user.get('email')
                    requester_email = user.get('email')

        # Count attachments
        attachment_count = 0
        if proposal and hasattr(proposal, 'attachments') and proposal.attachments:
            attachment_count = len(proposal.attachments)

        # Build enriched data structure similar to proposal pattern
        enriched_data = {
            'workflow_run': entity,
            'proposal': proposal,
            'proposal_name': proposal.name if proposal else "Untitled Proposal",
            'amount': amount,
            'department_name': department_name,
            'requester_name': requester_name,
            'requester_email': requester_email,
            'current_step_name': entity.current_step or "Pending Approval",
            'workflow_run_id': str(proposal.workflow_run_id) if proposal and proposal.workflow_run_id else str(entity.id),  # Get from proposal (same as ProposalSearchService!)
            'attachment_count': attachment_count
        }

        return enriched_data

    def get_base_query(self, account_id: UUID, workspace_id: Optional[UUID] = None):
        """Get base query with eager loading for approval workflow runs"""
        query = select(WorkflowRun).where(
            and_(
                WorkflowRun.account_id == account_id,
                WorkflowRun.entity_type == "capex_proposal"  # Filter for CapEx proposal workflows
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
        return [
            "run_id",
            "context",
            "metadata"
        ]

    def get_sortable_fields(self) -> Dict[str, Column]:
        """Mapping of sort fields to columns"""
        return {
            "created_at": WorkflowRun.created_at,
            "updated_at": WorkflowRun.updated_at,
            "run_id": WorkflowRun.run_id,
            "status": WorkflowRun.status,
            "started_at": WorkflowRun.started_at,
            "completed_at": WorkflowRun.completed_at
        }

    async def enrich_results(self, items: List[Any]) -> List[Any]:
        """Add computed fields to approvals"""
        # Items are entities - enrichment happens in the mapper
        return items

    async def get_search_metadata(self, account_id: UUID, workspace_id: Optional[UUID] = None) -> ServiceResult[Dict[str, Any]]:
        """Get approval-specific metadata"""
        base_result = await super().get_search_metadata(account_id, workspace_id)

        if not base_result.success:
            return base_result

        metadata = base_result.data

        # Add approval-specific filters
        metadata["statuses"] = [
            "pending", "approved", "rejected",
            "escalated", "delegated", "expired"
        ]
        metadata["levels"] = ["L1", "L2", "L3", "L4", "L5"]
        metadata["response_types"] = [
            "approve", "reject", "escalate",
            "delegate", "request_info"
        ]

        # Get approval workflow statistics
        stats_query = select(
            WorkflowRun.status,
            func.count(WorkflowRun.id).label('count')
        ).where(
            and_(
                WorkflowRun.account_id == account_id,
                WorkflowRun.workflow_type == "approval",
                WorkflowRun.deleted_at.is_(None)
            )
        )

        if workspace_id:
            stats_query = stats_query.where(WorkflowRun.workspace_id == workspace_id)

        stats_query = stats_query.group_by(WorkflowRun.status)

        result = await self.session.execute(stats_query)
        status_stats = {row.status: row.count for row in result}

        metadata["status_statistics"] = status_stats
        metadata["total_pending"] = status_stats.get("pending", 0)
        metadata["total_approved"] = status_stats.get("approved", 0)
        metadata["total_rejected"] = status_stats.get("rejected", 0)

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
        level: Optional[str] = None,
        approver_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[UUID] = None,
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
        if level:
            filters["level"] = level
        if approver_id:
            filters["approver_id"] = str(approver_id)
        if entity_type:
            filters["entity_type"] = entity_type
        if entity_id:
            filters["entity_id"] = str(entity_id)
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
    level: Optional[str] = None,
    approver_id: Optional[UUID] = None,
    proposal_id: Optional[UUID] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    overdue_only: bool = False,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
    **kwargs
) -> Dict[str, Any]:
    """
    Build search request for CapEx approvals.

    This helper function constructs the search request dict
    that can be passed to the search service.
    """
    from datetime import datetime
    from core_platform.services.base_search_service import SearchRequest

    filters = {}

    if status:
        filters["status"] = status
    if level:
        filters["level"] = level
    if approver_id:
        filters["approver_id"] = str(approver_id)
    if proposal_id:
        filters["proposal_id"] = str(proposal_id)

    # Handle overdue filter
    if overdue_only:
        filters["due_date"] = {
            "lt": datetime.utcnow().isoformat()
        }
        filters["status"] = "pending"  # Only pending can be overdue

    # Date range filter
    if date_from or date_to:
        filters["requested_at"] = {}
        if date_from:
            filters["requested_at"]["gte"] = date_from.isoformat()
        if date_to:
            filters["requested_at"]["lte"] = date_to.isoformat()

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
