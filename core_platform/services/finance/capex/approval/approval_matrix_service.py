"""
Approval Matrix Service

Simplified service for managing approval matrices with JSON levels.
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID

from core_platform.entities.finance.capex.approval_matrix import ApprovalMatrix
from core_platform.repositories.finance.capex import ApprovalMatrixRepository
from core_platform.repositories.core.business_role import BusinessRoleRepository
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.audit.decorators import audit_event

logger = logging.getLogger(__name__)


class ApprovalMatrixService:
    """
    Service for managing approval matrices with JSON-based approval levels.

    Simplified approach - no separate chain/level tables!
    """

    def __init__(
        self,
        matrix_repo: ApprovalMatrixRepository,
        business_role_repo: BusinessRoleRepository
    ):
        self.matrix_repo = matrix_repo
        self.business_role_repo = business_role_repo

    async def resolve_approval_matrix_for_proposal(
        self,
        account_id: UUID,
        amount: float,
        category: str,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        **additional_conditions
    ) -> ServiceResult[ApprovalMatrix]:
        """
        Find matching approval matrix for a proposal.

        Args:
            account_id: Account UUID
            amount: Proposal amount
            category: Proposal category
            workspace_id: Optional workspace
            playbook_id: Optional playbook
            **additional_conditions: Additional matching criteria

        Returns:
            ServiceResult with matched ApprovalMatrix
        """
        try:
            logger.info(f"🔍 Resolving approval matrix | amount={amount} | category={category}")

            proposal_conditions = {
                "amount": amount,
                "category": category,
                **additional_conditions
            }

            matrix = await self.matrix_repo.find_matching_matrix(
                account_id=account_id,
                proposal_conditions=proposal_conditions,
                workspace_id=workspace_id,
                playbook_id=playbook_id
            )

            if not matrix:
                logger.warning(f"⚠️ No matching approval matrix found")
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message=f"No approval matrix found for amount ₹{amount:,.2f} and category '{category}'",
                    data=None
                )

            logger.info(f"✅ Matched matrix: {matrix.name} ({len(matrix.approval_levels)} levels)")

            return ServiceResult.success_result(
                data=matrix,
                message=f"Found approval matrix: {matrix.name}"
            )

        except Exception as e:
            logger.error(f"❌ Error resolving approval matrix: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to resolve approval matrix: {str(e)}"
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
        approval_levels: List[Dict[str, Any]],
        priority: int = 50,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        description: Optional[str] = None,
        current_user_id: Optional[UUID] = None
    ) -> ServiceResult[ApprovalMatrix]:
        """
        Create a new approval matrix with JSON approval levels.

        Args:
            account_id: Account UUID
            name: Matrix name (e.g., "5-10L Budgeted")
            conditions: JSON conditions for matching
            approval_levels: JSON array of approval levels
            priority: Priority (higher = check first)
            workspace_id: Optional workspace scope
            playbook_id: Optional playbook scope
            description: Optional description
            current_user_id: User creating the matrix

        Returns:
            ServiceResult with created ApprovalMatrix
        """
        try:
            logger.info(f"📝 Creating approval matrix | name={name} | levels={len(approval_levels)}")

            # Check if this is a cross-util matrix
            workflow_type = conditions.get('workflow_type')
            is_cross_util = (workflow_type == 'cross_utilization')

            # Validate conditions based on matrix type
            if not conditions:
                return ServiceResult.error_result(message="Conditions cannot be empty")

            if is_cross_util:
                # For cross-util matrices, check uniqueness - only ONE allowed per playbook
                existing_cross_util = await self.matrix_repo.find_cross_util_matrix(
                    account_id=account_id,
                    playbook_id=playbook_id
                )

                if existing_cross_util:
                    return ServiceResult.error_result(
                        message=(
                            f"A cross-utilization approval matrix already exists for this playbook "
                            f"('{existing_cross_util.name}'). Only one cross-util matrix is allowed per playbook. "
                            f"Please update the existing matrix or delete it first."
                        )
                    )

                logger.info(f"✓ Cross-util matrix uniqueness check passed for playbook={playbook_id}")
            else:
                # For regular proposal matrices, amount_min is required
                if "amount_min" not in conditions:
                    return ServiceResult.error_result(message="Conditions must include 'amount_min' for non-cross-util matrices")

            # Validate approval levels
            if not approval_levels or len(approval_levels) == 0:
                return ServiceResult.error_result(message="At least one approval level required")

            # Verify all business_role_codes exist
            for level in approval_levels:
                role_code = level.get("business_role_code")
                if not role_code:
                    return ServiceResult.error_result(
                        message=f"Level {level.get('level')}: business_role_code is required"
                    )

                # Verify business role exists
                business_role = await self.business_role_repo.find_by_code(account_id, role_code)
                if not business_role:
                    return ServiceResult.error_result(
                        message=f"Business role '{role_code}' not found"
                    )

            matrix = ApprovalMatrix(
                account_id=account_id,
                workspace_id=workspace_id,
                playbook_id=playbook_id,
                name=name,
                description=description,
                conditions=conditions,
                approval_levels=approval_levels,
                priority=priority,
                is_active=True,
                created_by=current_user_id,
                updated_by=current_user_id
            )

            created = await self.matrix_repo.create_entity(matrix)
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
        List all approval matrices.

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
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message=f"Approval matrix {matrix_id} not found",
                    data=None
                )

            # If updating conditions to cross-util type, check uniqueness
            if 'conditions' in update_data:
                new_conditions = update_data['conditions']
                new_workflow_type = new_conditions.get('workflow_type')
                old_workflow_type = matrix.conditions.get('workflow_type')

                # Check if changing TO cross-util (or already is cross-util)
                if new_workflow_type == 'cross_utilization':
                    # Only check if NOT already cross-util (to allow updating existing cross-util matrix)
                    if old_workflow_type != 'cross_utilization':
                        # Changing from regular to cross-util - check uniqueness
                        existing_cross_util = await self.matrix_repo.find_cross_util_matrix(
                            account_id=matrix.account_id,
                            playbook_id=matrix.playbook_id,
                            exclude_id=matrix_id  # Exclude current matrix
                        )

                        if existing_cross_util:
                            return ServiceResult.error_result(
                                message=(
                                    f"A cross-utilization approval matrix already exists for this playbook "
                                    f"('{existing_cross_util.name}'). Only one cross-util matrix is allowed per playbook. "
                                    f"Please delete the existing matrix first or update it instead."
                                )
                            )

                        logger.info(f"✓ Cross-util matrix uniqueness check passed for update")

            # Update fields
            for field, value in update_data.items():
                if hasattr(matrix, field):
                    setattr(matrix, field, value)
                    logger.debug(f"  Updated {field}: {value}")

            matrix.updated_by = current_user_id

            # Flush changes to database
            await self.matrix_repo.session.flush()
            await self.matrix_repo.session.refresh(matrix)
            logger.info(f"✅ Matrix updated | name={matrix.name}")

            return ServiceResult.success_result(
                data=matrix,
                message=f"Approval matrix '{matrix.name}' updated successfully"
            )

        except Exception as e:
            logger.error(f"❌ Error updating approval matrix: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to update approval matrix: {str(e)}"
            )

    @audit_event(
        event_type="approval_matrix.deleted",
        entity_type="ApprovalMatrix",
        extract_entity_id=lambda result: None,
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

            matrix = await self.matrix_repo.get_by_id(matrix_id)
            if not matrix:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message=f"Approval matrix {matrix_id} not found",
                    data=None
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
