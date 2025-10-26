"""
Approval Matrix Service

Business logic for approval matrix matching and management.
Follows clean architecture with ServiceResult pattern, logging, and audit trail.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal
import logging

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
from core_platform.repositories.playbook.business_role_repository import BusinessRoleRepository
from core_platform.exceptions import ResourceNotFoundException, BusinessException
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.logging import get_logger
from core_platform.services.audit.decorators import audit_event

logger = get_logger(__name__)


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
        self.business_role_repo = BusinessRoleRepository(session)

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
    ) -> ServiceResult[Optional[ApprovalChain]]:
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
            ServiceResult with ApprovalChain or None if no match
        """
        try:
            logger.info(f"🔍 Resolving approval chain | amount={amount} | budgeted={is_budgeted}")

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

            logger.debug(f"Proposal conditions: {proposal_conditions}")

            # Find matching matrix
            matrix = await self.matrix_repo.find_matching_matrix(
                account_id=account_id,
                proposal_conditions=proposal_conditions,
                workspace_id=workspace_id,
                playbook_id=playbook_id
            )

            if matrix:
                logger.info(f"✅ Matched matrix: {matrix.name} | chain={matrix.chain.name} | levels={len(matrix.chain.levels)}")
                return ServiceResult.success_result(
                    data=matrix.chain,
                    message=f"Matched approval matrix: {matrix.name}"
                )
            else:
                logger.warning(f"⚠️ No matching approval matrix found | amount={amount} | budgeted={is_budgeted}")
                return ServiceResult.success_result(
                    data=None,
                    message="No matching approval matrix found"
                )

        except Exception as e:
            logger.error(f"❌ Error resolving approval chain: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to resolve approval chain: {str(e)}"
            )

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

    @audit_event(
        event_type="approval_chain.created",
        entity_type="ApprovalChain",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_payload=lambda args, kwargs, result: {
            "name": kwargs.get("name"),
            "levels_count": len(kwargs.get("levels", [])),
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("current_user_id")
    )
    async def create_chain_with_levels(
        self,
        account_id: UUID,
        name: str,
        levels: List[Dict[str, Any]],
        description: Optional[str] = None,
        current_user_id: Optional[UUID] = None
    ) -> ServiceResult[ApprovalChain]:
        """
        Create a new approval chain with levels.

        Args:
            account_id: Account UUID
            name: Chain name (e.g., "Standard Executive Approval")
            levels: List of level configs [{level_order: 1, business_role_id: UUID, ...}, ...]
            description: Optional description
            current_user_id: User creating the chain

        Returns:
            ServiceResult with created ApprovalChain
        """
        try:
            logger.info(f"📝 Creating approval chain | name={name} | levels={len(levels)}")

            # Validate levels
            if not levels:
                return ServiceResult.error_result(message="At least one approval level required")

            # Validate all business_role_ids exist
            for level_data in levels:
                business_role_id = level_data.get("business_role_id")
                if not business_role_id:
                    return ServiceResult.error_result(
                        message=f"Level {level_data.get('level_order')}: business_role_id is required"
                    )

                # Verify business role exists
                business_role = await self.business_role_repo.get_by_id(business_role_id)
                if not business_role:
                    return ServiceResult.error_result(
                        message=f"Business role with ID {business_role_id} not found"
                    )

            # Check for duplicate chain name
            existing = await self.chain_repo.find_by_name(account_id, name)
            if existing:
                return ServiceResult.error_result(
                    message=f"Approval chain '{name}' already exists",
                    status=ServiceResultStatus.CONFLICT
                )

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
            logger.info(f"✅ Chain created | id={created_chain.id}")

            # Create levels
            for level_data in levels:
                level = ApprovalLevel(
                    chain_id=created_chain.id,
                    level_order=level_data["level_order"],
                    business_role_id=level_data["business_role_id"],
                    sla_hours=level_data.get("sla_hours"),
                    can_delegate=level_data.get("can_delegate", False),
                    is_parallel=level_data.get("is_parallel", False),
                    created_by=current_user_id,
                    updated_by=current_user_id
                )
                await self.level_repo.create(level)
                logger.debug(f"  ✅ Level {level.level_order}: business_role_id={level.business_role_id}")

            # Reload with levels
            final_chain = await self.get_approval_chain_with_levels(created_chain.id)

            return ServiceResult.success_result(
                data=final_chain,
                message=f"Approval chain '{name}' created with {len(levels)} levels"
            )

        except Exception as e:
            logger.error(f"❌ Error creating approval chain: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to create approval chain: {str(e)}"
            )

    @audit_event(
        event_type="approval_matrix.created",
        entity_type="ApprovalMatrix",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_payload=lambda args, kwargs, result: {
            "name": kwargs.get("name"),
            "conditions": kwargs.get("conditions"),
            "priority": kwargs.get("priority"),
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("current_user_id")
    )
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
    ) -> ServiceResult[ApprovalMatrix]:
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
            ServiceResult with created ApprovalMatrix
        """
        try:
            logger.info(f"📝 Creating approval matrix | name={name} | priority={priority}")

            # Validate conditions
            if not conditions or "amount_min" not in conditions:
                return ServiceResult.error_result(message="Conditions must include 'amount_min'")

            # Verify chain exists
            chain = await self.chain_repo.get_by_id(approval_chain_id)
            if not chain:
                return ServiceResult.error_result(
                    message=f"Approval chain {approval_chain_id} not found",
                    status=ServiceResultStatus.NOT_FOUND
                )

            logger.info(f"  Using chain: {chain.name} ({len(chain.levels)} levels)")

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

            created = await self.matrix_repo.create(matrix)
            logger.info(f"✅ Matrix created | id={created.id}")

            return ServiceResult.success_result(
                data=created,
                message=f"Approval matrix '{name}' created successfully"
            )

        except Exception as e:
            logger.error(f"❌ Error creating approval matrix: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to create approval matrix: {str(e)}"
            )

    async def list_matrices(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        active_only: bool = True
    ) -> ServiceResult[List[ApprovalMatrix]]:
        """
        List all approval matrices with chains and levels.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            playbook_id: Optional playbook filter
            active_only: Only active matrices

        Returns:
            ServiceResult with list of matrices ordered by priority
        """
        try:
            logger.info(f"📋 Listing approval matrices | workspace={workspace_id} | playbook={playbook_id}")

            matrices = await self.matrix_repo.find_by_workspace(
                account_id=account_id,
                workspace_id=workspace_id,
                playbook_id=playbook_id,
                active_only=active_only
            )

            logger.info(f"✅ Found {len(matrices)} approval matrices")

            return ServiceResult.success_result(
                data=matrices,
                message=f"Retrieved {len(matrices)} approval matrices"
            )

        except Exception as e:
            logger.error(f"❌ Error listing approval matrices: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to list approval matrices: {str(e)}"
            )

    @audit_event(
        event_type="approval_matrix.updated",
        entity_type="ApprovalMatrix",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_payload=lambda args, kwargs, result: kwargs.get("update_data", {}),
        extract_actor_id=lambda args, kwargs: kwargs.get("current_user_id")
    )
    async def update_matrix(
        self,
        matrix_id: UUID,
        update_data: Dict[str, Any],
        current_user_id: Optional[UUID] = None
    ) -> ServiceResult[ApprovalMatrix]:
        """
        Update an approval matrix.

        Args:
            matrix_id: Matrix UUID
            update_data: Fields to update
            current_user_id: User updating

        Returns:
            ServiceResult with updated ApprovalMatrix
        """
        try:
            logger.info(f"✏️ Updating approval matrix | id={matrix_id}")

            matrix = await self.matrix_repo.get_by_id(matrix_id)
            if not matrix:
                return ServiceResult.error_result(
                    message=f"Approval matrix {matrix_id} not found",
                    status=ServiceResultStatus.NOT_FOUND
                )

            # Update fields
            for field, value in update_data.items():
                if hasattr(matrix, field):
                    setattr(matrix, field, value)
                    logger.debug(f"  Updated {field}: {value}")

            matrix.updated_by = current_user_id

            updated = await self.matrix_repo.update(matrix)
            logger.info(f"✅ Matrix updated | name={updated.name}")

            return ServiceResult.success_result(
                data=updated,
                message=f"Approval matrix '{updated.name}' updated successfully"
            )

        except Exception as e:
            logger.error(f"❌ Error updating approval matrix: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to update approval matrix: {str(e)}"
            )

    @audit_event(
        event_type="approval_matrix.deleted",
        entity_type="ApprovalMatrix",
        extract_entity_id=lambda result: None,  # Entity deleted, no ID to return
        extract_payload=lambda args, kwargs, result: {"matrix_id": str(kwargs.get("matrix_id"))},
        extract_actor_id=lambda args, kwargs: kwargs.get("current_user_id")
    )
    async def delete_matrix(
        self,
        matrix_id: UUID,
        current_user_id: Optional[UUID] = None
    ) -> ServiceResult[None]:
        """
        Soft delete an approval matrix.

        Args:
            matrix_id: Matrix UUID
            current_user_id: User deleting

        Returns:
            ServiceResult indicating success/failure
        """
        try:
            logger.info(f"🗑️ Deleting approval matrix | id={matrix_id}")

            # Check if matrix exists
            matrix = await self.matrix_repo.get_by_id(matrix_id)
            if not matrix:
                return ServiceResult.error_result(
                    message=f"Approval matrix {matrix_id} not found",
                    status=ServiceResultStatus.NOT_FOUND
                )

            await self.matrix_repo.delete_by_id(
                matrix_id,
                soft=True,
                current_user_id=current_user_id
            )

            logger.info(f"✅ Matrix deleted | name={matrix.name}")

            return ServiceResult.success_result(
                data=None,
                message=f"Approval matrix '{matrix.name}' deleted successfully"
            )

        except Exception as e:
            logger.error(f"❌ Error deleting approval matrix: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to delete approval matrix: {str(e)}"
            )

    @audit_event(
        event_type="approval_chain.deleted",
        entity_type="ApprovalChain",
        extract_entity_id=lambda result: None,  # Entity deleted, no ID to return
        extract_payload=lambda args, kwargs, result: {"chain_id": str(kwargs.get("chain_id"))},
        extract_actor_id=lambda args, kwargs: kwargs.get("current_user_id")
    )
    async def delete_chain(
        self,
        chain_id: UUID,
        current_user_id: Optional[UUID] = None
    ) -> ServiceResult[None]:
        """
        Soft delete an approval chain.

        Note: Will fail if chain is referenced by active matrices.

        Args:
            chain_id: Chain UUID
            current_user_id: User deleting

        Returns:
            ServiceResult indicating success/failure
        """
        try:
            logger.info(f"🗑️ Deleting approval chain | id={chain_id}")

            # Check if chain exists
            chain = await self.chain_repo.get_by_id(chain_id)
            if not chain:
                return ServiceResult.error_result(
                    message=f"Approval chain {chain_id} not found",
                    status=ServiceResultStatus.NOT_FOUND
                )

            # Check if chain is used by any active matrices
            if chain.matrices:
                active_matrices = [m for m in chain.matrices if m.is_active and not m.deleted_at]
                if active_matrices:
                    logger.warning(f"⚠️ Chain in use | matrices={len(active_matrices)}")
                    return ServiceResult.error_result(
                        message=f"Cannot delete chain '{chain.name}' - used by {len(active_matrices)} active matrices",
                        status=ServiceResultStatus.CONFLICT
                    )

            await self.chain_repo.delete_by_id(
                chain_id,
                soft=True,
                current_user_id=current_user_id
            )

            logger.info(f"✅ Chain deleted | name={chain.name}")

            return ServiceResult.success_result(
                data=None,
                message=f"Approval chain '{chain.name}' deleted successfully"
            )

        except Exception as e:
            logger.error(f"❌ Error deleting approval chain: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to delete approval chain: {str(e)}"
            )

