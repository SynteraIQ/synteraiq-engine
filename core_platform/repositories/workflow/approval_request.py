"""
Repository layer for Approval Request operations.

Handles approval request CRUD operations, queries for pending approvals,
and approval decision tracking.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.workflow import ApprovalRequest
from core_platform.repositories.base_repository import BaseRepository


class ApprovalRequestRepository(BaseRepository[ApprovalRequest]):
    """Repository for approval request operations."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(ApprovalRequest, session)
    
    async def create_approval_request(
        self,
        workflow_run_id: UUID,
        step_id: str,
        title: str,
        assigned_to: List[str],
        account_id: str,
        workspace_id: str,
        sequence_number: int = 1,
        description: Optional[str] = None,
        priority: str = "normal",
        timeout_at: Optional[datetime] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[UUID] = None,
        submitter_id: Optional[UUID] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ApprovalRequest:
        """
        Create a new approval request.
        
        Args:
            workflow_run_id: ID of the workflow run
            step_id: ID of the step requiring approval
            title: Title of the approval request
            assigned_to: List of user IDs or role slugs
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID
            sequence_number: Sequence number in approval chain (1, 2, 3, ...)
            description: Optional detailed description
            priority: Priority level (low, normal, high, critical)
            timeout_at: When the approval times out
            entity_type: Type of entity being approved
            entity_id: ID of entity being approved
            submitter_id: ID of user who submitted/initiated the workflow
            metadata: Additional metadata
            
        Returns:
            Created ApprovalRequest
        """
        approval_request = ApprovalRequest(
            workflow_run_id=workflow_run_id,
            step_id=step_id,
            sequence_number=sequence_number,
            title=title,
            description=description,
            assigned_to=assigned_to,
            status="pending",
            priority=priority,
            timeout_at=timeout_at,
            entity_type=entity_type,
            entity_id=entity_id,
            submitter_id=submitter_id,
            additional_metadata=metadata or {},
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        self.session.add(approval_request)
        await self.session.flush()
        await self.session.refresh(approval_request)
        
        return approval_request
    
    async def get_by_workflow_run_and_step(
        self,
        workflow_run_id: UUID,
        step_id: str
    ) -> Optional[ApprovalRequest]:
        """
        Get approval request by workflow run and step ID.
        
        Args:
            workflow_run_id: ID of the workflow run
            step_id: ID of the step
            
        Returns:
            ApprovalRequest if found, None otherwise
        """
        query = select(ApprovalRequest).where(
            and_(
                ApprovalRequest.workflow_run_id == workflow_run_id,
                ApprovalRequest.step_id == step_id
            )
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def get_pending_for_user(
        self,
        user_id: UUID,
        workspace_id: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[ApprovalRequest]:
        """
        Get pending approval requests assigned to a user.
        
        Args:
            user_id: ID of the user
            workspace_id: Workspace ID
            limit: Maximum number of results
            offset: Offset for pagination
            
        Returns:
            List of pending approval requests
        """
        user_id_str = str(user_id)
        
        query = (
            select(ApprovalRequest)
            .where(
                and_(
                    ApprovalRequest.workspace_id == workspace_id,
                    ApprovalRequest.status == "pending",
                    ApprovalRequest.assigned_to.contains([user_id_str])
                )
            )
            .options(selectinload(ApprovalRequest.workflow_run))
            .order_by(ApprovalRequest.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def get_pending_for_workflow_run(
        self,
        workflow_run_id: UUID
    ) -> List[ApprovalRequest]:
        """
        Get all pending approval requests for a workflow run.
        
        Args:
            workflow_run_id: ID of the workflow run
            
        Returns:
            List of pending approval requests
        """
        query = (
            select(ApprovalRequest)
            .where(
                and_(
                    ApprovalRequest.workflow_run_id == workflow_run_id,
                    ApprovalRequest.status == "pending"
                )
            )
            .order_by(ApprovalRequest.created_at.asc())
        )
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def update_decision(
        self,
        approval_request_id: UUID,
        decision: str,
        decided_by: UUID,
        comment: Optional[str] = None
    ) -> ApprovalRequest:
        """
        Update approval request with decision (IDEMPOTENT).
        
        Returns existing record if already decided.
        Only allows transition from 'pending' to 'approved'/'rejected'.
        
        Args:
            approval_request_id: ID of the approval request
            decision: Decision (approved or rejected)
            decided_by: User ID making the decision
            comment: Optional comment
            
        Returns:
            Updated ApprovalRequest (or existing if already decided)
        """
        approval_request = await self.get_by_id(approval_request_id)
        if not approval_request:
            raise ValueError(f"Approval request {approval_request_id} not found")
        
        # IDEMPOTENCY: Check if already decided
        if approval_request.status in ['approved', 'rejected']:
            # Already decided - return existing record without modification
            return approval_request
        
        # Valid transition: pending → approved/rejected
        approval_request.status = decision
        approval_request.decision = decision
        approval_request.decided_by = decided_by
        approval_request.decided_at = datetime.utcnow()
        approval_request.comment = comment
        
        await self.session.flush()
        await self.session.refresh(approval_request)
        
        return approval_request
    
    async def mark_as_timeout(
        self,
        approval_request_id: UUID
    ) -> ApprovalRequest:
        """
        Mark an approval request as timed out.
        
        Args:
            approval_request_id: ID of the approval request
            
        Returns:
            Updated ApprovalRequest
        """
        approval_request = await self.get_by_id(approval_request_id)
        if not approval_request:
            raise ValueError(f"Approval request {approval_request_id} not found")
        
        approval_request.status = "timeout"
        approval_request.decided_at = datetime.utcnow()
        
        await self.session.flush()
        await self.session.refresh(approval_request)
        
        return approval_request
    
    async def get_timed_out_requests(
        self,
        workspace_id: str,
        limit: int = 100
    ) -> List[ApprovalRequest]:
        """
        Get approval requests that have timed out.
        
        Args:
            workspace_id: Workspace ID
            limit: Maximum number of results
            
        Returns:
            List of timed out approval requests
        """
        now = datetime.utcnow()
        
        query = (
            select(ApprovalRequest)
            .where(
                and_(
                    ApprovalRequest.workspace_id == workspace_id,
                    ApprovalRequest.status == "pending",
                    ApprovalRequest.timeout_at.isnot(None),
                    ApprovalRequest.timeout_at <= now
                )
            )
            .limit(limit)
        )
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def count_pending_for_user(
        self,
        user_id: UUID,
        workspace_id: str
    ) -> int:
        """
        Count pending approval requests for a user.
        
        Args:
            user_id: ID of the user
            workspace_id: Workspace ID
            
        Returns:
            Number of pending approval requests
        """
        user_id_str = str(user_id)
        
        query = select(ApprovalRequest).where(
            and_(
                ApprovalRequest.workspace_id == workspace_id,
                ApprovalRequest.status == "pending",
                ApprovalRequest.assigned_to.contains([user_id_str])
            )
        )
        
        result = await self.session.execute(query)
        return len(list(result.scalars().all()))
    
    async def get_pending_by_step(
        self,
        workflow_run_id: UUID,
        step_id: str
    ) -> Optional[ApprovalRequest]:
        """
        Get pending approval request for a specific step.
        
        Args:
            workflow_run_id: ID of the workflow run
            step_id: ID of the step
            
        Returns:
            Pending ApprovalRequest if found, None otherwise
        """
        query = select(ApprovalRequest).where(
            and_(
                ApprovalRequest.workflow_run_id == workflow_run_id,
                ApprovalRequest.step_id == step_id,
                ApprovalRequest.status == "pending"
            )
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def get_approval_chain(
        self,
        workflow_run_id: UUID
    ) -> List[ApprovalRequest]:
        """
        Get all approval requests for a workflow in sequence order.
        
        Args:
            workflow_run_id: ID of the workflow run
            
        Returns:
            List of ApprovalRequests ordered by sequence_number
        """
        query = (
            select(ApprovalRequest)
            .where(ApprovalRequest.workflow_run_id == workflow_run_id)
            .order_by(ApprovalRequest.sequence_number.asc())
        )
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def mark_as_decided(
        self,
        approval_request_id: UUID,
        decision: str,
        decided_by: UUID,
        decided_at: datetime,
        comment: Optional[str] = None
    ) -> ApprovalRequest:
        """
        Mark approval request as decided.
        
        This is the ONLY update operation - to close the request.
        
        Args:
            approval_request_id: ID of the approval request
            decision: Decision (approved or rejected)
            decided_by: User ID making the decision
            decided_at: When the decision was made
            comment: Optional comment
            
        Returns:
            Updated ApprovalRequest
        """
        approval_request = await self.get_by_id(approval_request_id)
        if not approval_request:
            raise ValueError(f"Approval request {approval_request_id} not found")
        
        approval_request.status = decision
        approval_request.decision = decision
        approval_request.decided_by = decided_by
        approval_request.decided_at = decided_at
        approval_request.comment = comment
        approval_request.updated_at = datetime.utcnow()
        
        await self.session.flush()
        await self.session.refresh(approval_request)
        
        return approval_request
    
    async def get_submitted_by_user(
        self,
        user_id: UUID,
        workspace_id: str,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[ApprovalRequest]:
        """
        Get approval requests submitted by a user.
        
        Args:
            user_id: ID of the submitter
            workspace_id: Workspace ID
            status: Optional filter by status (pending, approved, rejected)
            limit: Maximum number of results
            offset: Offset for pagination
            
        Returns:
            List of approval requests submitted by the user
        """
        conditions = [
            ApprovalRequest.workspace_id == workspace_id,
            ApprovalRequest.submitter_id == user_id
        ]
        
        if status:
            conditions.append(ApprovalRequest.status == status)
        
        query = (
            select(ApprovalRequest)
            .where(and_(*conditions))
            .options(selectinload(ApprovalRequest.workflow_run))
            .order_by(ApprovalRequest.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def count_submitted_by_user(
        self,
        user_id: UUID,
        workspace_id: str,
        status: Optional[str] = None
    ) -> int:
        """
        Count approval requests submitted by a user.
        
        Args:
            user_id: ID of the submitter
            workspace_id: Workspace ID
            status: Optional filter by status
            
        Returns:
            Count of approval requests
        """
        conditions = [
            ApprovalRequest.workspace_id == workspace_id,
            ApprovalRequest.submitter_id == user_id
        ]
        
        if status:
            conditions.append(ApprovalRequest.status == status)
        
        query = select(ApprovalRequest).where(and_(*conditions))
        
        result = await self.session.execute(query)
        return len(list(result.scalars().all()))

