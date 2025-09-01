"""
Example Implementation of Standardized List Pattern

This file demonstrates how to implement the standardized list pattern
for both routers and services. Use this as a template for all list endpoints.
"""

# ============================================================================
# ROUTER EXAMPLE - Proposal Router with Standardized List
# ============================================================================

from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session

# Import standardized contracts
from api_gateway.contracts.v1.common.pagination import (
    PaginationParams, 
    SearchParams, 
    SortParams,
    ListResponse
)
from api_gateway.contracts.v1.finance.filters import ProposalFilters
from api_gateway.contracts.v1.finance.capex.proposal import ProposalListItemResponse

# Import handler and services
from api_gateway.dependencies.list_handler import ListHandler
from core_platform.services.finance.capex import CapExProposalService
from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper

router = APIRouter(prefix="/proposals", tags=["Proposals"])


# ============================================================================
# STANDARDIZED LIST ENDPOINT
# ============================================================================
@router.get("", response_model=ListResponse[ProposalListItemResponse])
async def list_proposals(
    # Standard pagination, search, and sort params
    pagination: PaginationParams = Depends(),
    search: SearchParams = Depends(),
    sort: SortParams = Depends(),
    
    # Entity-specific filters
    filters: ProposalFilters = Depends(),
    
    # Standard dependencies
    _: bool = Depends(PermissionChecker("proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> ListResponse[ProposalListItemResponse]:
    """
    List proposals with standardized pagination, search, and filters.
    
    Features:
    - Pagination: page (1-based) and page_size (default 20, max 100)
    - Search: search term with optional field specification
    - Sort: sort_by field and sort_order (asc/desc)
    - Filters: status, category, priority, department, etc.
    
    Returns:
        Standardized ListResponse with items, pagination metadata, and applied filters
    """
    
    handler = ListHandler[ProposalListItemResponse, CapExProposalService](
        session=session,
        current_user=current_user,
        service_class=CapExProposalService,
        mapper_func=CapExProposalMapper.to_list_item_response
    )
    
    return await handler.list_items(
        pagination=pagination,
        search=search,
        sort=sort,
        filters=filters.to_dict()
    )


# ============================================================================
# ALTERNATIVE: Direct Implementation (without ListHandler)
# ============================================================================
@router.get("/alt", response_model=ListResponse[ProposalListItemResponse])
async def list_proposals_alt(
    pagination: PaginationParams = Depends(),
    search: SearchParams = Depends(),
    sort: SortParams = Depends(),
    filters: ProposalFilters = Depends(),
    _: bool = Depends(PermissionChecker("proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> ListResponse[ProposalListItemResponse]:
    """Alternative implementation without ListHandler for more control."""
    
    # Initialize service
    service = CapExProposalService(session)
    
    # Call service with standardized parameters
    result = await service.list_items(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        
        # Pagination
        page=pagination.page,
        page_size=pagination.page_size,
        
        # Search
        search=search.search if search else None,
        search_fields=search.search_fields if search else None,
        
        # Sort
        sort_by=sort.sort_by if sort else None,
        sort_order=sort.sort_order if sort else "desc",
        
        # Entity-specific filters
        **filters.to_dict()
    )
    
    if not result.success:
        raise HTTPException(
            status_code=400,
            detail={"message": result.message, "errors": result.errors}
        )
    
    # Map items
    items = [
        CapExProposalMapper.to_list_item_response(item)
        for item in result.data.get("items", [])
    ]
    
    # Build response
    from api_gateway.contracts.v1.common.pagination import PaginationMeta
    
    return ListResponse[ProposalListItemResponse](
        message=f"Retrieved {len(items)} proposals",
        items=items,
        pagination=PaginationMeta.from_request(
            page=pagination.page,
            page_size=pagination.page_size,
            total=result.data.get("total", 0)
        ),
        filters_applied=result.data.get("filters_applied")
    )


# ============================================================================
# SERVICE EXAMPLE - Proposal Service with Standardized List
# ============================================================================

from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy import select, or_, and_, func
from sqlalchemy.orm import selectinload, joinedload

from core_platform.services.base_list_service import BaseListService
from core_platform.entities.finance.capex import CapExProposal, AOPProject
from core_platform.entities.core import User, Department
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class CapExProposalServiceStandardized(BaseListService[CapExProposal]):
    """
    Example service implementing standardized list pattern.
    
    This service extends BaseListService and implements required abstract methods.
    """
    
    def get_entity_class(self) -> type[CapExProposal]:
        """Return the entity class this service manages."""
        return CapExProposal
    
    def get_base_query(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> select:
        """
        Get base query with tenant isolation and eager loading.
        
        CRITICAL: Must include account_id for tenant isolation!
        """
        query = select(CapExProposal).where(
            CapExProposal.account_id == account_id,  # REQUIRED: Tenant isolation
            CapExProposal.deleted_at.is_(None)  # Exclude soft-deleted
        )
        
        # Add workspace filter if provided
        if workspace_id:
            query = query.where(CapExProposal.workspace_id == workspace_id)
        
        # Eager load common relationships
        query = query.options(
            joinedload(CapExProposal.department),
            joinedload(CapExProposal.aop_project),
            joinedload(CapExProposal.submitter),
            selectinload(CapExProposal.attachments)
        )
        
        return query
    
    def apply_search(
        self,
        query: select,
        search_term: str,
        search_fields: Optional[List[str]] = None
    ) -> select:
        """
        Apply search filters to the query.
        
        Search in multiple fields if search_fields not specified.
        """
        if not search_term:
            return query
        
        # Default search fields if not specified
        if not search_fields:
            search_fields = ["name", "description", "proposal_no", "justification"]
        
        # Build OR conditions for search
        search_conditions = []
        for field in search_fields:
            if hasattr(CapExProposal, field):
                column = getattr(CapExProposal, field)
                search_conditions.append(
                    func.lower(column).contains(search_term.lower())
                )
        
        if search_conditions:
            query = query.where(or_(*search_conditions))
        
        return query
    
    def apply_entity_filters(
        self,
        query: select,
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        department_id: Optional[UUID] = None,
        aop_project_id: Optional[UUID] = None,
        fiscal_year: Optional[str] = None,
        min_amount: Optional[float] = None,
        max_amount: Optional[float] = None,
        has_attachments: Optional[bool] = None,
        **kwargs
    ) -> select:
        """Apply proposal-specific filters."""
        
        if status:
            query = query.where(CapExProposal.status == status)
        
        if category:
            query = query.where(CapExProposal.category == category)
        
        if priority:
            query = query.where(CapExProposal.priority == priority)
        
        if department_id:
            query = query.where(CapExProposal.department_id == department_id)
        
        if aop_project_id:
            query = query.where(CapExProposal.aop_project_id == aop_project_id)
        
        if fiscal_year:
            query = query.where(CapExProposal.fiscal_year == fiscal_year)
        
        if min_amount is not None:
            query = query.where(CapExProposal.amount >= min_amount)
        
        if max_amount is not None:
            query = query.where(CapExProposal.amount <= max_amount)
        
        # Note: has_attachments would require a subquery or join
        # This is just an example
        
        return query
    
    async def enrich_items(
        self,
        items: List[CapExProposal],
        include_details: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Enrich proposals with additional data.
        
        This is where you add:
        - Related entity names (department_name, submitter_name, etc.)
        - Computed fields (TAT, workflow progress, etc.)
        - Aggregated data (attachment count, approval count, etc.)
        """
        enriched = []
        
        for proposal in items:
            enriched_item = {
                "proposal": proposal,  # Include the entity itself
                
                # Names from relationships
                "department_name": proposal.department.name if proposal.department else None,
                "aop_project_name": proposal.aop_project.name if proposal.aop_project else None,
                "submitter_name": proposal.submitter.full_name if proposal.submitter else None,
                
                # Computed fields
                "tat_days": self._calculate_tat(proposal),
                "attachment_count": len(proposal.attachments) if proposal.attachments else 0,
                "has_sow": any(a.file_type == "sow" for a in (proposal.attachments or [])),
                
                # Workflow progress (simplified)
                "workflow_progress": {
                    "current_step": 2,
                    "total_steps": 5,
                    "percentage": 40
                } if proposal.workflow_run_id else None
            }
            
            # Add more details if requested
            if include_details:
                enriched_item["approval_history"] = await self._get_approval_history(proposal.id)
                enriched_item["comments"] = await self._get_comments(proposal.id)
            
            enriched.append(enriched_item)
        
        return enriched
    
    def _calculate_tat(self, proposal: CapExProposal) -> Optional[int]:
        """Calculate Turn-Around-Time in days."""
        if proposal.submitted_at and proposal.approved_at:
            delta = proposal.approved_at - proposal.submitted_at
            return delta.days
        return None
    
    async def _get_approval_history(self, proposal_id: UUID) -> List[Dict]:
        """Get approval history for a proposal."""
        # Implementation would query approval table
        return []
    
    async def _get_comments(self, proposal_id: UUID) -> List[Dict]:
        """Get comments for a proposal."""
        # Implementation would query comments table
        return []


# ============================================================================
# USAGE EXAMPLES
# ============================================================================

"""
1. ROUTER USAGE:
   - Import standard contracts (PaginationParams, SearchParams, etc.)
   - Use Depends() to inject them
   - Return ListResponse[YourItemType]
   - Use ListHandler for consistency

2. SERVICE USAGE:
   - Extend BaseListService[YourEntity]
   - Implement abstract methods
   - Focus on business logic in enrich_items()
   - Let base class handle pagination/search/sort

3. CLIENT USAGE:
   GET /api/v1/proposals?
       page=1&
       page_size=20&
       search=budget&
       search_fields=name,description&
       sort_by=created_at&
       sort_order=desc&
       status=submitted&
       category=budgeted&
       min_amount=10000

4. RESPONSE FORMAT:
   {
     "success": true,
     "message": "Retrieved 15 proposals",
     "items": [...],
     "pagination": {
       "page": 1,
       "page_size": 20,
       "total": 150,
       "total_pages": 8,
       "has_next": true,
       "has_prev": false
     },
     "filters_applied": {
       "status": "submitted",
       "category": "budgeted",
       "min_amount": 10000
     }
   }
"""