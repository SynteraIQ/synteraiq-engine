"""
Approval Threshold Service

Manages approval thresholds for CapEx proposals.
Follows proper service layer architecture pattern.
"""

from typing import List, Dict, Any, Optional
from uuid import UUID
from decimal import Decimal
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.exc import IntegrityError

from core_platform.entities.finance.capex.approval_threshold import ApprovalThreshold
from core_platform.repositories.base_repository import BaseRepository
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ApprovalThresholdRepository(BaseRepository[ApprovalThreshold]):
    """Repository for ApprovalThreshold entity operations."""

    def __init__(self, session: AsyncSession):
        super().__init__(ApprovalThreshold, session)


class ApprovalThresholdService:
    """
    Service for managing approval thresholds.
    
    Handles:
    - Creating default approval thresholds for workspaces
    - Managing threshold configurations
    - Retrieving applicable thresholds for proposals
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self._repository = ApprovalThresholdRepository(session)
    
    @transactional()
    async def create_default_thresholds(
        self,
        account_id: UUID,
        workspace_id: UUID,
        created_by: Optional[UUID] = None
    ) -> ServiceResult[List[ApprovalThreshold]]:
        """
        Create default approval thresholds for a workspace.
        
        Creates multiple threshold levels for different approval amounts.
        """
        try:
            logger.info(f"📊 Creating default approval thresholds for workspace {workspace_id}")
            
            # Default threshold configurations
            threshold_configs = [
                {
                    "min_amount": Decimal("0"),
                    "max_amount": Decimal("10000"),
                    "approval_role": "manager",
                    "approval_level": 1,
                    "approval_title": "Manager Approval",
                    "description": "Department manager approval for amounts up to $10,000",
                    "auto_approve_below": Decimal("1000"),
                    "skip_if_budgeted": False
                },
                {
                    "min_amount": Decimal("10001"),
                    "max_amount": Decimal("50000"),
                    "approval_role": "director",
                    "approval_level": 2,
                    "approval_title": "Director Approval",
                    "description": "Director approval for amounts $10,001 to $50,000",
                    "skip_if_budgeted": False
                },
                {
                    "min_amount": Decimal("50001"),
                    "max_amount": Decimal("100000"),
                    "approval_role": "vp",
                    "approval_level": 3,
                    "approval_title": "VP Approval",
                    "description": "Vice President approval for amounts $50,001 to $100,000",
                    "skip_if_budgeted": False
                },
                {
                    "min_amount": Decimal("100001"),
                    "max_amount": Decimal("500000"),
                    "approval_role": "cfo",
                    "approval_level": 4,
                    "approval_title": "CFO Approval",
                    "description": "CFO approval for amounts $100,001 to $500,000",
                    "skip_if_budgeted": False
                },
                {
                    "min_amount": Decimal("500001"),
                    "max_amount": None,  # No upper limit
                    "approval_role": "board",
                    "approval_level": 5,
                    "approval_title": "Board Approval",
                    "description": "Board approval for amounts above $500,000",
                    "skip_if_budgeted": False
                }
            ]
            
            thresholds = []
            for config in threshold_configs:
                threshold = ApprovalThreshold(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    min_amount=config["min_amount"],
                    max_amount=config["max_amount"],
                    approval_role=config["approval_role"],
                    approval_level=config["approval_level"],
                    approval_title=config["approval_title"],
                    description=config["description"],
                    auto_approve_below=config.get("auto_approve_below"),
                    skip_if_budgeted=config["skip_if_budgeted"],
                    skip_if_recurring=False,
                    is_active=True,
                    created_by=created_by
                )
                
                created_threshold = await self._repository.create_entity(threshold)
                thresholds.append(created_threshold)
                
                logger.info(
                    f"✅ Created threshold: {config['approval_title']} "
                    f"(${config['min_amount']} - {config['max_amount'] or 'unlimited'})"
                )
            
            logger.info(f"📊 Successfully created {len(thresholds)} approval thresholds")
            
            return ServiceResult.success_result(
                message=f"Created {len(thresholds)} default approval thresholds",
                data=thresholds,
                metadata={
                    "account_id": str(account_id),
                    "workspace_id": str(workspace_id),
                    "thresholds_created": len(thresholds)
                }
            )
            
        except IntegrityError as e:
            logger.error(f"Integrity error creating thresholds: {e}")
            return ServiceResult.error_result(
                message="Failed to create thresholds - duplicate threshold levels",
                errors=[str(e)],
                metadata={"integrity_error": True}
            )
        except Exception as e:
            logger.error(f"Failed to create default thresholds: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create default approval thresholds",
                errors=[str(e)],
                metadata={"workspace_id": str(workspace_id)}
            )
    
    async def get_applicable_thresholds(
        self,
        workspace_id: UUID,
        amount: Decimal,
        is_budgeted: bool = False
    ) -> ServiceResult[List[ApprovalThreshold]]:
        """
        Get approval thresholds applicable to a specific amount.
        
        Args:
            workspace_id: The workspace ID
            amount: The proposal amount
            is_budgeted: Whether the proposal is budgeted
            
        Returns:
            List of applicable approval thresholds ordered by approval level
        """
        try:
            # Query thresholds for the workspace
            stmt = select(ApprovalThreshold).where(
                and_(
                    ApprovalThreshold.workspace_id == workspace_id,
                    ApprovalThreshold.is_active == True,
                    ApprovalThreshold.min_amount <= amount,
                    # Handle NULL max_amount (unlimited)
                    (ApprovalThreshold.max_amount.is_(None)) | 
                    (ApprovalThreshold.max_amount >= amount)
                )
            ).order_by(ApprovalThreshold.approval_level)
            
            result = await self.session.execute(stmt)
            thresholds = result.scalars().all()
            
            # Filter out thresholds that should be skipped
            applicable = []
            for threshold in thresholds:
                if threshold.skip_if_budgeted and is_budgeted:
                    logger.info(f"⏭️ Skipping threshold {threshold.approval_title} (budgeted item)")
                    continue
                    
                if threshold.should_auto_approve(amount, is_budgeted):
                    logger.info(f"✅ Auto-approving threshold {threshold.approval_title}")
                    continue
                    
                applicable.append(threshold)
            
            return ServiceResult.success_result(
                message=f"Found {len(applicable)} applicable thresholds",
                data=applicable,
                metadata={
                    "workspace_id": str(workspace_id),
                    "amount": float(amount),
                    "is_budgeted": is_budgeted,
                    "applicable_count": len(applicable)
                }
            )
            
        except Exception as e:
            logger.error(f"Error retrieving applicable thresholds: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve applicable thresholds",
                errors=[str(e)]
            )
    
    async def update_threshold(
        self,
        threshold_id: UUID,
        updates: Dict[str, Any]
    ) -> ServiceResult[Optional[ApprovalThreshold]]:
        """
        Update an existing approval threshold.
        
        Args:
            threshold_id: The threshold ID to update
            updates: Dictionary of fields to update
            
        Returns:
            Updated threshold or None if not found
        """
        try:
            threshold = await self._repository.get_by_id(threshold_id)
            
            if not threshold:
                return ServiceResult.error_result(
                    message="Approval threshold not found",
                    errors=["Threshold not found"],
                    metadata={"threshold_id": str(threshold_id)}
                )
            
            # Update allowed fields
            allowed_fields = [
                'min_amount', 'max_amount', 'approval_role', 'approval_level',
                'approval_title', 'description', 'auto_approve_below',
                'skip_if_budgeted', 'skip_if_recurring', 'is_active'
            ]
            
            for field, value in updates.items():
                if field in allowed_fields:
                    setattr(threshold, field, value)
            
            updated_threshold = await self._repository.update_entity(threshold)
            
            return ServiceResult.success_result(
                message="Approval threshold updated successfully",
                data=updated_threshold
            )
            
        except Exception as e:
            logger.error(f"Error updating threshold {threshold_id}: {e}")
            return ServiceResult.error_result(
                message="Failed to update approval threshold",
                errors=[str(e)]
            )
