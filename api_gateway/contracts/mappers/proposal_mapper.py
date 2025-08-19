"""
Proposal Contract to Schema Mapper

Maps between API contracts and internal schemas for clean separation of concerns.
"""

from typing import Dict, Any, Optional
from decimal import Decimal
from uuid import UUID

from api_gateway.contracts.finance.capex.proposal import (
    CreateProposalRequest,
    UpdateProposalRequest,
    ProposalResponse,
    ProposalListItemResponse,
    ProposalListResponse,
    DashboardMetricsResponse,
    ProposalSubmitRequest,
    ProposalApprovalRequest,
    AttachmentResponse
)
from core_platform.schemas.finance.capex import (
    CapExProposalCreate,
    CapExProposalUpdate,
    CapExProposalResponse,
    CapExProposalListItem,
    CapExProposalListResponse,
    CapExProposalDashboardMetrics,
    CapExProposalSubmit,
    CapExProposalApprove,
    CapExProposalReject
)
from core_platform.entities.finance import ProposalCategory, ProposalStatus, CapExProposal


class ProposalContractMapper:
    """Maps between contracts and schemas for proposals"""
    
    @staticmethod
    def create_request_to_schema(contract: CreateProposalRequest) -> CapExProposalCreate:
        """
        Map CreateProposalRequest contract to CapExProposalCreate schema.
        
        Args:
            contract: API contract from request
            
        Returns:
            Internal schema for service layer
        """
        # Convert category string to enum
        category = ProposalCategory.BUDGETED if contract.category == "budgeted" else ProposalCategory.UNBUDGETED
        
        # Handle cost_breakdown - can be string or dict
        cost_breakdown = None  # Default to None for MVP
        if contract.cost_breakdown:
            if isinstance(contract.cost_breakdown, str):
                # If it's a string, try to parse as JSON
                try:
                    import json
                    parsed = json.loads(contract.cost_breakdown)
                    # Validate it has the expected structure
                    if isinstance(parsed, dict):
                        cost_breakdown = parsed
                except (json.JSONDecodeError, ValueError):
                    # If not valid JSON, leave as None for MVP
                    cost_breakdown = None
            elif isinstance(contract.cost_breakdown, dict):
                cost_breakdown = contract.cost_breakdown
        
        return CapExProposalCreate(
            proposal_no=contract.proposal_no,
            name=contract.name,
            description=contract.description,
            justification=contract.justification,
            payback_roi=contract.payback_roi,
            instructions=contract.instructions,
            workspace_id=contract.workspace_id,
            category=category,
            aop_project_id=contract.aop_project_id,
            currency=contract.currency,
            budget_requested=contract.budget_requested,
            exchange_rate=contract.exchange_rate,
            cost_breakdown=cost_breakdown or None,  # Pass None if empty
            priority=contract.priority,
            expected_completion_date=contract.expected_completion_date,
            vendor_details=contract.vendor_details or {}
        )
    
    @staticmethod
    def update_request_to_schema(contract: UpdateProposalRequest) -> CapExProposalUpdate:
        """
        Map UpdateProposalRequest contract to CapExProposalUpdate schema.
        
        Args:
            contract: API contract from request
            
        Returns:
            Internal schema for service layer
        """
        # Build update dict with only provided fields
        update_data = {}
        
        if contract.name is not None:
            update_data['name'] = contract.name
        if contract.description is not None:
            update_data['description'] = contract.description
        if contract.justification is not None:
            update_data['justification'] = contract.justification
        if contract.payback_roi is not None:
            update_data['payback_roi'] = contract.payback_roi
        if contract.instructions is not None:
            update_data['instructions'] = contract.instructions
        
        if contract.category is not None:
            update_data['category'] = ProposalCategory.BUDGETED if contract.category == "budgeted" else ProposalCategory.UNBUDGETED
        if contract.aop_project_id is not None:
            update_data['aop_project_id'] = contract.aop_project_id
        
        if contract.currency is not None:
            update_data['currency'] = contract.currency
        if contract.budget_requested is not None:
            update_data['budget_requested'] = contract.budget_requested
        if contract.exchange_rate is not None:
            update_data['exchange_rate'] = contract.exchange_rate
        if contract.cost_breakdown is not None:
            update_data['cost_breakdown'] = contract.cost_breakdown
        
        if contract.priority is not None:
            update_data['priority'] = contract.priority
        if contract.expected_completion_date is not None:
            update_data['expected_completion_date'] = contract.expected_completion_date
        if contract.vendor_details is not None:
            update_data['vendor_details'] = contract.vendor_details
        
        return CapExProposalUpdate(**update_data)
    
    @staticmethod
    def schema_to_response(schema: CapExProposal) -> ProposalResponse:
        """
        Map CapExProposal entity to ProposalResponse contract.
        
        Args:
            schema: CapExProposal entity from service layer
            
        Returns:
            API contract for response
        """
        return ProposalResponse(
            id=schema.id,
            proposal_no=schema.proposal_no,
            name=schema.name,
            description=schema.description,
            justification=schema.justification,
            payback_roi=schema.payback_roi,
            instructions=schema.instructions if hasattr(schema, 'instructions') else None,
            category=schema.category.value if hasattr(schema.category, 'value') else str(schema.category),
            status=schema.status.value if hasattr(schema.status, 'value') else str(schema.status),
            priority=schema.priority,
            workspace_id=schema.workspace_id if hasattr(schema, 'workspace_id') else None,
            workspace_name=getattr(schema, 'workspace_name', None) or getattr(schema, 'department_name', None),
            aop_project_id=schema.aop_project_id if hasattr(schema, 'aop_project_id') else None,
            aop_project_name=getattr(schema, 'aop_project_name', None),
            is_budgeted=getattr(schema, 'is_budgeted', schema.category == ProposalCategory.BUDGETED if hasattr(schema, 'category') else False),
            currency=schema.currency,
            budget_requested=schema.budget_requested,
            exchange_rate=schema.exchange_rate,
            budget_base=schema.budget_base,
            base_currency='INR',  # This should come from the entity/service
            cost_breakdown=schema.cost_breakdown if hasattr(schema, 'cost_breakdown') else {},
            total_capex=getattr(schema, 'total_capex', 0),
            total_opex=getattr(schema, 'total_opex', 0),
            total_cost=getattr(schema, 'total_cost', schema.budget_base if hasattr(schema, 'budget_base') else 0),
            submitted_by=getattr(schema, 'submitted_by', None),
            submitter_name=getattr(schema, 'submitter_name', None),
            submitted_at=getattr(schema, 'submitted_at', None),
            approved_by=getattr(schema, 'approved_by', None),
            approver_name=getattr(schema, 'approver_name', None),
            approved_at=getattr(schema, 'approved_at', None),
            approval_notes=getattr(schema, 'approval_notes', None),
            rejection_reason=getattr(schema, 'rejection_reason', None),
            expected_completion_date=schema.expected_completion_date,
            vendor_details=schema.vendor_details,
            attachment_count=0,  # MVP: No attachment persistence yet
            has_attachments=False,  # MVP: No attachment persistence yet
            attachments=[],  # MVP: No attachment persistence yet
            workflow_instance_id=getattr(schema, 'workflow_instance_id', None),
            workflow_state=getattr(schema, 'workflow_state', None),
            is_approved=getattr(schema, 'is_approved', False),
            is_editable=getattr(schema, 'is_editable', True),
            created_at=schema.created_at,
            updated_at=schema.updated_at
        )
    
    @staticmethod
    def schema_to_list_item(schema: CapExProposalListItem, base_currency: str) -> ProposalListItemResponse:
        """
        Map CapExProposalListItem schema to ProposalListItemResponse contract.
        
        Args:
            schema: Internal schema from service layer
            base_currency: Account's base currency
            
        Returns:
            API contract for list item
        """
        return ProposalListItemResponse(
            id=schema.id,
            proposal_no=schema.proposal_no,
            name=schema.name,
            category=schema.category.value if hasattr(schema.category, 'value') else str(schema.category),
            status=schema.status.value if hasattr(schema.status, 'value') else str(schema.status),
            priority=schema.priority,
            workspace_name=schema.department_name,
            aop_project_id=schema.aop_project_id,
            aop_project_name=schema.aop_project_name,
            is_budgeted=schema.is_budgeted,
            budget_base=schema.budget_base,
            base_currency='INR',  # This should come from the entity/service
            original_currency=schema.original_currency,
            total_cost=schema.total_cost,
            submitter_name=schema.submitter_name,
            submitted_at=schema.submitted_at,
            created_at=schema.created_at,
            updated_at=schema.updated_at
        )
    
    @staticmethod
    def schema_list_to_response(
        items: list,
        total: int,
        page: int,
        page_size: int,
        base_currency: str
    ) -> ProposalListResponse:
        """
        Map list of schemas to ProposalListResponse contract.
        
        Args:
            items: List of CapExProposalListItem schemas
            total: Total count
            page: Current page
            page_size: Items per page
            base_currency: Account's base currency
            
        Returns:
            API contract for paginated list
        """
        total_pages = (total + page_size - 1) // page_size  # Ceiling division
        
        return ProposalListResponse(
            items=[
                ProposalContractMapper.schema_to_list_item(item, base_currency)
                for item in items
            ],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1
        )
    
    @staticmethod
    def dashboard_schema_to_response(
        schema: CapExProposalDashboardMetrics
    ) -> DashboardMetricsResponse:
        """
        Map CapExProposalDashboardMetrics to DashboardMetricsResponse contract.
        
        Args:
            schema: Dashboard metrics schema
            base_currency: Account's base currency
            
        Returns:
            API contract for dashboard metrics
        """
        return DashboardMetricsResponse(
            base_currency='INR',  # This should come from the entity/service
            total_proposals=schema.total_count,
            draft_count=schema.by_status.get('draft', 0),
            pending_approval_count=schema.by_status.get('submitted', 0),
            approved_count=schema.by_status.get('approved', 0),
            rejected_count=schema.by_status.get('rejected', 0),
            on_hold_count=schema.by_status.get('on_hold', 0),
            total_budget_requested=schema.total_budget,
            total_budget_approved=schema.approved_budget,
            total_budget_pending=schema.pending_budget,
            budgeted_count=schema.by_category.get('budgeted', 0),
            unbudgeted_count=schema.by_category.get('unbudgeted', 0),
            recent_submissions=schema.recent_submissions,
            recent_approvals=schema.recent_approvals,
            average_approval_days=schema.average_approval_days,
            approval_rate=schema.approval_rate
        )
    
    @staticmethod
    def submit_request_to_schema(contract: ProposalSubmitRequest) -> CapExProposalSubmit:
        """
        Map ProposalSubmitRequest to CapExProposalSubmit schema.
        
        Args:
            contract: Submit request contract
            
        Returns:
            Internal submit schema
        """
        return CapExProposalSubmit(
            comments=contract.comments,
            urgent=contract.urgent
        )
    
    @staticmethod
    def approval_request_to_schema(contract: ProposalApprovalRequest) -> Dict[str, Any]:
        """
        Map ProposalApprovalRequest to appropriate approval/rejection schema.
        
        Args:
            contract: Approval request contract
            
        Returns:
            Dictionary with action type and schema
        """
        if contract.action == "approve":
            return {
                "action": "approve",
                "schema": CapExProposalApprove(
                    comments=contract.comments,
                    conditions=contract.conditions
                )
            }
        elif contract.action == "reject":
            return {
                "action": "reject",
                "schema": CapExProposalReject(
                    reason=contract.comments,
                    details={"conditions": contract.conditions} if contract.conditions else {}
                )
            }
        elif contract.action == "hold":
            return {
                "action": "hold",
                "schema": {
                    "comments": contract.comments,
                    "escalate_to": contract.escalate_to
                }
            }
        else:
            raise ValueError(f"Unknown action: {contract.action}")