"""
CapEx Proposal Workflow

Main orchestration workflow for CapEx proposal approval lifecycle.

Flow:
1. Validate proposal
2. Check budget availability
3. Cross-utilization (child workflow, if needed)
4. Match approval matrix
5. Execute approval chain (with configurable SLA)
6. Final approval

Architecture:
- Parent workflow (orchestrates entire process)
- Calls CrossUtilizationWorkflow as child (if budget shortfall)
- Waits for user/admin actions via signals
- Supports parallel approvals (all-of strategy)
"""

from temporalio import workflow
from temporalio.common import RetryPolicy
from datetime import timedelta
from uuid import UUID
from decimal import Decimal
from typing import Dict, List, Optional, Any
import logging

# Import child workflow
with workflow.unsafe.imports_passed_through():
    from core_platform.workflows.finance.cross_utilization_workflow import CrossUtilizationWorkflow

logger = logging.getLogger(__name__)


@workflow.defn
class CapExProposalWorkflow:
    """
    Main workflow for CapEx proposal approval.

    Responsibilities:
    - Orchestrate entire proposal lifecycle
    - Handle budget checks
    - Delegate to cross-util child workflow if needed
    - Execute approval chain with configurable SLA
    - Support parallel approvals (all-of)
    """

    def __init__(self):
        # Workflow state
        self.proposal_id: Optional[UUID] = None
        self.current_step: str = "initializing"

        # Budget state
        self.budget_sufficient: bool = False
        self.cross_util_needed: bool = False
        self.cross_util_completed: bool = False

        # Approval state
        self.approval_config: Optional[Dict[str, Any]] = None
        self.approval_decisions: Dict[str, Dict] = {}  # approver_id -> decision

        # Result
        self.final_status: str = "pending"
        self.rejection_reason: Optional[str] = None

    @workflow.run
    async def run(self, proposal_id: str) -> Dict[str, Any]:
        """
        Execute CapEx proposal approval workflow.

        Args:
            proposal_id: UUID of the proposal (as string for Temporal)

        Returns:
            Dict with status, reason, and workflow metadata
        """
        self.proposal_id = UUID(proposal_id)

        workflow.logger.info(f"🚀 Starting CapEx proposal workflow | proposal_id={proposal_id}")

        try:
            # ========== Step 1: Validate Proposal ==========
            self.current_step = "validating"
            proposal = await workflow.execute_activity(
                "validate_proposal",
                args=[proposal_id],
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(maximum_attempts=3)
            )
            workflow.logger.info(f"✅ Proposal validated | name={proposal['name']}")

            # ========== Step 2: Budget Check ==========
            self.current_step = "checking_budget"
            budget_status = await workflow.execute_activity(
                "check_budget_availability",
                args=[proposal_id],
                start_to_close_timeout=timedelta(seconds=30)
            )

            self.budget_sufficient = budget_status["has_sufficient"]

            if budget_status["shortfall"] > 0:
                workflow.logger.warning(
                    f"⚠️ Budget shortfall detected | "
                    f"required={budget_status['required']} | "
                    f"available={budget_status['available']} | "
                    f"shortfall={budget_status['shortfall']}"
                )

            # ========== Step 3: Cross-Utilization (if needed) ==========
            if budget_status["shortfall"] > 0:
                self.current_step = "cross_utilization"
                self.cross_util_needed = True

                workflow.logger.info(f"🔄 Starting cross-utilization child workflow")

                # Start child workflow
                cross_util_result = await workflow.execute_child_workflow(
                    CrossUtilizationWorkflow.run,
                    args=[proposal_id, str(budget_status["shortfall"])],
                    id=f"cross-util-{proposal_id}",
                    task_queue="cross-utilization",
                    retry_policy=RetryPolicy(maximum_attempts=1)
                )

                if cross_util_result["status"] != "approved":
                    # Cross-util failed → Reject proposal
                    workflow.logger.error(
                        f"❌ Cross-utilization failed | reason={cross_util_result.get('reason')}"
                    )

                    await workflow.execute_activity(
                        "reject_proposal",
                        args=[proposal_id, f"Cross-utilization {cross_util_result['status']}"],
                        start_to_close_timeout=timedelta(seconds=30)
                    )

                    self.final_status = "rejected"
                    self.rejection_reason = "Cross-utilization failed"
                    return {
                        "status": "rejected",
                        "reason": cross_util_result.get("reason", "Cross-utilization not approved")
                    }

                self.cross_util_completed = True
                workflow.logger.info(
                    f"✅ Cross-utilization completed | transferred={cross_util_result.get('transferred_amount')}"
                )

            # ========== Step 4: Match Approval Matrix ==========
            self.current_step = "matching_approval_matrix"
            approval_config = await workflow.execute_activity(
                "match_approval_matrix",
                args=[proposal_id],
                start_to_close_timeout=timedelta(seconds=30)
            )

            self.approval_config = approval_config

            if not approval_config or not approval_config.get("levels"):
                # No approval required or auto-approve
                workflow.logger.info("✅ No approval required (auto-approve)")

                await workflow.execute_activity(
                    "approve_proposal",
                    args=[proposal_id],
                    start_to_close_timeout=timedelta(seconds=30)
                )

                self.final_status = "approved"
                return {"status": "approved", "reason": "Auto-approved"}

            workflow.logger.info(
                f"📋 Approval chain matched | "
                f"matrix={approval_config['matrix_name']} | "
                f"chain={approval_config['chain_name']} | "
                f"levels={len(approval_config['levels'])}"
            )

            # ========== Step 5: Execute Approval Chain ==========
            self.current_step = "approval_chain"

            for level in approval_config["levels"]:
                level_order = level["level_order"]

                workflow.logger.info(
                    f"🔍 Processing approval level {level_order} | role={level['business_role_code']}"
                )

                # Resolve approvers for this level
                approvers = await workflow.execute_activity(
                    "resolve_approvers",
                    args=[
                        level["business_role_id"],
                        proposal["department_id"],
                        proposal.get("workspace_id"),
                        proposal["account_id"]
                    ],
                    start_to_close_timeout=timedelta(seconds=30)
                )

                if not approvers:
                    error_msg = f"No {level['business_role_code']} found"
                    workflow.logger.error(f"❌ {error_msg}")

                    await workflow.execute_activity(
                        "reject_proposal",
                        args=[proposal_id, error_msg],
                        start_to_close_timeout=timedelta(seconds=30)
                    )

                    self.final_status = "rejected"
                    self.rejection_reason = error_msg
                    return {"status": "rejected", "reason": error_msg}

                workflow.logger.info(f"📧 Sending notifications to {len(approvers)} approver(s)")

                # Send notifications to all approvers
                for approver in approvers:
                    await workflow.execute_activity(
                        "send_approval_notification",
                        args=[proposal_id, approver["id"], level_order],
                        start_to_close_timeout=timedelta(seconds=10)
                    )

                # Wait for ALL approvals (all-of strategy)
                sla_hours = level.get("sla_hours", 48)

                for approver in approvers:
                    approver_id = approver["id"]

                    workflow.logger.info(
                        f"⏳ Waiting for approval from {approver['name']} | "
                        f"sla={sla_hours}h"
                    )

                    # Wait for this approver's decision
                    await workflow.wait_condition(
                        lambda: approver_id in self.approval_decisions,
                        timeout=timedelta(hours=sla_hours)
                    )

                    if approver_id not in self.approval_decisions:
                        # Timeout → Send escalation
                        workflow.logger.warning(
                            f"⏰ SLA exceeded for {approver['name']} | level={level_order}"
                        )

                        await workflow.execute_activity(
                            "send_escalation_notification",
                            args=[proposal_id, approver_id, level_order, sla_hours],
                            start_to_close_timeout=timedelta(seconds=10)
                        )

                        # Continue waiting (no auto-reject)
                        await workflow.wait_condition(
                            lambda: approver_id in self.approval_decisions
                        )

                    # Check decision
                    decision = self.approval_decisions[approver_id]

                    if not decision["approved"]:
                        # Rejection → End workflow
                        rejection_reason = f"Rejected by {approver['name']}"
                        workflow.logger.error(f"❌ {rejection_reason}")

                        await workflow.execute_activity(
                            "reject_proposal",
                            args=[proposal_id, rejection_reason],
                            start_to_close_timeout=timedelta(seconds=30)
                        )

                        self.final_status = "rejected"
                        self.rejection_reason = rejection_reason
                        return {"status": "rejected", "reason": rejection_reason}

                    workflow.logger.info(f"✅ Approved by {approver['name']}")

                workflow.logger.info(f"✅ Level {level_order} complete (all approvers approved)")

            # ========== Step 6: Final Approval ==========
            self.current_step = "final_approval"

            await workflow.execute_activity(
                "approve_proposal",
                args=[proposal_id],
                start_to_close_timeout=timedelta(seconds=30)
            )

            self.final_status = "approved"
            workflow.logger.info(f"🎉 Proposal approved successfully")

            return {
                "status": "approved",
                "approval_chain": approval_config["chain_name"],
                "total_approvers": sum(len(level.get("approvers", [])) for level in approval_config["levels"])
            }

        except Exception as e:
            workflow.logger.error(f"💥 Workflow error: {str(e)}", exc_info=True)

            await workflow.execute_activity(
                "reject_proposal",
                args=[proposal_id, f"Workflow error: {str(e)}"],
                start_to_close_timeout=timedelta(seconds=30)
            )

            return {"status": "error", "reason": str(e)}

    # ========== Signals ==========

    @workflow.signal
    def approval_received(self, approver_id: str, level: int, approved: bool, comments: str = ""):
        """
        Signal when approver makes a decision.

        Args:
            approver_id: User ID of approver
            level: Approval level (1, 2, 3, ...)
            approved: True if approved, False if rejected
            comments: Optional comments from approver
        """
        self.approval_decisions[approver_id] = {
            "level": level,
            "approved": approved,
            "comments": comments,
            "timestamp": workflow.now()
        }
        workflow.logger.info(
            f"📨 Approval signal received | "
            f"approver={approver_id} | "
            f"level={level} | "
            f"approved={approved}"
        )

    # ========== Queries ==========

    @workflow.query
    def get_status(self) -> Dict[str, Any]:
        """
        Query current workflow status.

        Returns workflow state for UI display.
        """
        return {
            "proposal_id": str(self.proposal_id) if self.proposal_id else None,
            "current_step": self.current_step,
            "budget_sufficient": self.budget_sufficient,
            "cross_util_needed": self.cross_util_needed,
            "cross_util_completed": self.cross_util_completed,
            "approval_config": self.approval_config,
            "approval_decisions": {
                str(k): v for k, v in self.approval_decisions.items()
            },
            "final_status": self.final_status,
            "rejection_reason": self.rejection_reason
        }

