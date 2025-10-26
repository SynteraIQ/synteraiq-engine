"""
Approval Matrix Service

Business logic for approval matrix matching and management.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance.capex.approval_matrix import (
    ApprovalMatrix,
    ApprovalChain,
    ApprovalLevel
)
from core_platform.repositories.finance.approval_matrix_repository import (
    ApprovalMatrixRepository,
    ApprovalChainRepository,
    ApprovalLevelRepository
)
from core_platform.exceptions import ResourceNotFoundException, BusinessException


class ApprovalMatrixService:
    """
    Service for managing approval matrices and resolving approval chains.

    Key responsibility: Match proposal attributes to correct approval chain.
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.matrix_repo = ApprovalMatrixRepository(session)
        self.chain_repo = ApprovalChainRepository(session)
        self.level_repo = ApprovalLevelRepository(session)

    async def resolve_approval_chain(
        self,
        account_id: UUID,
        amount: Decimal,
        is_budgeted: bool,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        category: Optional[str] = None,
        department_id: Optional[UUID] = None,
        urgency: Optional[str] = None
    ) -> Optional[ApprovalChain]:
        """
        Resolve the correct approval chain for a proposal.

        Matches proposal attributes against matrix conditions.
        Returns the highest priority matching chain.

        Args:
            account_id: Account UUID
            amount: Proposal amount
            is_budgeted: Whether proposal is in AOP
            workspace_id: Optional workspace
            playbook_id: Optional playbook
            category: Optional proposal category
            department_id: Optional department
            urgency: Optional urgency level

        Returns:
            ApprovalChain with levels loaded, or None if no match
        """
        # Build proposal conditions
        proposal_conditions = {
            "amount": float(amount),  # Convert Decimal to float for JSON comparison
            "is_budgeted": is_budgeted,
        }

        # Add optional conditions if provided
        if category:
            proposal_conditions["category"] = category
        if department_id:
            proposal_conditions["department_id"] = str(department_id)
        if urgency:
            proposal_conditions["urgency"] = urgency

        # Find matching matrix
        matrix = await self.matrix_repo.find_matching_matrix(
            account_id=account_id,
            proposal_conditions=proposal_conditions,
            workspace_id=workspace_id,
            playbook_id=playbook_id
        )

        return matrix.chain if matrix else None

    async def get_approval_chain_with_levels(
        self,
        chain_id: UUID
    ) -> Optional[ApprovalChain]:
        """
        Get approval chain with all levels loaded.

        Args:
            chain_id: ApprovalChain UUID

        Returns:
            ApprovalChain with levels, or None
        """
        return await self.chain_repo.get_by_id(chain_id)

    async def create_chain_with_levels(
        self,
        account_id: UUID,
        name: str,
        levels: List[Dict[str, Any]],
        description: Optional[str] = None,
        current_user_id: Optional[UUID] = None
    ) -> ApprovalChain:
        """
        Create a new approval chain with levels.

        Args:
            account_id: Account UUID
            name: Chain name (e.g., "GM + VP")
            levels: List of level configs [{level_order: 1, role_code: "GM", role_title: "General Manager"}, ...]
            description: Optional description
            current_user_id: User creating the chain

        Returns:
            Created ApprovalChain with levels
        """
        # Create chain
        chain = ApprovalChain(
            account_id=account_id,
            name=name,
            description=description,
            is_active=True,
            created_by=current_user_id,
            updated_by=current_user_id
        )

        created_chain = await self.chain_repo.create(chain)

        # Create levels
        for level_data in levels:
            level = ApprovalLevel(
                chain_id=created_chain.id,
                level_order=level_data["level_order"],
                role_code=level_data["role_code"],
                role_title=level_data["role_title"],
                sla_hours=level_data.get("sla_hours"),
                can_delegate=level_data.get("can_delegate", False),
                is_parallel=level_data.get("is_parallel", False),
                created_by=current_user_id,
                updated_by=current_user_id
            )
            await self.level_repo.create(level)

        # Reload with levels
        return await self.get_approval_chain_with_levels(created_chain.id)

    async def create_matrix(
        self,
        account_id: UUID,
        name: str,
        conditions: Dict[str, Any],
        approval_chain_id: UUID,
        priority: int = 50,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        description: Optional[str] = None,
        current_user_id: Optional[UUID] = None
    ) -> ApprovalMatrix:
        """
        Create a new approval matrix.

        Args:
            account_id: Account UUID
            name: Matrix name (e.g., "Budgeted ₹5-10L")
            conditions: JSON conditions for matching
            approval_chain_id: Chain to apply when matched
            priority: Priority (higher = check first)
            workspace_id: Optional workspace scope
            playbook_id: Optional playbook scope
            description: Optional description
            current_user_id: User creating the matrix

        Returns:
            Created ApprovalMatrix
        """
        # Verify chain exists
        chain = await self.chain_repo.get_by_id(approval_chain_id)
        if not chain:
            raise ResourceNotFoundException(f"Approval chain {approval_chain_id} not found")

        matrix = ApprovalMatrix(
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            name=name,
            description=description,
            conditions=conditions,
            priority=priority,
            approval_chain_id=approval_chain_id,
            is_active=True,
            created_by=current_user_id,
            updated_by=current_user_id
        )

        return await self.matrix_repo.create(matrix)

    async def list_matrices(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        active_only: bool = True
    ) -> List[ApprovalMatrix]:
        """
        List all approval matrices with chains and levels.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            playbook_id: Optional playbook filter
            active_only: Only active matrices

        Returns:
            List of matrices ordered by priority
        """
        return await self.matrix_repo.find_by_workspace(
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            active_only=active_only
        )

    async def update_matrix(
        self,
        matrix_id: UUID,
        update_data: Dict[str, Any],
        current_user_id: Optional[UUID] = None
    ) -> ApprovalMatrix:
        """
        Update an approval matrix.

        Args:
            matrix_id: Matrix UUID
            update_data: Fields to update
            current_user_id: User updating

        Returns:
            Updated ApprovalMatrix
        """
        matrix = await self.matrix_repo.get_by_id(matrix_id)
        if not matrix:
            raise ResourceNotFoundException(f"Approval matrix {matrix_id} not found")

        # Update fields
        for field, value in update_data.items():
            if hasattr(matrix, field):
                setattr(matrix, field, value)

        matrix.updated_by = current_user_id

        return await self.matrix_repo.update(matrix)

    async def delete_matrix(
        self,
        matrix_id: UUID,
        current_user_id: Optional[UUID] = None
    ) -> None:
        """
        Soft delete an approval matrix.

        Args:
            matrix_id: Matrix UUID
            current_user_id: User deleting
        """
        await self.matrix_repo.delete_by_id(
            matrix_id,
            soft=True,
            current_user_id=current_user_id
        )

    async def delete_chain(
        self,
        chain_id: UUID,
        current_user_id: Optional[UUID] = None
    ) -> None:
        """
        Soft delete an approval chain.

        Note: Will fail if chain is referenced by active matrices.

        Args:
            chain_id: Chain UUID
            current_user_id: User deleting
        """
        # Check if chain is used by any active matrices
        chain = await self.chain_repo.get_by_id(chain_id)
        if chain and chain.matrices:
            active_matrices = [m for m in chain.matrices if m.is_active and not m.deleted_at]
            if active_matrices:
                raise BusinessException(
                    f"Cannot delete chain '{chain.name}' - used by {len(active_matrices)} active matrices"
                )

        await self.chain_repo.delete_by_id(
            chain_id,
            soft=True,
            current_user_id=current_user_id
        )

