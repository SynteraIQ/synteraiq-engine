"""
Approval Persistence Activity

Updates database with approval decisions from Temporal workflow.
Database is materialized view of workflow state (Temporal is source of truth).
"""
from typing import Dict, Any
from uuid import UUID
from datetime import datetime
import logging

from temporalio import activity

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.repositories.workflow import ApprovalRequestRepository

logger = logging.getLogger(__name__)


@activity.defn(name="update_approval_request_activity")
async def update_approval_request_activity(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Update approval request in database (materialized view of workflow state).
    
    This activity is idempotent - can be called multiple times safely.
    Temporal workflow state is the source of truth.
    
    Args:
        data: {
            workflow_run_id: str,
            step_id: str,
            decision: str ("approved" or "rejected"),
            user_id: str,
            comment: str (optional),
            timestamp: str
        }
    
    Returns:
        Result with success status
    """
    try:
        workflow_run_id = UUID(data["workflow_run_id"])
        step_id = data["step_id"]
        decision = data["decision"]
        user_id = UUID(data["user_id"])
        comment = data.get("comment")
        
        logger.info(
            f"Materializing approval decision to database",
            extra={
                "workflow_run_id": str(workflow_run_id),
                "step_id": step_id,
                "decision": decision
            }
        )
        
        async with AsyncSessionLocal() as session:
            approval_repo = ApprovalRequestRepository(session)
            
            # Find approval request
            approval = await approval_repo.get_by_workflow_run_and_step(
                workflow_run_id, step_id
            )
            
            if not approval:
                logger.error(
                    f"Approval request not found",
                    extra={
                        "workflow_run_id": str(workflow_run_id),
                        "step_id": step_id
                    }
                )
                return {
                    "success": False,
                    "error": "Approval request not found"
                }
            
            # IDEMPOTENT: Only update if pending
            if approval.status == 'pending':
                approval.status = decision
                approval.decision = decision
                approval.decided_by = user_id
                approval.decided_at = datetime.utcnow()
                approval.comment = comment
                
                await session.commit()
                
                logger.info(
                    f"Approval request materialized to database",
                    extra={
                        "approval_request_id": str(approval.id),
                        "decision": decision,
                        "decided_by": str(user_id)
                    }
                )
                
                return {
                    "success": True,
                    "approval_request_id": str(approval.id),
                    "decision": decision,
                    "updated": True
                }
            else:
                # Already decided - idempotent
                logger.info(
                    f"Approval already materialized: {approval.status}",
                    extra={
                        "approval_request_id": str(approval.id),
                        "current_status": approval.status
                    }
                )
                
                return {
                    "success": True,
                    "approval_request_id": str(approval.id),
                    "decision": approval.status,
                    "updated": False,
                    "already_decided": True
                }
        
    except Exception as e:
        logger.error(
            f"Failed to materialize approval to database: {str(e)}",
            exc_info=True
        )
        # Return error but don't fail - workflow state is still correct
        return {
            "success": False,
            "error": str(e)
        }

