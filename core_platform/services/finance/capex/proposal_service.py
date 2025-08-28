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
        await session.flush()  # Flush to get id and created_at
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
        from sqlalchemy.orm import selectinload, joinedload
        
        stmt = select(CapExProposal).where(
            CapExProposal.account_id == account_id
        )
        
        if status:
            stmt = stmt.where(CapExProposal.status == status)
        
        if category:
            stmt = stmt.where(CapExProposal.category == category)
            
        if created_by:
            stmt = stmt.where(CapExProposal.created_by == created_by)
        
        # Eager load relationships for approval details
        stmt = stmt.options(
            joinedload(CapExProposal.department),
            joinedload(CapExProposal.aop_project),
            selectinload(CapExProposal.attachments)
        )
        
        stmt = stmt.order_by(CapExProposal.created_at.desc())
        stmt = stmt.offset(offset).limit(limit)
        
        result = await self.session.execute(stmt)
        return result.scalars().unique().all()  # Use unique() due to joinedload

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
        logger.info("="*80)
        logger.info(f"[UPDATE_PROPOSAL] Starting update for proposal {proposal_id}")
        logger.info(f"Updated by: {updated_by}")
        logger.info(f"Updates requested: {list(updates.keys())}")
        logger.info("-"*40)
        
        # Log each update field
        for key, value in updates.items():
            if key == 'workflow_state':
                logger.info(f"  {key}: {value if value else '{}'}")
            else:
                logger.info(f"  {key}: {value}")
        logger.info("-"*40)
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            logger.error(f"[ERROR] Proposal {proposal_id} not found in database")
            return None
        
        logger.info(f"[CURRENT STATE] Found proposal:")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - locked_at: {proposal.locked_at if hasattr(proposal, 'locked_at') else 'N/A'}")
        logger.info(f"  - locked_by: {proposal.locked_by if hasattr(proposal, 'locked_by') else 'N/A'}")
        logger.info(f"  - lock_reason: {proposal.lock_reason if hasattr(proposal, 'lock_reason') else 'N/A'}")
        
        # Check if this is a system update (includes is_locked, status, workflow fields)
        system_fields = {'is_locked', 'locked_at', 'locked_by', 'lock_reason',  # Lock fields
                        'status', 'workflow_definition_id', 'workflow_run_id', 
                        'workflow_state', 'submitted_by', 'submitted_at', 'approved_by', 
                        'approved_at', 'rejection_reason', 'notes_for_approval'}
        is_system_update = any(field in updates for field in system_fields)
        logger.info(f"[VALIDATION] Is system update: {is_system_update}")
        
        if is_system_update:
            logger.info(f"  System fields being updated: {[f for f in updates.keys() if f in system_fields]}")
        
        # If proposal is locked and this isn't a system update, reject the change
        if proposal.is_locked and not is_system_update:
            logger.warning(f"[LOCKED] Attempt to update locked proposal {proposal_id}")
            logger.warning(f"  Requested non-system updates: {[k for k in updates.keys() if k not in system_fields]}")
            raise ValueError(f"Proposal is locked and cannot be modified")
        
        # Only allow non-system updates if proposal is in draft or returned status
        if not is_system_update and proposal.status not in ["draft", "returned"]:
            logger.warning(f"[STATUS CHECK] Cannot update proposal in {proposal.status} status")
            raise ValueError(f"Cannot update proposal in {proposal.status} status")
        
        # Update fields
        logger.info("[UPDATING FIELDS]")
        for key, value in updates.items():
            if hasattr(proposal, key) and value is not None:
                old_value = getattr(proposal, key)
                setattr(proposal, key, value)
                new_value = getattr(proposal, key)
                
                # Log the change
                if key == 'workflow_state':
                    logger.info(f"  {key}: Updated")
                elif old_value != new_value:
                    logger.info(f"  {key}: {old_value} -> {new_value}")
                else:
                    logger.info(f"  {key}: No change ({new_value})")
        
        proposal.updated_by = updated_by
        logger.info(f"  updated_by: {updated_by}")
        
        # Log the final state before flush
        logger.info("[FINAL STATE BEFORE FLUSH]")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - workflow_run_id: {proposal.workflow_run_id}")
        
        # Force flush to ensure changes are persisted
        logger.info("[DATABASE] Flushing changes to database...")
        await session.flush()
        
        # Verify the changes after flush
        logger.info("[VERIFICATION AFTER FLUSH]")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - workflow_run_id: {proposal.workflow_run_id}")
        
        logger.info(f"[SUCCESS] Proposal {proposal_id} updated successfully")
        logger.info("="*80)
        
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