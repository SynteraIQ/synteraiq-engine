"""
CapEx Proposal Repository

Data access layer for CapEx proposals with multi-currency support.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal
from datetime import datetime

from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.finance import (
    CapExProposal, ProposalCategory, ProposalStatus
)


class CapExProposalRepository:
    """
    Repository for CapEx proposal data operations.
    
    Handles CRUD operations and complex queries for CapEx proposals.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, proposal: CapExProposal) -> CapExProposal:
        """
        Create a new CapEx proposal.
        
        Args:
            proposal: CapExProposal entity to save
            
        Returns:
            Created CapExProposal with ID
        """
        self.session.add(proposal)
        await self.session.commit()
        await self.session.refresh(proposal)
        return proposal
    
    async def find_by_id(
        self,
        proposal_id: UUID,
        account_id: Optional[UUID] = None
    ) -> Optional[CapExProposal]:
        """
        Find proposal by ID with optional account filter.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Optional account UUID for security filtering
            
        Returns:
            CapExProposal if found, None otherwise
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.id == proposal_id,
                CapExProposal.deleted_at.is_(None)
            )
        ).options(
            selectinload(CapExProposal.aop_project),
            selectinload(CapExProposal.department),
            selectinload(CapExProposal.submitter),
            selectinload(CapExProposal.approver),
            selectinload(CapExProposal.attachment_records)
        )
        
        if account_id:
            stmt = stmt.where(CapExProposal.account_id == account_id)
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def update(
        self,
        proposal_id: UUID,
        update_data: Dict[str, Any]
    ) -> bool:
        """
        Update a CapEx proposal.
        
        Args:
            proposal_id: Proposal UUID
            update_data: Dictionary of fields to update
            
        Returns:
            True if updated, False if not found
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.id == proposal_id,
                CapExProposal.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            return False
        
        for key, value in update_data.items():
            if hasattr(proposal, key):
                setattr(proposal, key, value)
        
        await self.session.commit()
        return True
    
    async def delete(self, proposal_id: UUID) -> bool:
        """
        Soft delete a CapEx proposal.
        
        Args:
            proposal_id: Proposal UUID
            
        Returns:
            True if deleted, False if not found
        """
        from datetime import datetime
        
        return await self.update(
            proposal_id, 
            {'deleted_at': datetime.utcnow()}
        )
    
    async def find_by_proposal_no(
        self,
        proposal_no: str,
        account_id: UUID
    ) -> Optional[CapExProposal]:
        """
        Find proposal by proposal number within an account.
        
        Args:
            proposal_no: Proposal number
            account_id: Account UUID
            
        Returns:
            CapExProposal if found, None otherwise
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.proposal_no == proposal_no,
                CapExProposal.account_id == account_id,
                CapExProposal.deleted_at.is_(None)
            )
        ).options(
            selectinload(CapExProposal.aop_project),
            selectinload(CapExProposal.department),
            selectinload(CapExProposal.submitter),
            selectinload(CapExProposal.approver),
            selectinload(CapExProposal.attachment_records)
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_by_account(
        self,
        account_id: UUID,
        status: Optional[ProposalStatus] = None,
        category: Optional[ProposalCategory] = None,
        department_id: Optional[UUID] = None,
        aop_project_id: Optional[UUID] = None,
        submitted_by: Optional[UUID] = None,
        min_budget: Optional[Decimal] = None,
        max_budget: Optional[Decimal] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[CapExProposal]:
        """
        List proposals for an account with optional filters.
        
        Args:
            account_id: Account UUID
            status: Optional status filter
            category: Optional category filter
            department_id: Optional department filter
            aop_project_id: Optional AOP project filter
            submitted_by: Optional submitter filter
            min_budget: Minimum budget in base currency
            max_budget: Maximum budget in base currency
            from_date: From submission date
            to_date: To submission date
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of CapExProposal entities
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.deleted_at.is_(None)
            )
        )
        
        # Apply filters
        if status:
            stmt = stmt.where(CapExProposal.status == status)
        
        if category:
            stmt = stmt.where(CapExProposal.category == category)
        
        if department_id:
            stmt = stmt.where(CapExProposal.department_id == department_id)
        
        if aop_project_id:
            stmt = stmt.where(CapExProposal.aop_project_id == aop_project_id)
        
        if submitted_by:
            stmt = stmt.where(CapExProposal.submitted_by == submitted_by)
        
        if min_budget is not None:
            stmt = stmt.where(CapExProposal.budget_requested_in_base >= min_budget)
        
        if max_budget is not None:
            stmt = stmt.where(CapExProposal.budget_requested_in_base <= max_budget)
        
        if from_date:
            stmt = stmt.where(CapExProposal.submitted_at >= from_date)
        
        if to_date:
            stmt = stmt.where(CapExProposal.submitted_at <= to_date)
        
        # Order by submission date desc
        stmt = stmt.order_by(CapExProposal.submitted_at.desc())
        
        # Apply pagination
        stmt = stmt.limit(limit).offset(offset)
        
        # Include relationships
        stmt = stmt.options(
            selectinload(CapExProposal.aop_project),
            selectinload(CapExProposal.department),
            selectinload(CapExProposal.submitter),
            selectinload(CapExProposal.approver),
            selectinload(CapExProposal.attachment_records)
        )
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def count_by_account(
        self,
        account_id: UUID,
        status: Optional[ProposalStatus] = None,
        category: Optional[ProposalCategory] = None
    ) -> int:
        """
        Count proposals for an account with optional filters.
        
        Args:
            account_id: Account UUID
            status: Optional status filter
            category: Optional category filter
            
        Returns:
            Count of proposals
        """
        stmt = select(func.count(CapExProposal.id)).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.deleted_at.is_(None)
            )
        )
        
        if status:
            stmt = stmt.where(CapExProposal.status == status)
        
        if category:
            stmt = stmt.where(CapExProposal.category == category)
        
        result = await self.session.execute(stmt)
        return result.scalar() or 0
    
    async def get_total_budget_by_status(
        self,
        account_id: UUID,
        status: ProposalStatus
    ) -> Decimal:
        """
        Get total budget for proposals with specific status.
        Uses budget_requested_in_base for multi-currency consistency.
        
        Args:
            account_id: Account UUID
            status: Proposal status
            
        Returns:
            Total budget in base currency
        """
        stmt = select(
            func.sum(CapExProposal.budget_requested_in_base)
        ).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.status == status,
                CapExProposal.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        return result.scalar() or Decimal("0")
    
    async def get_proposals_by_aop_project(
        self,
        aop_project_id: UUID,
        account_id: UUID
    ) -> List[CapExProposal]:
        """
        Get all proposals linked to a specific AOP project.
        
        Args:
            aop_project_id: AOP project UUID
            account_id: Account UUID for security
            
        Returns:
            List of CapExProposal entities
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.aop_project_id == aop_project_id,
                CapExProposal.account_id == account_id,
                CapExProposal.deleted_at.is_(None)
            )
        ).options(
            selectinload(CapExProposal.submitter),
            selectinload(CapExProposal.approver)
        )
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_pending_approvals(
        self,
        account_id: UUID,
        approver_id: Optional[UUID] = None
    ) -> List[CapExProposal]:
        """
        Get proposals pending approval.
        
        Args:
            account_id: Account UUID
            approver_id: Optional approver filter
            
        Returns:
            List of proposals pending approval
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.account_id == account_id,
                CapExProposal.status == ProposalStatus.PENDING_APPROVAL,
                CapExProposal.deleted_at.is_(None)
            )
        ).options(
            selectinload(CapExProposal.aop_project),
            selectinload(CapExProposal.department),
            selectinload(CapExProposal.submitter)
        )
        
        # TODO: Add approver filter based on workflow rules
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_statistics(
        self,
        account_id: UUID,
        department_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Get statistics for proposals in an account.
        
        Args:
            account_id: Account UUID
            department_id: Optional department filter
            
        Returns:
            Dictionary with statistics
        """
        base_condition = and_(
            CapExProposal.account_id == account_id,
            CapExProposal.deleted_at.is_(None)
        )
        
        if department_id:
            base_condition = and_(
                base_condition,
                CapExProposal.department_id == department_id
            )
        
        # Count by status
        status_stmt = select(
            CapExProposal.status,
            func.count(CapExProposal.id),
            func.sum(CapExProposal.budget_requested_in_base)
        ).where(base_condition).group_by(CapExProposal.status)
        
        status_result = await self.session.execute(status_stmt)
        
        by_status = {}
        total_budget_by_status = {}
        for status, count, budget in status_result:
            by_status[status.value] = count
            total_budget_by_status[status.value] = float(budget or 0)
        
        # Count by category
        category_stmt = select(
            CapExProposal.category,
            func.count(CapExProposal.id),
            func.sum(CapExProposal.budget_requested_in_base)
        ).where(base_condition).group_by(CapExProposal.category)
        
        category_result = await self.session.execute(category_stmt)
        
        by_category = {}
        total_budget_by_category = {}
        for category, count, budget in category_result:
            by_category[category.value] = count
            total_budget_by_category[category.value] = float(budget or 0)
        
        # Total budget
        total_stmt = select(
            func.count(CapExProposal.id),
            func.sum(CapExProposal.budget_requested_in_base)
        ).where(base_condition)
        
        total_result = await self.session.execute(total_stmt)
        total_count, total_budget = total_result.one()
        
        return {
            'total_proposals': total_count or 0,
            'total_budget_requested': float(total_budget or 0),
            'by_status': by_status,
            'total_budget_by_status': total_budget_by_status,
            'by_category': by_category,
            'total_budget_by_category': total_budget_by_category
        }
    
    async def generate_proposal_no(
        self,
        account_id: UUID,
        prefix: str = "CPX"
    ) -> str:
        """
        Generate a unique proposal number for the account.
        
        Args:
            account_id: Account UUID
            prefix: Prefix for proposal number
            
        Returns:
            Unique proposal number
        """
        from datetime import datetime
        import random
        import string
        
        max_attempts = 10
        for _ in range(max_attempts):
            year = datetime.now().year
            month = datetime.now().month
            random_suffix = ''.join(
                random.choices(string.ascii_uppercase + string.digits, k=5)
            )
            
            proposal_no = f"{prefix}-{year:04d}-{month:02d}-{random_suffix}"
            
            # Check if exists
            existing = await self.find_by_proposal_no(proposal_no, account_id)
            if not existing:
                return proposal_no
        
        raise ValueError("Could not generate unique proposal number after 10 attempts")