"""
Temporal Activities for Entity Updates

These activities update business entities (e.g., proposals) when workflows complete.
Called by Temporal workflows to ensure exactly-once execution and proper error handling.
"""
from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime
import logging

from temporalio import activity

from core_platform.db.async_session import AsyncSessionLocal

logger = logging.getLogger(__name__)


@activity.defn(name="update_entity_status_activity")
async def update_entity_status_activity(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Update associated entity when workflow completes.
    
    This activity is called by Temporal at the END of workflow execution
    to update the status of the business entity (e.g., proposal).
    
    Args:
        params: {
            workflow_run_id: str,
            entity_type: str ("proposal", "purchase_order", etc.),
            entity_id: str (UUID),
            final_status: str ("approved" or "rejected"),
            decided_by: str (UUID of user who made final decision),
            comment: str (optional approval/rejection comment)
        }
    
    Returns:
        Dict with success status and updated entity details
    """
    try:
        entity_type = params.get("entity_type")
        entity_id_str = params.get("entity_id")
        final_status = params.get("final_status")
        decided_by_str = params.get("decided_by")
        comment = params.get("comment")
        
        if not entity_type or not entity_id_str or not final_status:
            logger.warning("Missing required parameters for entity update, skipping")
            return {
                "success": True,
                "message": "Missing required parameters",
                "skipped": True
            }
        
        entity_id = UUID(entity_id_str)
        decided_by = UUID(decided_by_str) if decided_by_str else None
        
        logger.info(
            f"Updating entity {entity_type}:{entity_id} to status '{final_status}'",
            extra={
                "entity_type": entity_type,
                "entity_id": str(entity_id),
                "final_status": final_status,
                "decided_by": str(decided_by) if decided_by else None
            }
        )
        
        # Handle different entity types
        if entity_type.lower() in ["proposal", "capex_proposal", "capexproposal"]:
            return await _update_proposal_status(
                entity_id, final_status, decided_by, comment
            )
        
        # Add support for other entity types here
        else:
            logger.warning(f"Entity type '{entity_type}' not supported for updates")
            return {
                "success": True,
                "message": f"Entity type '{entity_type}' not supported",
                "skipped": True
            }
        
    except Exception as e:
        logger.error(
            f"Failed to update entity status: {str(e)}",
            extra={"params": params},
            exc_info=True
        )
        return {
            "success": False,
            "error": str(e)
        }


async def _update_proposal_status(
    proposal_id: UUID,
    final_status: str,
    decided_by: Optional[UUID],
    comment: Optional[str]
) -> Dict[str, Any]:
    """
    Update CapEx proposal status.
    
    Args:
        proposal_id: Proposal UUID
        final_status: "approved" or "rejected"
        decided_by: User who made the decision
        comment: Optional comment
    
    Returns:
        Result dict
    """
    from core_platform.repositories.finance.capex import CapExProposalRepository
    
    async with AsyncSessionLocal() as session:
        try:
            proposal_repo = CapExProposalRepository(session)
            proposal = await proposal_repo.find_by_id(proposal_id)
            
            if not proposal:
                logger.error(f"Proposal {proposal_id} not found")
                return {
                    "success": False,
                    "error": f"Proposal {proposal_id} not found"
                }
            
            # Prepare update data based on final status
            update_data = {}

            if final_status.lower() == "approved":
                update_data = {
                    'status': 'approved',
                    'approved_by': decided_by,
                    'approved_at': datetime.utcnow(),
                    'approval_notes': comment or 'Approved through workflow',
                    'is_locked': True  # Required by ck_capex_final_locked constraint
                }
                logger.info(f"Updating proposal {proposal_id} to 'approved'")

                # Convert budget reservation to allocation
                from core_platform.services.finance.capex.budget import BudgetMutationService
                budget_service = BudgetMutationService(session)

                # Get proposal's budget allocation
                if proposal.budget_allocation_id:
                    try:
                        await budget_service.allocate_proposal_budget(
                            proposal_id=proposal_id,
                            allocation_id=proposal.budget_allocation_id,
                            allocated_by=decided_by or proposal.created_by,
                            notes="Budget allocated after workflow approval"
                        )
                        logger.info(f"Converted budget reservation to allocation for proposal {proposal_id}")
                    except Exception as budget_error:
                        logger.error(f"Failed to allocate budget for proposal {proposal_id}: {str(budget_error)}")
                        # Don't fail the entire approval if budget allocation fails
                        # The proposal is still approved, but budget needs manual intervention
                else:
                    logger.warning(f"Proposal {proposal_id} has no budget_allocation_id - skipping budget allocation")

            elif final_status.lower() == "rejected":
                update_data = {
                    'status': 'rejected',
                    'rejection_reason': comment or 'Rejected through workflow',
                    'is_locked': True  # Lock rejected proposals
                }
                logger.info(f"Updating proposal {proposal_id} to 'rejected'")

                # Release budget reservation
                from core_platform.services.finance.capex.budget import BudgetMutationService
                budget_service = BudgetMutationService(session)

                if proposal.budget_allocation_id:
                    try:
                        await budget_service.release_proposal_budget(
                            proposal_id=proposal_id,
                            allocation_id=proposal.budget_allocation_id,
                            released_by=decided_by or proposal.created_by,
                            notes="Budget released after workflow rejection"
                        )
                        logger.info(f"Released budget reservation for rejected proposal {proposal_id}")
                    except Exception as budget_error:
                        logger.error(f"Failed to release budget for proposal {proposal_id}: {str(budget_error)}")
                        # Don't fail the entire rejection if budget release fails
                else:
                    logger.warning(f"Proposal {proposal_id} has no budget_allocation_id - skipping budget release")

            elif final_status.lower() == "on_hold":
                update_data = {
                    'status': 'on_hold',
                    # Don't lock - still being processed
                }
                logger.info(f"Updating proposal {proposal_id} to 'on_hold'")

            elif final_status.lower() == "pending_approval":
                update_data = {
                    'status': 'pending_approval',
                    # Don't lock - still being processed
                }
                logger.info(f"Updating proposal {proposal_id} to 'pending_approval'")

            else:
                logger.warning(f"Unknown final_status: {final_status}")
                return {
                    "success": False,
                    "error": f"Unknown final_status: {final_status}"
                }
            
            # Update the proposal
            await proposal_repo.update_proposal(proposal_id, update_data)
            await session.commit()
            
            logger.info(
                f"Successfully updated proposal {proposal_id} to {final_status}",
                extra={
                    "proposal_id": str(proposal_id),
                    "status": final_status,
                    "decided_by": str(decided_by) if decided_by else None
                }
            )
            
            return {
                "success": True,
                "entity_id": str(proposal_id),
                "entity_type": "proposal",
                "status": final_status,
                "updated_fields": list(update_data.keys())
            }
            
        except Exception as e:
            await session.rollback()
            logger.error(f"Failed to update proposal {proposal_id}: {str(e)}", exc_info=True)
            return {
                "success": False,
                "error": str(e)
            }

