"""
Cross-Utilization Mapper - Maps entities to response contracts

Following the established pattern:
- Direct entity to contract mapping
- No intermediate dict conversions
- Returns Pydantic response models
"""

from typing import List

from core_platform.entities.finance import (
    CrossUtilizationRequest,
    CrossUtilizationAllocation
)
from api_gateway.contracts.v1.finance.capex.cross_utilization import (
    CrossUtilizationRequestResponse,
    AllocationResponse
)


class CrossUtilizationMapper:
    """Maps cross-utilization entities to response contracts"""

    @staticmethod
    def allocation_to_response(allocation: CrossUtilizationAllocation) -> AllocationResponse:
        """
        Convert CrossUtilizationAllocation entity to AllocationResponse.

        Args:
            allocation: CrossUtilizationAllocation entity

        Returns:
            AllocationResponse instance
        """
        return AllocationResponse(
            id=allocation.id,
            donor_budget_id=allocation.donor_budget_id,
            allocated_amount=allocation.allocated_amount,
            allocated_amount_display=f"₹{allocation.allocated_amount:,.2f}" if allocation.allocated_amount else None,
            status=allocation.status,
            allocated_by=allocation.allocated_by,
            donor_name=allocation.donor_name,
            donor_code=allocation.donor_code,
            donor_available_budget=allocation.donor_available_budget,
            donor_available_budget_display=f"₹{allocation.donor_available_budget:,.2f}" if allocation.donor_available_budget else None,
            created_at=allocation.created_at
        )

    @staticmethod
    def request_to_response(
        request: CrossUtilizationRequest,
        include_allocations: bool = True
    ) -> CrossUtilizationRequestResponse:
        """
        Convert CrossUtilizationRequest entity to CrossUtilizationRequestResponse.

        Args:
            request: CrossUtilizationRequest entity
            include_allocations: Whether to include allocations

        Returns:
            CrossUtilizationRequestResponse instance
        """
        allocations = []
        if include_allocations and request.allocations:
            allocations = [
                CrossUtilizationMapper.allocation_to_response(alloc)
                for alloc in request.allocations
            ]

        return CrossUtilizationRequestResponse(
            id=request.id,
            account_id=request.account_id,
            workspace_id=request.workspace_id,
            playbook_id=request.playbook_id,
            triggering_entity_type=request.triggering_entity_type,
            triggering_entity_id=request.triggering_entity_id,
            requesting_entity_type=request.requesting_entity_type,
            requesting_entity_id=request.requesting_entity_id,
            type=request.type,
            requested_amount=request.requested_amount,
            requested_amount_display=f"₹{request.requested_amount:,.2f}" if request.requested_amount else None,
            total_allocated=request.total_allocated,
            total_allocated_display=f"₹{request.total_allocated:,.2f}" if request.total_allocated else None,
            justification=request.justification,
            status=request.status,
            initiated_by=request.initiated_by,
            created_at=request.created_at,
            updated_at=request.updated_at,
            allocations=allocations
        )

    @staticmethod
    def requests_to_list_response(
        requests: List[CrossUtilizationRequest]
    ) -> List[CrossUtilizationRequestResponse]:
        """
        Convert list of requests to list of responses.

        Args:
            requests: List of CrossUtilizationRequest entities

        Returns:
            List of CrossUtilizationRequestResponse instances
        """
        return [
            CrossUtilizationMapper.request_to_response(request)
            for request in requests
        ]

