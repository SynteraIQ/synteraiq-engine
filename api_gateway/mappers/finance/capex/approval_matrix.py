"""
Approval Matrix Mapper (Simplified)

Maps between ApprovalMatrix entities and API contracts.
"""

from typing import List
from core_platform.entities.finance.capex.approval_matrix import ApprovalMatrix
from api_gateway.contracts.v1.finance.capex.approval_matrix import (
    ApprovalMatrixResponse,
    ApprovalMatrixListResponse,
)


class ApprovalMatrixMapper:
    """Mapper for approval matrix entities to response contracts."""

    @staticmethod
    def matrix_to_response(matrix: ApprovalMatrix) -> ApprovalMatrixResponse:
        """
        Convert ApprovalMatrix entity to response.

        Simple! Just copy the JSON approval_levels directly.
        """
        return ApprovalMatrixResponse(
            id=matrix.id,
            account_id=matrix.account_id,
            workspace_id=matrix.workspace_id,
            playbook_id=matrix.playbook_id,
            name=matrix.name,
            description=matrix.description,
            conditions=matrix.conditions,
            approval_levels=matrix.approval_levels,  # JSON array - no conversion needed!
            priority=matrix.priority,
            is_active=matrix.is_active,
            created_at=matrix.created_at.isoformat(),
            updated_at=matrix.updated_at.isoformat(),
        )

    @staticmethod
    def matrices_to_list_response(
        matrices: List[ApprovalMatrix],
        total: int,
        page: int,
        page_size: int
    ) -> ApprovalMatrixListResponse:
        """Convert list of matrices to paginated response."""
        return ApprovalMatrixListResponse(
            items=[ApprovalMatrixMapper.matrix_to_response(m) for m in matrices],
            total=total,
            page=page,
            page_size=page_size
        )
