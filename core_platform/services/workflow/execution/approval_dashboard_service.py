"""
Approval Dashboard Service

Provides approval data for user dashboards:
- Pending approvals assigned to user
- Submitted approvals with workflow chain status
- Summary counts for dashboard badges
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.workflow import ApprovalRequestRepository
from core_platform.repositories.core import UserRepository
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ApprovalDashboardService:
    """
    Service for approval dashboard data.
    
    Provides:
    - Pending approvals (actionable items for user)
    - Submitted approvals (status of user's submissions)
    - Summary counts (for badges)
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.approval_repo = ApprovalRequestRepository(session)
        self.user_repo = UserRepository(session)
    
    async def get_my_pending_approvals(
        self,
        user_id: UUID,
        workspace_id: str,
        page: int = 1,
        page_size: int = 20,
        entity_type: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get approvals pending for the current user.
        
        Returns basic fields:
        - title, status, entity_type, requested_date, requester_name, priority, timeout_at
        
        Args:
            user_id: Current user ID
            workspace_id: Workspace context
            page: Page number (1-indexed)
            page_size: Items per page
            entity_type: Optional filter by entity type
            
        Returns:
            ServiceResult with list of pending approvals and pagination metadata
        """
        try:
            offset = (page - 1) * page_size
            
            # Get pending approvals for user
            approvals = await self.approval_repo.get_pending_for_user(
                user_id=user_id,
                workspace_id=workspace_id,
                limit=page_size,
                offset=offset
            )
            
            # Filter by entity type if specified
            if entity_type:
                approvals = [a for a in approvals if a.entity_type == entity_type]
            
            # Get total count
            total_count = await self.approval_repo.count_pending_for_user(
                user_id=user_id,
                workspace_id=workspace_id
            )
            
            # Enrich with submitter names
            items = []
            for approval in approvals:
                # Get submitter name
                submitter_name = "Unknown"
                if approval.submitter_id:
                    submitter = await self.user_repo.get_by_id(approval.submitter_id)
                    if submitter:
                        submitter_name = f"{submitter.first_name} {submitter.last_name}".strip() or submitter.email
                
                items.append({
                    "approval_request_id": str(approval.id),
                    "title": approval.title,
                    "status": approval.status,
                    "entity_type": approval.entity_type,
                    "entity_id": str(approval.entity_id) if approval.entity_id else None,
                    "requested_at": approval.created_at.isoformat() if approval.created_at else None,
                    "requester_name": submitter_name,
                    "priority": approval.priority,
                    "timeout_at": approval.timeout_at.isoformat() if approval.timeout_at else None,
                    "workflow_run_id": str(approval.workflow_run_id),
                    "step_id": approval.step_id  # ← CRITICAL: For Temporal signal
                })
            
            return ServiceResult.success_result(
                message=f"Retrieved {len(items)} pending approvals",
                data={
                    "items": items,
                    "total": total_count,
                    "page": page,
                    "page_size": page_size,
                    "total_pages": (total_count + page_size - 1) // page_size
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting pending approvals: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get pending approvals",
                errors=[str(e)]
            )
    
    async def get_my_submitted_approvals(
        self,
        user_id: UUID,
        workspace_id: str,
        page: int = 1,
        page_size: int = 20,
        status: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get approval requests submitted by the current user with detailed workflow chain.
        
        Returns detailed workflow chain:
        - Each approval step with status, approver names, timestamps
        - Current step indicator
        - Overall workflow status
        
        Args:
            user_id: Current user ID (submitter)
            workspace_id: Workspace context
            page: Page number (1-indexed)
            page_size: Items per page
            status: Optional filter by status
            
        Returns:
            ServiceResult with list of submitted approvals grouped by workflow
        """
        try:
            offset = (page - 1) * page_size
            
            # Get submitted approvals
            approvals = await self.approval_repo.get_submitted_by_user(
                user_id=user_id,
                workspace_id=workspace_id,
                status=status,
                limit=page_size,
                offset=offset
            )
            
            # Get total count
            total_count = await self.approval_repo.count_submitted_by_user(
                user_id=user_id,
                workspace_id=workspace_id,
                status=status
            )
            
            # Group by workflow_run_id and build approval chains
            workflow_groups: Dict[UUID, List] = {}
            for approval in approvals:
                if approval.workflow_run_id not in workflow_groups:
                    workflow_groups[approval.workflow_run_id] = []
                workflow_groups[approval.workflow_run_id].append(approval)
            
            # Build response items
            items = []
            for workflow_run_id, approval_chain in workflow_groups.items():
                # Sort by sequence number
                approval_chain.sort(key=lambda x: x.sequence_number)
                
                # Get workflow run details
                workflow_run = approval_chain[0].workflow_run if approval_chain else None
                
                # Build chain details
                chain_details = []
                for approval in approval_chain:
                    # Resolve approver names
                    approver_names = []
                    for approver_id_str in approval.assigned_to:
                        try:
                            approver = await self.user_repo.get_by_id(UUID(approver_id_str))
                            if approver:
                                name = f"{approver.first_name} {approver.last_name}".strip() or approver.email
                                approver_names.append(name)
                        except:
                            approver_names.append(approver_id_str)
                    
                    # Get decider name if decided
                    decided_by_name = None
                    if approval.decided_by:
                        decider = await self.user_repo.get_by_id(approval.decided_by)
                        if decider:
                            decided_by_name = f"{decider.first_name} {decider.last_name}".strip() or decider.email
                    
                    chain_details.append({
                        "sequence": approval.sequence_number,
                        "step_id": approval.step_id,
                        "step_name": approval.title,
                        "status": approval.status,
                        "approver_names": approver_names,
                        "decided_by": decided_by_name,
                        "decided_at": approval.decided_at.isoformat() if approval.decided_at else None,
                        "comment": approval.comment,
                        "requested_at": approval.created_at.isoformat() if approval.created_at else None,
                        "is_current": approval.status == "pending"
                    })
                
                # Determine overall status
                if all(a.status == "approved" for a in approval_chain):
                    overall_status = "approved"
                elif any(a.status == "rejected" for a in approval_chain):
                    overall_status = "rejected"
                elif any(a.status == "pending" for a in approval_chain):
                    overall_status = "pending_approval"
                else:
                    overall_status = "unknown"
                
                # Get current step number
                current_step = next(
                    (a.sequence_number for a in approval_chain if a.status == "pending"),
                    len(approval_chain)
                )
                
                items.append({
                    "workflow_run_id": str(workflow_run_id),
                    "entity_type": approval_chain[0].entity_type if approval_chain else None,
                    "entity_id": str(approval_chain[0].entity_id) if approval_chain and approval_chain[0].entity_id else None,
                    "entity_name": workflow_run.entity_snapshot.get("name", "Untitled") if workflow_run and workflow_run.entity_snapshot else "Untitled",
                    "submitted_at": workflow_run.started_at.isoformat() if workflow_run and workflow_run.started_at else None,
                    "submitted_by": "me",
                    "overall_status": overall_status,
                    "current_step": current_step,
                    "approval_chain": chain_details
                })
            
            return ServiceResult.success_result(
                message=f"Retrieved {len(items)} submitted approvals",
                data={
                    "items": items,
                    "total": total_count,
                    "page": page,
                    "page_size": page_size,
                    "total_pages": (total_count + page_size - 1) // page_size
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting submitted approvals: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get submitted approvals",
                errors=[str(e)]
            )
    
    async def get_approval_summary(
        self,
        user_id: UUID,
        workspace_id: str
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get quick count summary for dashboard badges.
        
        Returns:
        - pending_for_me: Count of approvals waiting for user
        - submitted_pending: Count of user's submitted approvals still pending
        - submitted_approved: Count of user's submitted approvals that were approved
        - submitted_rejected: Count of user's submitted approvals that were rejected
        
        Args:
            user_id: Current user ID
            workspace_id: Workspace context
            
        Returns:
            ServiceResult with summary counts
        """
        try:
            # Pending for me
            pending_for_me = await self.approval_repo.count_pending_for_user(
                user_id=user_id,
                workspace_id=workspace_id
            )
            
            # Submitted counts by status
            submitted_pending = await self.approval_repo.count_submitted_by_user(
                user_id=user_id,
                workspace_id=workspace_id,
                status="pending"
            )
            
            submitted_approved = await self.approval_repo.count_submitted_by_user(
                user_id=user_id,
                workspace_id=workspace_id,
                status="approved"
            )
            
            submitted_rejected = await self.approval_repo.count_submitted_by_user(
                user_id=user_id,
                workspace_id=workspace_id,
                status="rejected"
            )
            
            return ServiceResult.success_result(
                message="Retrieved approval summary",
                data={
                    "pending_for_me": pending_for_me,
                    "submitted_pending": submitted_pending,
                    "submitted_approved": submitted_approved,
                    "submitted_rejected": submitted_rejected,
                    "total_submitted": submitted_pending + submitted_approved + submitted_rejected
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting approval summary: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get approval summary",
                errors=[str(e)]
            )

