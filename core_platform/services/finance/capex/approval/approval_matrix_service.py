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

            # Validate conditions
            if not conditions:
                return ServiceResult.error_result(message="Conditions cannot be empty")

            if "amount_min" not in conditions:
                return ServiceResult.error_result(message="Conditions must include 'amount_min'")

            # Validate approval levels
            if not approval_levels or len(approval_levels) == 0:
                return ServiceResult.error_result(message="At least one approval level required")

            normalized_levels = await self._normalize_approval_levels(account_id, approval_levels)

            matrix = ApprovalMatrix(
                account_id=account_id,
                workspace_id=workspace_id,
                playbook_id=playbook_id,
                name=name,
                description=description,
                conditions=conditions,
                approval_levels=normalized_levels,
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

            # Normalize approval levels if provided
            if 'approval_levels' in update_data and update_data['approval_levels']:
                update_data['approval_levels'] = await self._normalize_approval_levels(
                    matrix.account_id,
                    update_data['approval_levels']
                )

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

    async def _normalize_approval_levels(
        self,
        account_id: UUID,
        approval_levels: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Ensure each approval level carries a valid business role ID/code pair.
        """
        normalized: List[Dict[str, Any]] = []

        for level in approval_levels:
            role_id_raw = level.get("business_role_id")
            if not role_id_raw:
                raise ValueError(f"Level {level.get('level')}: business_role_id is required")

            try:
                role_uuid = UUID(str(role_id_raw))
            except (TypeError, ValueError):
                raise ValueError(f"Level {level.get('level')}: invalid business_role_id '{role_id_raw}'")

            business_role = await self.business_role_repo.get_by_id(role_uuid)
            if not business_role or business_role.account_id != account_id:
                raise ValueError(f"Business role '{role_id_raw}' not found in this account")

            normalized.append({
                **level,
                "business_role_id": str(role_uuid),
                "business_role_code": business_role.code,
            })

        return normalized
