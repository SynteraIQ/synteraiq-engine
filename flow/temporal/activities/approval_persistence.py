"""
Approval Persistence Activity

Creates and updates approval_requests rows so engine notifications and worklists
can use Postgres. Temporal remains source of truth for the live decision.
"""
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime, timedelta
import logging

from temporalio import activity

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.repositories.workflow import ApprovalRequestRepository

logger = logging.getLogger(__name__)


@activity.defn(name="create_approval_request_activity")
async def create_approval_request_activity(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Insert an approval_requests row before the step transitions to ``waiting``.

    Idempotent: if a row already exists for (workflow_run_id, step_id), returns it.

    Expected keys:
        workflow_run_id, step_id, assigned_to (list[str]), account_id,
        optional: workspace_id, title, description, timeout_hours, priority,
        entity_type, entity_id, submitter_id (all strings where UUIDs)
    """
    try:
        workflow_run_id = UUID(data["workflow_run_id"])
        step_id = str(data["step_id"])
        assigned_to: List[str] = list(data.get("assigned_to") or [])
        account_id = str(data.get("account_id") or "")
        if not assigned_to:
            logger.error(
                "create_approval_request_activity: missing assigned_to",
                extra={"workflow_run_id": str(workflow_run_id), "step_id": step_id},
            )
            return {"success": False, "error": "assigned_to_required"}

        workspace_id = data.get("workspace_id")
        workspace_str = str(workspace_id) if workspace_id else None
        title = str(data.get("title") or "Approval required")
        description = data.get("description")
        timeout_hours = data.get("timeout_hours") or 72
        priority = str(data.get("priority") or "normal")
        entity_type = data.get("entity_type")
        entity_id_raw = data.get("entity_id")
        submitter_id_raw = data.get("submitter_id")

        entity_uuid = None
        if entity_id_raw:
            try:
                entity_uuid = UUID(str(entity_id_raw))
            except (ValueError, TypeError):
                entity_uuid = None

        submitter_uuid = None
        if submitter_id_raw:
            try:
                submitter_uuid = UUID(str(submitter_id_raw))
            except (ValueError, TypeError):
                submitter_uuid = None

        async with AsyncSessionLocal() as session:
            repo = ApprovalRequestRepository(session)
            existing = await repo.get_by_workflow_run_and_step(workflow_run_id, step_id)
            if existing:
                logger.info(
                    "create_approval_request_activity: already exists",
                    extra={
                        "approval_request_id": str(existing.id),
                        "workflow_run_id": str(workflow_run_id),
                        "step_id": step_id,
                    },
                )
                return {
                    "success": True,
                    "approval_request_id": str(existing.id),
                    "already_exists": True,
                }

            chain = await repo.get_approval_chain(workflow_run_id)
            sequence_number = len(chain) + 1

            timeout_at = (
                datetime.utcnow() + timedelta(hours=int(timeout_hours))
                if timeout_hours
                else None
            )

            ar = await repo.create_approval_request(
                workflow_run_id=workflow_run_id,
                step_id=step_id,
                title=title,
                assigned_to=assigned_to,
                account_id=account_id,
                workspace_id=workspace_str or account_id,
                sequence_number=sequence_number,
                description=description,
                priority=priority,
                timeout_at=timeout_at,
                entity_type=str(entity_type) if entity_type else None,
                entity_id=entity_uuid,
                submitter_id=submitter_uuid,
                metadata={
                    "step_id": step_id,
                    "source": "create_approval_request_activity",
                },
            )
            await session.commit()
            logger.info(
                "create_approval_request_activity: created",
                extra={
                    "approval_request_id": str(ar.id),
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                },
            )
            return {
                "success": True,
                "approval_request_id": str(ar.id),
                "already_exists": False,
            }
    except Exception as e:
        logger.error(
            f"create_approval_request_activity failed: {e}",
            exc_info=True,
            extra={"workflow_run_id": data.get("workflow_run_id"), "step_id": data.get("step_id")},
        )
        return {"success": False, "error": str(e)}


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

