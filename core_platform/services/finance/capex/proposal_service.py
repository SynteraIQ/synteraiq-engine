"""
CapEx Proposal Service

Service for managing Capital Expenditure proposals.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_

from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.services.base_service import BaseService
from core_platform.utils.transaction import transactional


class CapExProposalService(BaseService):
    """
    Service for managing CapEx proposals.
    
    Handles creation, updates, approvals, and workflow integration
    for Capital Expenditure proposals.
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
    
    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "CapExProposalService"
    
    @transactional()
    async def create_proposal(
        self,
        session: AsyncSession,
        name: str,  # Entity field is 'name' not 'title'
        description: str,
        requested_amount: Decimal,
        category: str,
        priority: str,
        justification: str,
        workspace_id: UUID,
        created_by: UUID,
        aop_project_id: Optional[UUID] = None,
        **additional_data
    ) -> CapExProposal:
        """Create a new CapEx proposal"""
        
        # Generate proposal number if not provided
        import datetime
        proposal_no = additional_data.get('proposal_no')
        if not proposal_no:
            # Simple generation: CPX-YYYY-MM-XXXX
            now = datetime.datetime.now()
            proposal_no = f"CPX-{now.year}-{now.month:02d}-{now.microsecond % 10000:04d}"
        
        # Filter out fields that don't exist in the entity
        filtered_additional = {k: v for k, v in additional_data.items() 
                             if k not in ['proposal_no', 'expected_completion_date']}
        
        # Get account_id from workspace
        from sqlalchemy import select
        from core_platform.entities.core.workspace import Workspace
        
        stmt = select(Workspace.account_id).where(Workspace.id == workspace_id)
        result = await session.execute(stmt)
        account_id = result.scalar_one()
        
        proposal = CapExProposal(
            name=name,  # Correct field name
            description=description,
            amount=requested_amount,  # Entity field is 'amount'
            category=category,
            priority=priority,
            justification=justification,
            account_id=account_id,  # Add account_id
            workspace_id=workspace_id,
            aop_project_id=aop_project_id,
            status="draft",
            proposal_no=proposal_no,
            fiscal_year=datetime.datetime.now().year,  # Current year for MVP
            created_by=created_by,
            **filtered_additional
        )
        
        session.add(proposal)
        return proposal
    
    async def get_proposal(
        self,
        proposal_id: UUID,
        workspace_id: Optional[UUID] = None,
        session: Optional[AsyncSession] = None
    ) -> Optional[CapExProposal]:
        """Get a CapEx proposal by ID"""
        
        # Use provided session or fall back to instance session
        db_session = session if session else self.session
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        
        if workspace_id:
            stmt = stmt.where(CapExProposal.workspace_id == workspace_id)
        
        result = await db_session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_proposals_by_account(
        self,
        account_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        created_by: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[CapExProposal]:
        """List CapEx proposals by account with filters (for approvals across all workspaces)"""
        
        stmt = select(CapExProposal).where(
            CapExProposal.account_id == account_id
        )
        
        if status:
            stmt = stmt.where(CapExProposal.status == status)
        
        if category:
            stmt = stmt.where(CapExProposal.category == category)
            
        if created_by:
            stmt = stmt.where(CapExProposal.created_by == created_by)
        
        stmt = stmt.order_by(CapExProposal.created_at.desc())
        stmt = stmt.offset(offset).limit(limit)
        
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def list_proposals(
        self,
        workspace_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        created_by: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[CapExProposal]:
        """List CapEx proposals with filters"""
        
        stmt = select(CapExProposal).where(
            CapExProposal.workspace_id == workspace_id
        )
        
        if status:
            stmt = stmt.where(CapExProposal.status == status)
        if category:
            stmt = stmt.where(CapExProposal.category == category)
        if created_by:
            stmt = stmt.where(CapExProposal.created_by == created_by)
        
        stmt = stmt.limit(limit).offset(offset).order_by(CapExProposal.created_at.desc())
        
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    @transactional()
    async def update_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        updated_by: UUID,
        **updates
    ) -> Optional[CapExProposal]:
        """Update a CapEx proposal"""
        
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"Updating proposal {proposal_id} with updates: {updates}")
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            logger.error(f"Proposal {proposal_id} not found")
            return None
        
        logger.info(f"Current proposal status: {proposal.status}")
        logger.info(f"Proposal is_locked: {proposal.is_locked}")
        
        # Check if this is a system update (includes is_locked, status, workflow fields)
        system_fields = {'is_locked', 'status', 'workflow_definition_id', 'workflow_run_id', 
                        'workflow_state', 'submitted_by', 'submitted_at', 'approved_by', 
                        'approved_at', 'rejection_reason'}
        is_system_update = any(field in updates for field in system_fields)
        
        # If proposal is locked and this isn't a system update, reject the change
        if proposal.is_locked and not is_system_update:
            logger.warning(f"Attempt to update locked proposal {proposal_id}")
            raise ValueError(f"Proposal is locked and cannot be modified")
        
        # Only allow non-system updates if proposal is in draft or returned status
        if not is_system_update and proposal.status not in ["draft", "returned"]:
            raise ValueError(f"Cannot update proposal in {proposal.status} status")
        
        # Update fields
        for key, value in updates.items():
            if hasattr(proposal, key) and value is not None:
                logger.info(f"Setting {key} = {value}")
                setattr(proposal, key, value)
        
        proposal.updated_by = updated_by
        
        # Force flush to ensure changes are persisted
        await session.flush()
        logger.info(f"Proposal {proposal_id} updated successfully, new status: {proposal.status}")
        
        return proposal
    
    @transactional()
    async def submit_for_approval(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        submitted_by: UUID
    ) -> Optional[CapExProposal]:
        """Submit a proposal for approval workflow"""
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            return None
        
        if proposal.status != "draft":
            raise ValueError(f"Can only submit draft proposals. Current status: {proposal.status}")
        
        # Validate required fields
        if not all([proposal.title, proposal.description, proposal.requested_amount]):
            raise ValueError("Missing required fields for submission")
        
        proposal.status = "submitted"
        proposal.submitted_at = None  # Will be set by database trigger
        proposal.updated_by = submitted_by
        
        return proposal
    
    @transactional()
    async def approve_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        approved_amount: Optional[Decimal],
        comments: Optional[str],
        approved_by: UUID
    ) -> Optional[CapExProposal]:
        """Approve a CapEx proposal"""
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            return None
        
        if proposal.status not in ["submitted", "under_review"]:
            raise ValueError(f"Cannot approve proposal in {proposal.status} status")
        
        proposal.status = "approved"
        proposal.approved_amount = approved_amount or proposal.requested_amount
        proposal.approval_comments = comments
        proposal.approved_at = None  # Will be set by database trigger
        proposal.updated_by = approved_by
        
        return proposal
    
    @transactional()
    async def reject_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        rejection_reason: str,
        rejected_by: UUID
    ) -> Optional[CapExProposal]:
        """Reject a CapEx proposal"""
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            return None
        
        if proposal.status not in ["submitted", "under_review"]:
            raise ValueError(f"Cannot reject proposal in {proposal.status} status")
        
        proposal.status = "rejected"
        proposal.rejection_reason = rejection_reason
        proposal.rejected_at = None  # Will be set by database trigger
        proposal.updated_by = rejected_by
        
        return proposal