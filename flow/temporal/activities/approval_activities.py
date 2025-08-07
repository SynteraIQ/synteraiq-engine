"""
Approval activities for Temporal workflows.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime
import uuid
import logging

from temporalio import activity

logger = logging.getLogger(__name__)


@activity.defn
async def create_approval_request(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Create an approval request.
    
    Args:
        params: Dictionary containing:
            - workflow_run_id: Associated workflow run
            - step_id: Step requiring approval
            - approvers: List of approver IDs/emails
            - approval_type: Type of approval (single, all, threshold)
            - threshold: Minimum approvals needed (for threshold type)
            - context: Approval context data
            - timeout_hours: Auto-reject after this time
            
    Returns:
        Created approval request
    """
    workflow_run_id = params.get("workflow_run_id")
    step_id = params.get("step_id")
    approvers = params.get("approvers", [])
    approval_type = params.get("approval_type", "single")
    threshold = params.get("threshold", 1)
    context = params.get("context", {})
    timeout_hours = params.get("timeout_hours", 48)
    
    logger.info(
        f"Creating approval request for workflow {workflow_run_id}, "
        f"step {step_id} with {len(approvers)} approvers"
    )
    
    # In production, this would:
    # 1. Create approval request in database
    # 2. Send notifications to approvers
    # 3. Set up timeout handler
    
    approval_request = {
        "id": str(uuid.uuid4()),
        "workflow_run_id": workflow_run_id,
        "step_id": step_id,
        "approvers": approvers,
        "approval_type": approval_type,
        "threshold": threshold,
        "status": "pending",
        "created_at": datetime.utcnow().isoformat(),
        "timeout_at": datetime.utcnow().isoformat(),  # Add timeout_hours
        "context": context,
        "decisions": []
    }
    
    return approval_request


@activity.defn
async def get_approval_status(approval_id: str) -> Dict[str, Any]:
    """
    Get current approval status.
    
    Args:
        approval_id: Approval request ID
        
    Returns:
        Approval status and decisions
    """
    logger.info(f"Getting approval status for {approval_id}")
    
    # In production, this would query the database
    
    # Mock response
    return {
        "id": approval_id,
        "status": "pending",
        "approvers": ["user1@example.com", "user2@example.com"],
        "decisions": [],
        "created_at": datetime.utcnow().isoformat()
    }


@activity.defn
async def submit_approval_decision(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Submit an approval decision.
    
    Args:
        params: Dictionary containing:
            - approval_id: Approval request ID
            - approver_id: ID of approver
            - decision: approve/reject
            - comments: Optional comments
            
    Returns:
        Updated approval status
    """
    approval_id = params.get("approval_id")
    approver_id = params.get("approver_id")
    decision = params.get("decision")
    comments = params.get("comments", "")
    
    logger.info(
        f"Submitting {decision} decision for approval {approval_id} "
        f"by {approver_id}"
    )
    
    # In production, this would:
    # 1. Validate approver is authorized
    # 2. Record decision in database
    # 3. Check if approval is complete based on type
    # 4. Update overall approval status
    # 5. Trigger workflow continuation if complete
    
    # Mock response
    return {
        "id": approval_id,
        "status": "approved" if decision == "approve" else "rejected",
        "approver_id": approver_id,
        "decision": decision,
        "comments": comments,
        "decided_at": datetime.utcnow().isoformat()
    }