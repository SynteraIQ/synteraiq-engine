"""
Cross-Utilization Workflow

Child workflow for budget reallocation process.

Flow:
1. Wait for user to create cross-util request (internal/external)
2. Wait for HOD approval (with edits)
3. If needed: SPG allocation with loop-back for rejections
4. Source HOD approvals
5. SPG final approval
6. Budget transfer

Architecture:
- Child workflow (can be called by any parent)
- Reusable for CapEx, hiring, or any entity needing budget
- Self-contained with own signals
- Returns result to parent workflow
"""

from temporalio import workflow
from datetime import timedelta
from uuid import UUID
from decimal import Decimal
from typing import Dict, List, Optional, Any
import logging

logger = logging.getLogger(__name__)


@workflow.defn
class CrossUtilizationWorkflow:
    """
    Workflow for budget reallocation (cross-utilization).

    Responsibilities:
    - Handle internal vs external cross-util
    - Manage HOD → SPG → Source HOD flow
    - Loop back if source HODs reject (SPG adds more)
    - Transfer budgets when approved
    - Return result to parent workflow

    Key Features:
    - Iterative SPG allocation (handles rejections)
    - All-of approval strategy
    - Configurable timeouts
    """

    def __init__(self):
        # Request state
        self.request_id: Optional[UUID] = None
        self.cross_util_request_created: bool = False
        self.request_type: Optional[str] = None  # "internal" | "external"

        # HOD state
        self.hod_decision: Optional[Dict] = None

        # SPG state
        self.spg_allocations: List[Dict] = []
        self.source_hod_responses: Dict[str, Dict] = {}  # allocation_id -> response

        # Final state
        self.spg_final_approved: Optional[bool] = None

        # Tracking
        self.spg_iteration: int = 0
        self.max_spg_iterations: int = 5  # Prevent infinite loops

    @workflow.run
    async def run(self, proposal_id: str, shortfall_amount: str) -> Dict[str, Any]:
        """
        Execute cross-utilization workflow.

        Args:
            proposal_id: UUID of the proposal (string)
            shortfall_amount: Budget shortfall (Decimal as string)

        Returns:
            Dict with status and transferred_amount
        """
        workflow.logger.info(
            f"🚀 Starting cross-utilization workflow | "
            f"proposal_id={proposal_id} | "
            f"shortfall={shortfall_amount}"
        )

        try:
            # ========== Step 1: Wait for Request Creation ==========
            workflow.logger.info("⏳ Waiting for user to create cross-util request (24h timeout)")

            # User has 24 hours to create request in UI
            await workflow.wait_condition(
                lambda: self.cross_util_request_created,
                timeout=timedelta(hours=24)
            )

            if not self.cross_util_request_created:
                workflow.logger.warning("⏰ Timeout: User did not create cross-util request")
                return {
                    "status": "timeout",
                    "reason": "User did not create cross-utilization request within 24 hours"
                }

            # Get request details
            request = await workflow.execute_activity(
                "get_cross_util_request",
                args=[str(self.request_id)],
                start_to_close_timeout=timedelta(seconds=30)
            )

            self.request_type = request["type"]

            workflow.logger.info(
                f"✅ Request created | type={self.request_type} | id={self.request_id}"
            )

            # ========== Step 2: HOD Approval ==========
            workflow.logger.info("📧 Notifying HOD for approval")

            await workflow.execute_activity(
                "notify_hod_for_cross_util",
                args=[str(self.request_id)],
                start_to_close_timeout=timedelta(seconds=10)
            )

            # Wait for HOD decision (48h SLA)
            workflow.logger.info("⏳ Waiting for HOD decision (48h SLA)")

            await workflow.wait_condition(
                lambda: self.hod_decision is not None,
                timeout=timedelta(hours=48)
            )

            if not self.hod_decision:
                workflow.logger.warning("⏰ HOD decision timeout")
                # Send escalation but continue waiting
                await workflow.execute_activity(
                    "send_hod_escalation",
                    args=[str(self.request_id)],
                    start_to_close_timeout=timedelta(seconds=10)
                )
                # Continue waiting
                await workflow.wait_condition(lambda: self.hod_decision is not None)

            if not self.hod_decision["approved"]:
                workflow.logger.error("❌ HOD rejected cross-util request")
                return {"status": "rejected_by_hod", "reason": self.hod_decision.get("reason")}

            workflow.logger.info(f"✅ HOD approved | total={self.hod_decision['total']}")

            # ========== Step 3: Check if SPG Needed ==========
            hod_total = Decimal(str(self.hod_decision["total"]))
            requested_amount = Decimal(str(request["requested_amount"]))

            spg_needed = (
                self.request_type == "external" or
                hod_total < requested_amount
            )

            if not spg_needed:
                # HOD total matches requested → Skip SPG, go to transfer
                workflow.logger.info("✅ HOD total matches requested, skipping SPG")

                await workflow.execute_activity(
                    "transfer_budgets",
                    args=[str(self.request_id)],
                    start_to_close_timeout=timedelta(minutes=5)
                )

                return {"status": "approved", "transferred_amount": str(hod_total)}

            # ========== Step 3a: SPG Allocation Loop ==========
            workflow.logger.info(
                f"🔄 SPG required | type={self.request_type} | "
                f"hod_total={hod_total} | requested={requested_amount}"
            )

            total_approved = hod_total if self.request_type == "internal" else Decimal(0)

            while total_approved < requested_amount and self.spg_iteration < self.max_spg_iterations:
                self.spg_iteration += 1
                remaining = requested_amount - total_approved

                workflow.logger.info(
                    f"🔄 SPG iteration {self.spg_iteration} | remaining=₹{remaining}"
                )

                # Notify SPG to allocate
                await workflow.execute_activity(
                    "notify_spg_for_allocation",
                    args=[str(self.request_id), str(remaining)],
                    start_to_close_timeout=timedelta(seconds=10)
                )

                # Wait for SPG to allocate sources (72h = 3 days)
                self.spg_allocations = []  # Reset for this iteration

                await workflow.wait_condition(
                    lambda: len(self.spg_allocations) > 0,
                    timeout=timedelta(hours=72)
                )

                if not self.spg_allocations:
                    workflow.logger.error("⏰ SPG allocation timeout")
                    return {"status": "timeout", "reason": "SPG did not allocate sources"}

                workflow.logger.info(f"✅ SPG allocated {len(self.spg_allocations)} sources")

                # ========== Step 3b: Source HOD Approvals ==========
                if self.request_type == "external" or self.spg_iteration > 1:
                    # Notify source HODs
                    allocation_ids = [a["id"] for a in self.spg_allocations]

                    await workflow.execute_activity(
                        "notify_source_hods",
                        args=[allocation_ids],
                        start_to_close_timeout=timedelta(seconds=30)
                    )

                    # Wait for all source HODs to respond (96h = 4 days)
                    workflow.logger.info(f"⏳ Waiting for {len(allocation_ids)} source HOD responses")

                    self.source_hod_responses = {}  # Reset

                    await workflow.wait_condition(
                        lambda: len(self.source_hod_responses) == len(allocation_ids),
                        timeout=timedelta(hours=96)
                    )

                    # Calculate approved total
                    approved_allocations = [
                        resp for alloc_id, resp in self.source_hod_responses.items()
                        if resp["approved"]
                    ]
                    iteration_approved = sum(
                        Decimal(str(a["amount"])) for a in approved_allocations
                    )

                    total_approved += iteration_approved

                    workflow.logger.info(
                        f"✅ Source HODs responded | "
                        f"approved={len(approved_allocations)}/{len(allocation_ids)} | "
                        f"total_approved=₹{total_approved}"
                    )

                    if total_approved < requested_amount:
                        # Still short → Notify SPG to add more sources
                        remaining = requested_amount - total_approved
                        workflow.logger.warning(
                            f"⚠️ Still short ₹{remaining} after iteration {self.spg_iteration}"
                        )

                        await workflow.execute_activity(
                            "notify_spg_of_shortfall",
                            args=[str(self.request_id), str(remaining), self.source_hod_responses],
                            start_to_close_timeout=timedelta(seconds=10)
                        )

                        # Loop continues → SPG allocates more
                    else:
                        # Total matches! → Break loop
                        workflow.logger.info("✅ Total matches requested amount")
                        break
                else:
                    # Internal with first iteration → Assume HOD allocations
                    total_approved = requested_amount
                    break

            if total_approved < requested_amount:
                workflow.logger.error(
                    f"❌ Max iterations reached ({self.max_spg_iterations}) | "
                    f"still short ₹{requested_amount - total_approved}"
                )
                return {
                    "status": "failed",
                    "reason": "Could not secure sufficient budget after multiple attempts"
                }

            # ========== Step 3c: SPG Final Approval ==========
            workflow.logger.info("📧 Requesting SPG final approval")

            await workflow.execute_activity(
                "notify_spg_for_final_approval",
                args=[str(self.request_id)],
                start_to_close_timeout=timedelta(seconds=10)
            )

            await workflow.wait_condition(
                lambda: self.spg_final_approved is not None,
                timeout=timedelta(hours=48)
            )

            if not self.spg_final_approved:
                workflow.logger.error("❌ SPG rejected in final approval")
                return {"status": "rejected_by_spg"}

            workflow.logger.info("✅ SPG final approval received")

            # ========== Step 4: Transfer Budgets ==========
            workflow.logger.info("💰 Transferring budgets")

            transfer_result = await workflow.execute_activity(
                "transfer_budgets",
                args=[str(self.request_id)],
                start_to_close_timeout=timedelta(minutes=5),
                retry_policy=RetryPolicy(maximum_attempts=3)
            )

            workflow.logger.info(
                f"✅ Budgets transferred successfully | "
                f"total=₹{transfer_result['total']}"
            )

            return {
                "status": "approved",
                "transferred_amount": transfer_result["total"],
                "iterations": self.spg_iteration
            }

        except Exception as e:
            workflow.logger.error(f"💥 Cross-util workflow error: {str(e)}", exc_info=True)
            return {"status": "error", "reason": str(e)}

    # ========== Signals ==========

    @workflow.signal
    def request_created(self, request_id: str):
        """User created cross-util request in UI."""
        self.request_id = UUID(request_id)
        self.cross_util_request_created = True
        workflow.logger.info(f"📨 Signal: Request created | id={request_id}")

    @workflow.signal
    def hod_decision(self, approved: bool, total: str, reason: str = ""):
        """HOD approved/rejected (with edits)."""
        self.hod_decision = {
            "approved": approved,
            "total": total,
            "reason": reason,
            "timestamp": workflow.now()
        }
        workflow.logger.info(f"📨 Signal: HOD decision | approved={approved} | total={total}")

    @workflow.signal
    def spg_allocated(self, allocations: List[Dict]):
        """SPG allocated budget sources."""
        self.spg_allocations = allocations
        workflow.logger.info(f"📨 Signal: SPG allocated | count={len(allocations)}")

    @workflow.signal
    def source_hod_response(self, allocation_id: str, approved: bool, amount: str):
        """Source HOD approved/rejected their allocation."""
        self.source_hod_responses[allocation_id] = {
            "approved": approved,
            "amount": amount,
            "timestamp": workflow.now()
        }
        workflow.logger.info(
            f"📨 Signal: Source HOD response | "
            f"allocation={allocation_id} | "
            f"approved={approved} | "
            f"amount={amount}"
        )

    @workflow.signal
    def spg_final_decision(self, approved: bool):
        """SPG final approval/rejection."""
        self.spg_final_approved = approved
        workflow.logger.info(f"📨 Signal: SPG final decision | approved={approved}")

    # ========== Queries ==========

    @workflow.query
    def get_status(self) -> Dict[str, Any]:
        """Query current workflow status."""
        return {
            "request_id": str(self.request_id) if self.request_id else None,
            "request_created": self.cross_util_request_created,
            "request_type": self.request_type,
            "hod_decision": self.hod_decision,
            "spg_allocations_count": len(self.spg_allocations),
            "source_hod_responses_count": len(self.source_hod_responses),
            "spg_final_approved": self.spg_final_approved,
            "spg_iteration": self.spg_iteration
        }
