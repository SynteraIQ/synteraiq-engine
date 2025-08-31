"""
ApprovalThreshold Repository

Handles database operations for approval threshold configuration.
"""

from typing import Any, List, Optional
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import selectinload

from core_platform.entities.finance.capex import ApprovalThreshold
from core_platform.repositories.base_repository import BaseRepository

class ApprovalThresholdRepository(BaseRepository[ApprovalThreshold]):
    """Repository for ApprovalThreshold entities."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(ApprovalThreshold, session)
    
    async def get_thresholds_for_workspace(
        self, 
        workspace_id: UUID,
        active_only: bool = True
    ) -> List[ApprovalThreshold]:
        """
        Get all approval thresholds for a workspace, ordered by approval level.
        
        Args:
            workspace_id: Workspace UUID
            active_only: Only return active thresholds
            
        Returns:
            List of approval thresholds ordered by approval_level
        """
        query = select(ApprovalThreshold).where(
            ApprovalThreshold.workspace_id == workspace_id
        )
        
        if active_only:
            query = query.where(ApprovalThreshold.is_active == True)
        
        query = query.order_by(ApprovalThreshold.approval_level)
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def get_threshold_for_amount(
        self,
        workspace_id: UUID,
        amount: Decimal
    ) -> Optional[ApprovalThreshold]:
        """
        Get the appropriate approval threshold for a specific amount.
        
        Args:
            workspace_id: Workspace UUID
            amount: Proposal amount to check
            
        Returns:
            ApprovalThreshold that applies to this amount, or None
        """
        query = select(ApprovalThreshold).where(
            and_(
                ApprovalThreshold.workspace_id == workspace_id,
                ApprovalThreshold.is_active == True,
                ApprovalThreshold.min_amount <= amount,
                or_(
                    ApprovalThreshold.max_amount.is_(None),  # No upper limit
                    ApprovalThreshold.max_amount >= amount
                )
            )
        ).order_by(ApprovalThreshold.approval_level)
        
        result = await self.session.execute(query)
        return result.scalars().first()
    
    async def get_thresholds_for_amount_range(
        self,
        workspace_id: UUID,
        amount: Decimal
    ) -> List[ApprovalThreshold]:
        """
        Get all approval thresholds that apply to or are triggered by this amount.
        
        This is useful for building approval chains where multiple levels might apply.
        
        Args:
            workspace_id: Workspace UUID
            amount: Proposal amount
            
        Returns:
            List of thresholds ordered by approval_level
        """
        query = select(ApprovalThreshold).where(
            and_(
                ApprovalThreshold.workspace_id == workspace_id,
                ApprovalThreshold.is_active == True,
                ApprovalThreshold.min_amount <= amount
            )
        ).order_by(ApprovalThreshold.approval_level)
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def check_auto_approval(
        self,
        workspace_id: UUID,
        amount: Decimal,
        is_budgeted: bool = False
    ) -> Optional[ApprovalThreshold]:
        """
        Check if a proposal should be auto-approved based on thresholds.
        
        Args:
            workspace_id: Workspace UUID
            amount: Proposal amount
            is_budgeted: Whether proposal is budgeted in AOP
            
        Returns:
            ApprovalThreshold that allows auto-approval, or None
        """
        query = select(ApprovalThreshold).where(
            and_(
                ApprovalThreshold.workspace_id == workspace_id,
                ApprovalThreshold.is_active == True,
                or_(
                    # Auto-approve if below threshold
                    and_(
                        ApprovalThreshold.auto_approve_below.is_not(None),
                        ApprovalThreshold.auto_approve_below > amount
                    ),
                    # Skip if budgeted
                    and_(
                        ApprovalThreshold.skip_if_budgeted == True,
                        is_budgeted == True
                    )
                )
            )
        ).order_by(ApprovalThreshold.approval_level)
        
        result = await self.session.execute(query)
        return result.scalars().first()
    
    async def create_default_thresholds(self, workspace_id: UUID) -> List[ApprovalThreshold]:
        """
        Create default approval thresholds for a new workspace.
        
        Args:
            workspace_id: Workspace UUID
            
        Returns:
            List of created approval thresholds
        """
        default_thresholds = [
            {
                'workspace_id': workspace_id,
                'min_amount': Decimal('0.00'),
                'max_amount': Decimal('10000.00'),
                'approval_role': 'manager',
                'approval_level': 1,
                'approval_title': 'Manager Approval',
                'sla_hours': 24,
                'auto_approve_below': Decimal('1000.00'),
                'can_delegate': True,
                'skip_if_budgeted': True
            },
            {
                'workspace_id': workspace_id,
                'min_amount': Decimal('10000.01'),
                'max_amount': Decimal('50000.00'),
                'approval_role': 'director',
                'approval_level': 2,
                'approval_title': 'Director Approval',
                'sla_hours': 48,
                'can_delegate': True,
                'skip_if_budgeted': False
            },
            {
                'workspace_id': workspace_id,
                'min_amount': Decimal('50000.01'),
                'max_amount': Decimal('100000.00'),
                'approval_role': 'vp',
                'approval_level': 3,
                'approval_title': 'VP Approval',
                'sla_hours': 72,
                'can_delegate': False,
                'skip_if_budgeted': False
            },
            {
                'workspace_id': workspace_id,
                'min_amount': Decimal('100000.01'),
                'max_amount': Decimal('500000.00'),
                'approval_role': 'cfo',
                'approval_level': 4,
                'approval_title': 'CFO Approval',
                'sla_hours': 96,
                'can_delegate': False,
                'skip_if_budgeted': False
            },
            {
                'workspace_id': workspace_id,
                'min_amount': Decimal('500000.01'),
                'max_amount': None,  # No upper limit
                'approval_role': 'board',
                'approval_level': 5,
                'approval_title': 'Board Approval',
                'sla_hours': 168,  # 1 week
                'can_delegate': False,
                'skip_if_budgeted': False
            }
        ]
        
        created_thresholds = []
        for threshold_data in default_thresholds:
            threshold = ApprovalThreshold(**threshold_data)
            self.session.add(threshold)
            created_thresholds.append(threshold)
        
        await self.session.flush()
        return created_thresholds
    
    async def get_by_workspace_and_role(
        self,
        workspace_id: UUID,
        approval_role: str
    ) -> Optional[ApprovalThreshold]:
        """
        Get threshold by workspace and approval role.
        
        Args:
            workspace_id: Workspace UUID
            approval_role: Role (manager, director, etc.)
            
        Returns:
            ApprovalThreshold for the role, or None
        """
        query = select(ApprovalThreshold).where(
            and_(
                ApprovalThreshold.workspace_id == workspace_id,
                ApprovalThreshold.approval_role == approval_role.lower(),
                ApprovalThreshold.is_active == True
            )
        )
        
        result = await self.session.execute(query)
        return result.scalars().first()