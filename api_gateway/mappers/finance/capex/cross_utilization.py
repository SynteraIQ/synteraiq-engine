"""
Cross-Utilization Mapper - Maps entities to response contracts

Following the established pattern:
- Direct entity to contract mapping
- No intermediate dict conversions
- Returns Pydantic response models
"""

from typing import List
from decimal import Decimal

from core_platform.entities.finance import (
    CrossUtilizationRequest,
    CrossUtilizationAllocation
)
from api_gateway.contracts.v1.finance.capex.cross_utilization import (
    CrossUtilizationRequestResponse,
    AllocationResponse
)
from api_gateway.mappers.base_display_mapper import BaseDisplayMapper
from core_platform.utils.currency_utils import normalize_unit


class CrossUtilizationMapper(BaseDisplayMapper):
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
        display_unit = normalize_unit('Lacs')
        currency_code = "INR"
        allocated_fields = CrossUtilizationMapper.build_amount_fields(
            "allocated_amount",
            amount_abs=Decimal(str(allocation.allocated_amount or 0)),
            currency_unit=display_unit,
        )
        donor_available_fields = CrossUtilizationMapper.build_amount_fields(
            "donor_available_budget",
            amount_abs=Decimal(str(allocation.donor_available_budget or 0)),
            currency_unit=display_unit,
        )
        allocated_display_value = allocated_fields.get("allocated_amount_display_value")
        donor_display_value = donor_available_fields.get("donor_available_budget_display_value")

        return AllocationResponse(
            id=allocation.id,
            donor_budget_id=allocation.donor_budget_id,
            allocated_amount=allocation.allocated_amount,
            allocated_amount_display=CrossUtilizationMapper.format_currency(
                float(allocated_display_value),
                currency=currency_code,
                value_is_display_unit=True,
            ) if allocated_display_value is not None else None,
            status=allocation.status,
            allocated_by=allocation.allocated_by,
            donor_name=allocation.donor_name,
            donor_code=allocation.donor_code,
            donor_available_budget=allocation.donor_available_budget,
            donor_available_budget_display=CrossUtilizationMapper.format_currency(
                float(donor_display_value),
                currency=currency_code,
                value_is_display_unit=True,
            ) if donor_display_value is not None else None,
            created_at=allocation.created_at,
            **allocated_fields,
            **donor_available_fields,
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
        display_unit = normalize_unit('Lacs')
        currency_code = "INR"
        requested_fields = CrossUtilizationMapper.build_amount_fields(
            "requested_amount",
            amount_abs=Decimal(str(request.requested_amount or 0)),
            currency_unit=display_unit,
        )
        total_allocated_fields = CrossUtilizationMapper.build_amount_fields(
            "total_allocated",
            amount_abs=Decimal(str(request.total_allocated or 0)),
            currency_unit=display_unit,
        )
        requested_display_value = requested_fields.get("requested_amount_display_value")
        total_allocated_display_value = total_allocated_fields.get("total_allocated_display_value")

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
            requested_amount_display=CrossUtilizationMapper.format_currency(
                float(requested_display_value),
                currency=currency_code,
                value_is_display_unit=True,
            ) if requested_display_value is not None else None,
            total_allocated=request.total_allocated,
            total_allocated_display=CrossUtilizationMapper.format_currency(
                float(total_allocated_display_value),
                currency=currency_code,
                value_is_display_unit=True,
            ) if total_allocated_display_value is not None else None,
            justification=request.justification,
            status=request.status,
            initiated_by=request.initiated_by,
            created_at=request.created_at,
            updated_at=request.updated_at,
            allocations=allocations,
            **requested_fields,
            **total_allocated_fields,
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

