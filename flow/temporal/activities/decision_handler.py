"""
Decision Handler Activities - Post-Approval Business Logic

Executes entity-specific business logic after workflow approval/rejection decisions.
Connects UniversalWorkflow approval signals to CapEx service layer.
"""
from typing import Dict, Any
from uuid import UUID
import logging

from temporalio import activity

from core_platform.db.async_session import get_async_session_context

logger = logging.getLogger(__name__)


@activity.defn(name="handle_approval_decision_activity")
async def handle_approval_decision_activity(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute entity-specific business logic after approval decision.
    
    Dispatches to appropriate service/helper based on entity_type and action.
    This is the critical link between Temporal approval signals and our business logic.
    
    Args:
        params: Decision parameters containing:
            - entity_type: Type of entity being approved (CapExProposal, CrossUtilizationRequest)
            - entity_id: Entity identifier
            - decided_by: User who made the decision
            - decision: "approved" or "rejected"
            - comment: Optional decision comment/notes
            - action: Specific action being approved (e.g., "approval", "approve_cross_util_initiation")
            - step_id: Workflow step identifier
            - business_role_code: Role of approver
            
    Returns:
        Result dict with success status and execution details
        
    Raises:
        Exception: If business logic execution fails
    """
    entity_type = params.get("entity_type")
    entity_id = params.get("entity_id")
    action = params.get("action", "approval")
    decided_by = params.get("decided_by")
    comment = params.get("comment", "")
    
    logger.info(
        f"┌─────────────────────────────────────────────────────────┐\n"
        f"│ 🎯 HANDLING APPROVAL DECISION                            │\n"
        f"├─────────────────────────────────────────────────────────┤\n"
        f"│ Entity Type: {entity_type:41s} │\n"
        f"│ Entity ID: {str(entity_id)[:43]:43s} │\n"
        f"│ Action: {action:48s} │\n"
        f"│ Decided By: {str(decided_by)[:44]:44s} │\n"
        f"└─────────────────────────────────────────────────────────┘"
    )
    
    try:
        # Dispatch based on entity type
        if entity_type == "CapExProposal":
            result = await _handle_capex_proposal_approval(params)
            
        elif entity_type == "CrossUtilizationRequest":
            result = await _handle_cross_util_approval(params)
            
        else:
            logger.warning(f"Unknown entity_type: {entity_type}, skipping business logic")
            return {
                "success": True,
                "skipped": True,
                "reason": f"Unknown entity_type: {entity_type}"
            }
        
        logger.info(f"✅ Approval decision handled successfully: {entity_type} {action}")
        return result
        
    except Exception as e:
        logger.error(
            f"❌ Failed to handle approval decision: {entity_type} {action}",
            exc_info=True
        )
        raise


async def _handle_capex_proposal_approval(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle CapEx proposal approval - main proposal approval chain.
    
    Executes:
    - Budget allocation (convert reservation to allocation)
    - Status updates
    - Audit trail
    - Notification (handled by helper)
    """
    from core_platform.services.finance.capex.helpers.approval_workflow_helper import ApprovalWorkflowHelper
    
    entity_id = params["entity_id"]
    decided_by = params["decided_by"]
    step_id = params.get("step_id")
    
    logger.info(f"  📋 Processing main proposal approval: {entity_id}")
    
    async with get_async_session_context() as session:
        helper = ApprovalWorkflowHelper(session)
        
        # Call our existing helper - it handles everything!
        # - Converts budget reservation to allocation
        # - Updates proposal status
        # - Creates audit trail
        # - Checks if all approvals done
        await helper.mark_as_approved(
            proposal_id=UUID(entity_id),
            approved_by=UUID(decided_by),
            step_context={
                "step_id": step_id,
                "business_role_code": params.get("business_role_code"),
                "comment": params.get("comment", "")
            }
        )
        
        await session.commit()
        
    logger.info(f"  ✅ Main proposal approval processed")
    
    return {
        "success": True,
        "entity_type": "CapExProposal",
        "entity_id": entity_id,
        "action": "approval",
        "budget_allocated": True
    }


async def _handle_cross_util_approval(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle cross-utilization request approval.
    
    Different actions:
    - approve_cross_util_initiation: Initiator HOD approves the request
    - allocate_budget_sources: SPG allocates budgets (handled by UI endpoint)
    - review_internal_allocations: HOD reviews internal allocations
    """
    from core_platform.services.finance.cross_utilization_service import CrossUtilizationService
    
    entity_id = params["entity_id"]
    decided_by = params["decided_by"]
    action = params.get("action")
    comment = params.get("comment", "")
    
    logger.info(f"  🔄 Processing cross-util approval: {entity_id} action={action}")
    
    async with get_async_session_context() as session:
        service = CrossUtilizationService(session, None)  # No current_user needed for this
        
        if action == "approve_cross_util_initiation":
            # Initiator HOD approves the cross-util request
            logger.info(f"    → Initiator HOD approval")
            await service.approve_initiator_hod(
                request_id=UUID(entity_id),
                approver_id=UUID(decided_by),
                notes=comment
            )
            
        elif action == "allocate_budget_sources":
            # SPG allocation is already handled by the UI endpoint
            # (/cross-utilization/{request_id}/allocate-from-projects)
            # This step just marks the workflow step as complete
            logger.info(f"    → SPG allocation (handled by UI endpoint)")
            pass
            
        elif action == "review_internal_allocations":
            # HOD reviews internal allocations
            # For now, just mark as reviewed
            # TODO: Add specific helper if needed
            logger.info(f"    → HOD internal allocation review")
            pass
            
        elif action == "allocate_remaining_sources":
            # SPG allocates remaining budget (internal cross-util)
            # Similar to allocate_budget_sources
            logger.info(f"    → SPG remaining allocation (handled by UI endpoint)")
            pass
            
        else:
            logger.warning(f"    ⚠️  Unknown cross-util action: {action}")
        
        await session.commit()
        
    logger.info(f"  ✅ Cross-util approval processed")
    
    return {
        "success": True,
        "entity_type": "CrossUtilizationRequest",
        "entity_id": entity_id,
        "action": action
    }


@activity.defn(name="handle_rejection_decision_activity")
async def handle_rejection_decision_activity(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute entity-specific business logic after rejection decision.
    
    Handles:
    - Budget reservation release
    - Status updates to "rejected"
    - Audit trail
    - Notification (handled by helper)
    
    Args:
        params: Decision parameters containing:
            - entity_type: Type of entity being rejected
            - entity_id: Entity identifier
            - decided_by: User who rejected
            - reason: Rejection reason/comment
            - step_id: Workflow step identifier
            
    Returns:
        Result dict with success status
        
    Raises:
        Exception: If business logic execution fails
    """
    entity_type = params.get("entity_type")
    entity_id = params.get("entity_id")
    decided_by = params.get("decided_by")
    reason = params.get("reason", "No reason provided")
    
    logger.info(
        f"┌─────────────────────────────────────────────────────────┐\n"
        f"│ ❌ HANDLING REJECTION DECISION                           │\n"
        f"├─────────────────────────────────────────────────────────┤\n"
        f"│ Entity Type: {entity_type:41s} │\n"
        f"│ Entity ID: {str(entity_id)[:43]:43s} │\n"
        f"│ Decided By: {str(decided_by)[:44]:44s} │\n"
        f"│ Reason: {reason[:48]:48s} │\n"
        f"└─────────────────────────────────────────────────────────┘"
    )
    
    try:
        # Dispatch based on entity type
        if entity_type == "CapExProposal":
            result = await _handle_capex_proposal_rejection(params)
            
        elif entity_type == "CrossUtilizationRequest":
            result = await _handle_cross_util_rejection(params)
            
        else:
            logger.warning(f"Unknown entity_type: {entity_type}, skipping rejection logic")
            return {
                "success": True,
                "skipped": True,
                "reason": f"Unknown entity_type: {entity_type}"
            }
        
        logger.info(f"✅ Rejection decision handled successfully: {entity_type}")
        return result
        
    except Exception as e:
        logger.error(
            f"❌ Failed to handle rejection decision: {entity_type}",
            exc_info=True
        )
        raise


async def _handle_capex_proposal_rejection(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle CapEx proposal rejection.
    
    Executes:
    - Release budget reservations
    - Update status to "rejected"
    - Create audit trail
    - Send notifications
    """
    from core_platform.services.finance.capex.helpers.approval_workflow_helper import ApprovalWorkflowHelper
    
    entity_id = params["entity_id"]
    decided_by = params["decided_by"]
    reason = params.get("reason", "No reason provided")
    step_id = params.get("step_id")
    
    logger.info(f"  📋 Processing proposal rejection: {entity_id}")
    
    async with get_async_session_context() as session:
        helper = ApprovalWorkflowHelper(session)
        
        # Call our existing helper - it handles everything!
        # - Releases budget reservations
        # - Updates proposal status to "rejected"
        # - Creates audit trail
        # - Sends notifications
        await helper.record_rejection(
            proposal_id=UUID(entity_id),
            rejected_by=UUID(decided_by),
            reason=reason,
            step_context={
                "step_id": step_id,
                "business_role_code": params.get("business_role_code")
            }
        )
        
        await session.commit()
        
    logger.info(f"  ✅ Proposal rejection processed - budgets released")
    
    return {
        "success": True,
        "entity_type": "CapExProposal",
        "entity_id": entity_id,
        "action": "rejection",
        "budgets_released": True
    }


async def _handle_cross_util_rejection(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle cross-utilization request rejection.
    
    Executes:
    - Release allocated budgets from donor projects
    - Update request status to "rejected"
    - Create audit trail
    """
    from core_platform.services.finance.cross_utilization_service import CrossUtilizationService
    
    entity_id = params["entity_id"]
    decided_by = params["decided_by"]
    reason = params.get("reason", "No reason provided")
    
    logger.info(f"  🔄 Processing cross-util rejection: {entity_id}")
    
    async with get_async_session_context() as session:
        service = CrossUtilizationService(session, None)
        
        # Release all pending and approved allocations
        await service.reject_donor_hod(
            request_id=UUID(entity_id),
            rejector_id=UUID(decided_by),
            reason=reason
        )
        
        await session.commit()
        
    logger.info(f"  ✅ Cross-util rejection processed - budgets released")
    
    return {
        "success": True,
        "entity_type": "CrossUtilizationRequest",
        "entity_id": entity_id,
        "action": "rejection",
        "budgets_released": True
    }

