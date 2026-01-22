"""
Workflow Recovery Service - Handles stuck workflow recovery

Clean architecture implementation for recovering proposals stuck in
intermediate states due to workflow failures or timeouts.

Usage:
  # Scheduled job (every 1-5 minutes):
  recovery_service = WorkflowRecoveryService(session)
  result = await recovery_service.recover_stuck_workflows()

  # Manual recovery API:
  result = await recovery_service.force_unlock_proposal(
      proposal_id=uuid,
      unlocked_by=user_id,
      reason="Manual admin intervention"
  )
"""

import logging
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.exceptions.business import ValidationException, BusinessException
from core_platform.entities.finance.capex import CapExProposal
from core_platform.entities.workflow import WorkflowRun
from core_platform.repositories.finance.capex import CapExProposalRepository
from core_platform.repositories.workflow import WorkflowRunRepository

logger = logging.getLogger(__name__)


class WorkflowRecoveryService(BaseService):
    """
    Service for recovering proposals stuck in intermediate workflow states.

    Handles:
    - Auto-recovery of timed-out proposals
    - Manual admin unlock
    - Workflow health monitoring
    - Lock timeout management

    Clean Architecture:
    - Uses repositories (no direct DB access)
    - Delegates to domain services
    - Pure business logic
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._proposal_repo = CapExProposalRepository(session)
        self._workflow_run_repo = WorkflowRunRepository(session)

    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "WorkflowRecoveryService"

    async def recover_stuck_workflows(
        self,
        max_recoveries: int = 100
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Find and recover proposals stuck in workflow with expired lock_timeout.

        This should be called by a scheduled job (e.g., every 1-5 minutes).

        Recovery Logic:
        1. Find proposals with lock_timeout < now (regardless of status)
        2. Check workflow run status in database
        3. Check Temporal workflow status (if available)
        4. If workflow failed/not found, unlock proposal and reset to draft
        5. If workflow is healthy but slow, extend timeout

        Note: Since we removed 'submitted' status, proposals go straight to
        'pending_approval'. Recovery handles cases where Temporal fails AFTER
        the database transaction commits.

        Args:
            max_recoveries: Maximum proposals to recover per run

        Returns:
            ServiceResult with recovery statistics
        """
        logger.info("🔧 Starting automatic workflow recovery check...")

        try:
            # Find stuck proposals using repository
            stuck_proposals = await self._proposal_repo.find_stuck_proposals(
                max_results=max_recoveries
            )

            if not stuck_proposals:
                logger.info("✅ No stuck proposals found")
                return ServiceResult.success_result(
                    message="No stuck workflows to recover",
                    data={
                        "stuck_count": 0,
                        "recovered_count": 0,
                        "extended_count": 0
                    }
                )

            logger.info(f"Found {len(stuck_proposals)} potentially stuck proposals")

            recovered_count = 0
            extended_count = 0
            failed_count = 0

            for proposal in stuck_proposals:
                try:
                    # Check workflow run status
                    workflow_run = None
                    if proposal.workflow_run_id:
                        workflow_run = await self._workflow_run_repo.get_by_id(
                            proposal.workflow_run_id
                        )

                    # Determine recovery action
                    action = await self._determine_recovery_action(proposal, workflow_run)

                    if action == "unlock":
                        # Unlock proposal - workflow failed
                        await self._unlock_stuck_proposal(proposal, workflow_run)
                        recovered_count += 1

                    elif action == "extend_timeout":
                        # Extend timeout - workflow is slow but healthy
                        await self._extend_proposal_timeout(proposal)
                        extended_count += 1

                    else:
                        # No action needed
                        logger.debug(f"Proposal {proposal.id}: No action needed")

                except Exception as e:
                    logger.error(
                        f"Failed to recover proposal {proposal.id}: {e}",
                        exc_info=True
                    )
                    failed_count += 1

            # Note: Caller (scheduled job/API) handles commit via FastAPI dependency injection

            logger.info(
                f"✅ Recovery complete: "
                f"recovered={recovered_count}, extended={extended_count}, failed={failed_count}"
            )

            return ServiceResult.success_result(
                message=f"Recovered {recovered_count} stuck workflows",
                data={
                    "stuck_count": len(stuck_proposals),
                    "recovered_count": recovered_count,
                    "extended_count": extended_count,
                    "failed_count": failed_count
                },
                metadata={
                    "checked_at": datetime.now(timezone.utc).isoformat()
                }
            )

        except Exception as e:
            logger.error(f"Recovery check failed: {e}", exc_info=True)
            return ServiceResult.failure_result(
                message=f"Recovery check failed: {str(e)}",
                status=ServiceResultStatus.ERROR
            )

    async def force_unlock_proposal(
        self,
        proposal_id: UUID,
        unlocked_by: UUID,
        reason: str
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Manually unlock a stuck proposal (admin action).

        Args:
            proposal_id: Proposal to unlock
            unlocked_by: User performing unlock
            reason: Reason for manual unlock

        Returns:
            ServiceResult with unlock details
        """
        logger.info(f"🔓 Manual unlock requested for proposal {proposal_id}")

        try:
            # Get proposal
            proposal = await self._proposal_repo.find_by_id(proposal_id)
            if not proposal:
                return ServiceResult.failure_result(
                    message=f"Proposal {proposal_id} not found",
                    status=ServiceResultStatus.NOT_FOUND
                )

            # Check if proposal is locked
            if not proposal.is_locked:
                return ServiceResult.success_result(
                    message="Proposal is not locked",
                    data={"proposal_id": str(proposal_id), "was_locked": False}
                )

            # Get workflow run for logging
            workflow_run = None
            if proposal.workflow_run_id:
                workflow_run = await self._workflow_run_repo.get_by_id(
                    proposal.workflow_run_id
                )

            # Unlock proposal
            old_status = proposal.status
            proposal.status = 'draft'
            proposal.is_locked = False
            proposal.locked_at = None
            proposal.locked_by = None
            proposal.lock_reason = None
            proposal.lock_timeout = None
            proposal.workflow_state = {
                **(proposal.workflow_state or {}),
                'recovery': 'manual_unlock',
                'unlocked_by': str(unlocked_by),
                'unlocked_at': datetime.now(timezone.utc).isoformat(),
                'unlock_reason': reason,
                'previous_status': old_status
            }
            proposal.updated_by = unlocked_by

            # Note: Caller (API endpoint) handles commit via FastAPI dependency injection

            logger.info(
                f"✅ Manually unlocked proposal {proposal_id}",
                extra={
                    "proposal_id": str(proposal_id),
                    "proposal_no": proposal.proposal_no,
                    "old_status": old_status,
                    "new_status": "draft",
                    "unlocked_by": str(unlocked_by),
                    "reason": reason
                }
            )

            return ServiceResult.success_result(
                message=f"Proposal {proposal.proposal_no} unlocked successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "proposal_no": proposal.proposal_no,
                    "old_status": old_status,
                    "new_status": "draft",
                    "was_locked": True
                }
            )

        except Exception as e:
            logger.error(f"Failed to unlock proposal {proposal_id}: {e}", exc_info=True)
            return ServiceResult.failure_result(
                message=f"Failed to unlock proposal: {str(e)}",
                status=ServiceResultStatus.ERROR
            )

    async def _determine_recovery_action(
        self,
        proposal: CapExProposal,
        workflow_run: Optional[WorkflowRun]
    ) -> str:
        """
        Determine what recovery action to take for a stuck proposal.

        Returns:
            "unlock" - Workflow failed, unlock proposal
            "extend_timeout" - Workflow slow but healthy, extend timeout
            "none" - No action needed
        """
        # No workflow run - definitely stuck
        if not workflow_run:
            logger.warning(f"Proposal {proposal.id}: No workflow run found")
            return "unlock"

        # Check workflow run status
        failed_statuses = ['failed', 'cancelled', 'timed_out']
        if workflow_run.status in failed_statuses:
            logger.warning(
                f"Proposal {proposal.id}: Workflow run status={workflow_run.status}"
            )
            return "unlock"

        # Workflow is running but timeout expired - check if it's making progress
        if workflow_run.status == 'running':
            # Check if any steps completed recently (workflow is healthy but slow)
            # For now, extend timeout once (give it more time)
            if not proposal.workflow_state.get('timeout_extended'):
                logger.info(f"Proposal {proposal.id}: Extending timeout (workflow slow)")
                return "extend_timeout"
            else:
                # Already extended once, still stuck - unlock
                logger.warning(f"Proposal {proposal.id}: Timeout already extended, unlocking")
                return "unlock"

        # Workflow completed - shouldn't be in 'submitted' state
        if workflow_run.status in ['completed', 'approved']:
            logger.error(
                f"Proposal {proposal.id}: Workflow completed but proposal still in workflow state"
            )
            return "unlock"

        return "none"

    async def _unlock_stuck_proposal(
        self,
        proposal: CapExProposal,
        workflow_run: Optional[WorkflowRun]
    ) -> None:
        """
        Unlock a stuck proposal and revert to draft state.

        This is the automatic recovery action for failed/timed-out workflows.
        """
        logger.info(
            f"🔓 Auto-unlocking stuck proposal {proposal.id} ({proposal.proposal_no})",
            extra={
                "proposal_id": str(proposal.id),
                "proposal_no": proposal.proposal_no,
                "workflow_run_id": str(workflow_run.id) if workflow_run else None,
                "workflow_status": workflow_run.status if workflow_run else "not_found"
            }
        )

        # Revert proposal to draft
        proposal.status = 'draft'
        proposal.is_locked = False
        proposal.locked_at = None
        proposal.locked_by = None
        proposal.lock_reason = None
        proposal.lock_timeout = None
        proposal.workflow_state = {
            **(proposal.workflow_state or {}),
            'recovery': 'auto_unlocked',
            'recovered_at': datetime.now(timezone.utc).isoformat(),
            'recovery_reason': 'workflow_timeout',
            'workflow_run_status': workflow_run.status if workflow_run else 'not_found'
        }

        # Note: Don't clear workflow_run_id - keep for audit trail

    async def _extend_proposal_timeout(self, proposal: CapExProposal) -> None:
        """
        Extend lock timeout for a slow but healthy workflow.

        Gives the workflow more time to start processing.
        """
        from datetime import timedelta

        logger.info(f"⏱️ Extending timeout for proposal {proposal.id}")

        # Extend by 5 more minutes
        proposal.lock_timeout = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=5)
        proposal.workflow_state = {
            **(proposal.workflow_state or {}),
            'timeout_extended': True,
            'extended_at': datetime.now(timezone.utc).isoformat()
        }

