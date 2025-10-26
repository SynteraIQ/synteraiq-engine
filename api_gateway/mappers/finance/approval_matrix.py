"""
Approval Matrix Mappers

Maps approval matrix entities to API contracts.
"""

from typing import List

from api_gateway.contracts.v1.finance.approval_matrix import (
    ApprovalLevelResponse,
    ApprovalChainResponse,
    ApprovalMatrixResponse
)
from core_platform.entities.finance.capex.approval_matrix import (
    ApprovalLevel,
    ApprovalChain,
    ApprovalMatrix
)


class ApprovalMatrixMapper:
    """Mapper for approval matrix entities to response contracts."""

    @staticmethod
    def level_to_response(level: ApprovalLevel) -> ApprovalLevelResponse:
        """Convert ApprovalLevel entity to response."""

        # Build business_role nested object
        business_role_data = None
        if hasattr(level, 'business_role') and level.business_role:
            business_role_data = {
                "id": str(level.business_role.id),
                "code": level.business_role.code,
                "name": level.business_role.name,
                "scope": level.business_role.scope,
            }

        return ApprovalLevelResponse(
            id=level.id,
            chain_id=level.chain_id,
            level_order=level.level_order,
            business_role_id=level.business_role_id,
            business_role=business_role_data,
            sla_hours=level.sla_hours,
            can_delegate=level.can_delegate,
            is_parallel=level.is_parallel,
            created_at=level.created_at.isoformat(),
        )

    @staticmethod
    def chain_to_response(chain: ApprovalChain) -> ApprovalChainResponse:
        """Convert ApprovalChain entity to response."""
        return ApprovalChainResponse(
            id=chain.id,
            account_id=chain.account_id,
            name=chain.name,
            description=chain.description,
            is_active=chain.is_active,
            levels=[ApprovalMatrixMapper.level_to_response(level) for level in (chain.levels or [])],
            created_at=chain.created_at.isoformat(),
            updated_at=chain.updated_at.isoformat(),
        )

    @staticmethod
    def matrix_to_response(matrix: ApprovalMatrix) -> ApprovalMatrixResponse:
        """Convert ApprovalMatrix entity to response."""
        return ApprovalMatrixResponse(
            id=matrix.id,
            account_id=matrix.account_id,
            workspace_id=matrix.workspace_id,
            playbook_id=matrix.playbook_id,
            name=matrix.name,
            description=matrix.description,
            conditions=matrix.conditions,
            priority=matrix.priority,
            approval_chain_id=matrix.approval_chain_id,
            chain=ApprovalMatrixMapper.chain_to_response(matrix.chain),
            is_active=matrix.is_active,
            created_at=matrix.created_at.isoformat(),
            updated_at=matrix.updated_at.isoformat(),
        )

    @staticmethod
    def chains_to_list_response(chains: List[ApprovalChain]) -> List[ApprovalChainResponse]:
        """Convert list of chains to response list."""
        return [ApprovalMatrixMapper.chain_to_response(chain) for chain in chains]

    @staticmethod
    def matrices_to_list_response(matrices: List[ApprovalMatrix]) -> List[ApprovalMatrixResponse]:
        """Convert list of matrices to response list."""
        return [ApprovalMatrixMapper.matrix_to_response(matrix) for matrix in matrices]

