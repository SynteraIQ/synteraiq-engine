"""
Cross-Utilization Workflow Preview Service

Generates workflow preview at different stages of the cross-utilization process.
Shows user what steps will execute and who the approvers are.
"""

from typing import Dict, List, Optional, Any
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex import (
    CrossUtilizationRequestRepository,
    CrossUtilizationAllocationRepository
)
from core_platform.services.finance.capex.workflow.cross_util_workflow_generator import CrossUtilWorkflowGenerator
from core_platform.entities.finance.capex.cross_utilization_request import CrossUtilizationRequest
from core_platform.exceptions import ResourceNotFoundException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class CrossUtilPreviewService:
    """
    Generates workflow preview for cross-utilization requests.

    Preview shows:
    - What steps will execute
    - Who the approvers are (if known)
    - Current status of each step
    - Estimated timeline

    Preview updates as workflow progresses:
    - After initiation: Shows estimated flow
    - After HOD approval: Reveals actual donor HODs
    - After SPG allocation: Shows final donor HOD list
    - During execution: Shows real-time progress
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.request_repo = CrossUtilizationRequestRepository(session)
        self.allocation_repo = CrossUtilizationAllocationRepository(session)
        self.workflow_generator = CrossUtilWorkflowGenerator(session)

    async def generate_preview(
        self,
        request_id: UUID,
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Generate workflow preview for a cross-util request.

        Args:
            request_id: CrossUtilizationRequest ID
            account_id: Account ID

        Returns:
            Preview with steps, approvers, and current status
        """
        logger.info(f"🔍 Generating workflow preview for request {request_id}")

        # Get request
        request = await self.request_repo.get_by_id(request_id)
        if not request:
            raise ResourceNotFoundException(f"CrossUtilizationRequest {request_id} not found")

        # Get allocations (may be empty if just initiated)
        allocations = await self.allocation_repo.find_by_request(request_id)

        # Determine preview stage
        stage = self._determine_stage(request, allocations)

        logger.info(f"📊 Preview stage: {stage}")

        # Generate preview based on stage
        if stage == "initiated":
            preview = await self._preview_after_initiation(request, account_id)
        elif stage == "hod_approved_full":
            preview = await self._preview_after_hod_full_allocation(request, account_id, allocations)
        elif stage == "hod_approved_partial":
            preview = await self._preview_after_hod_partial_allocation(request, account_id, allocations)
        elif stage == "spg_allocated":
            preview = await self._preview_after_spg_allocation(request, account_id, allocations)
        elif stage == "donor_hod_in_progress":
            preview = await self._preview_during_donor_hod_approvals(request, account_id, allocations)
        elif stage == "completed":
            preview = await self._preview_completed(request, account_id, allocations)
        else:
            # Fallback to basic preview
            preview = await self._preview_basic(request, account_id)

        return preview

    def _determine_stage(
        self,
        request: CrossUtilizationRequest,
        allocations: List
    ) -> str:
        """
        Determine which stage the request is at.

        Returns:
            Stage identifier string
        """
        status = request.status

        if status == "draft" or status == "submitted":
            return "initiated"

        if status == "allocated":
            # Check if HOD allocated full amount
            if request.total_allocated >= request.requested_amount:
                return "hod_approved_full"
            else:
                return "hod_approved_partial"

        if status == "pending_spg":
            return "hod_approved_partial"

        if status == "spg_allocated":
            return "spg_allocated"

        if status == "pending_donor_hod":
            return "donor_hod_in_progress"

        if status == "approved" or status == "transferred" or status == "completed":
            return "completed"

        return "unknown"

    async def _preview_after_initiation(
        self,
        request: CrossUtilizationRequest,
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Preview shown right after user submits cross-util request.

        Shows:
        - Submission step (completed)
        - Initiator HOD step (pending, with actual approver)
        - Donor HOD steps (placeholder - "will be determined")
        - Senior approval (estimated based on amount)
        - Standard approval chain (placeholder)
        """
        # Generate workflow from matrix
        workflow = await self.workflow_generator.generate_workflow(
            request_id=request.id,
            account_id=account_id
        )

        steps = [
            {
                "step_number": 1,
                "step_type": "submission",
                "step_name": "Your Submission",
                "status": "completed",
                "completed_at": request.created_at.isoformat() if request.created_at else None,
                "completed_by": "You"
            }
        ]

        # Add generated steps with adjusted numbering
        for i, step in enumerate(workflow["steps"], start=2):
            step["step_number"] = i

            # Mark donor HOD as placeholder
            if step["step_type"] == "donor_hod":
                step["note"] = "Exact approvers will be determined after HOD reviews"
                step["approver_name"] = "To be determined"

            steps.append(step)

        # Add standard approval chain placeholder
        steps.append({
            "step_number": len(steps) + 1,
            "step_type": "approval_chain",
            "step_name": "Standard Proposal Approval Chain",
            "status": "pending",
            "description": "Continue with regular proposal approvals as per approval matrix",
            "note": "These approvals are for the main proposal, not the cross-utilization"
        })

        return {
            "request_id": str(request.id),
            "status": request.status,
            "proposal_amount": f"₹{request.requested_amount:,.2f}",
            "current_step": 1,
            "workflow_preview": {
                "total_estimated_steps": len(steps),
                "estimated_duration": "7-14 business days",
                "steps": steps,
                "important_notes": [
                    "Donor HOD approval steps will be finalized after your HOD reviews",
                    "If any donor HOD rejects, the entire cross-utilization request will be cancelled",
                    f"Senior leadership approval is required based on cross-util amount (₹{request.requested_amount:,.2f})"
                ]
            }
        }

    async def _preview_after_hod_full_allocation(
        self,
        request: CrossUtilizationRequest,
        account_id: UUID,
        allocations: List
    ) -> Dict[str, Any]:
        """
        Preview after initiator HOD approved with full allocation.

        Shows:
        - Submission (completed)
        - HOD approval (completed)
        - SPG step (skipped - full amount allocated)
        - Donor HOD steps (now revealed with actual approvers)
        - Senior approval (pending)
        """
        # Generate base workflow
        workflow = await self.workflow_generator.generate_workflow(
            request_id=request.id,
            account_id=account_id
        )

        # Generate actual donor HOD steps
        donor_hod_steps = await self.workflow_generator.generate_donor_hod_steps(
            request_id=request.id,
            account_id=account_id
        )

        steps = [
            {
                "step_number": 1,
                "status": "completed",
                "completed_at": request.created_at.isoformat() if request.created_at else None
            },
            {
                "step_number": 2,
                "step_name": "Initiator HOD Approval",
                "status": "completed",
                "completed_at": request.approved_by_initiator_hod_at.isoformat() if request.approved_by_initiator_hod_at else None,
                "decision": "Approved",
                "total_allocated": f"₹{request.total_allocated:,.2f}",
                "note": "HOD allocated full amount, SPG step not needed"
            }
        ]

        # SPG step - mark as skipped
        spg_step = next((s for s in workflow["steps"] if s["step_type"] == "spg_allocation"), None)
        if spg_step:
            steps.append({
                **spg_step,
                "step_number": 3,
                "status": "skipped",
                "skip_reason": f"HOD allocated full amount (₹{request.total_allocated:,.2f}), SPG allocation not needed"
            })

        # Donor HOD steps - now with actual approvers
        steps.append({
            "step_number": 4,
            "step_name": "Donor HOD Approvals",
            "step_type": "donor_hod_group",
            "status": "in_progress",
            "parallel_execution": True,
            "substeps": donor_hod_steps,
            "progress": f"0 of {len(donor_hod_steps)} approved"
        })

        # Senior approval
        senior_step = next((s for s in workflow["steps"] if s["step_type"] == "senior_approval"), None)
        if senior_step:
            steps.append({
                **senior_step,
                "step_number": 5,
                "will_activate_after": "All donor HODs approve"
            })

        return {
            "request_id": str(request.id),
            "status": request.status,
            "current_step": 4,
            "workflow_preview": {
                "total_steps": len(steps),
                "steps": steps
            }
        }

    async def _preview_after_hod_partial_allocation(
        self,
        request: CrossUtilizationRequest,
        account_id: UUID,
        allocations: List
    ) -> Dict[str, Any]:
        """
        Preview after initiator HOD approved with partial allocation.

        Shows:
        - SPG step is now active (needs to allocate remaining)
        - Donor HODs partially known (for HOD's allocations)
        """
        workflow = await self.workflow_generator.generate_workflow(
            request_id=request.id,
            account_id=account_id
        )

        shortfall = request.requested_amount - request.total_allocated

        steps = [
            {
                "step_number": 1,
                "status": "completed"
            },
            {
                "step_number": 2,
                "step_name": "Initiator HOD Approval",
                "status": "completed",
                "completed_at": request.approved_by_initiator_hod_at.isoformat() if request.approved_by_initiator_hod_at else None,
                "decision": "Approved with modifications",
                "total_allocated": f"₹{request.total_allocated:,.2f}",
                "shortfall_remaining": f"₹{shortfall:,.2f}"
            },
            {
                "step_number": 3,
                "step_name": "SPG Budget Allocation",
                "status": "in_progress",
                "description": f"SPG needs to allocate remaining ₹{shortfall:,.2f}",
                "shortfall_to_cover": f"₹{shortfall:,.2f}"
            },
            {
                "step_number": 4,
                "step_name": "Donor HOD Approvals",
                "status": "pending",
                "note": "Will include HODs for projects selected by both Initiator HOD and SPG"
            }
        ]

        return {
            "request_id": str(request.id),
            "status": request.status,
            "current_step": 3,
            "workflow_preview": {
                "total_steps": len(steps),
                "steps": steps
            }
        }

    async def _preview_after_spg_allocation(
        self,
        request: CrossUtilizationRequest,
        account_id: UUID,
        allocations: List
    ) -> Dict[str, Any]:
        """
        Preview after SPG allocated remaining budget.

        Shows:
        - Complete list of donor HODs (HOD + SPG allocations)
        """
        # Generate donor HOD steps with all allocations
        donor_hod_steps = await self.workflow_generator.generate_donor_hod_steps(
            request_id=request.id,
            account_id=account_id
        )

        workflow = await self.workflow_generator.generate_workflow(
            request_id=request.id,
            account_id=account_id
        )

        steps = [
            {"step_number": 1, "status": "completed"},
            {"step_number": 2, "status": "completed"},
            {"step_number": 3, "status": "completed", "step_name": "SPG Allocation"},
            {
                "step_number": 4,
                "step_name": "Donor HOD Approvals",
                "status": "in_progress",
                "parallel_execution": True,
                "substeps": donor_hod_steps,
                "progress": f"0 of {len(donor_hod_steps)} approved",
                "note": "All approvals happen in parallel"
            }
        ]

        # Add senior approval
        senior_step = next((s for s in workflow["steps"] if s["step_type"] == "senior_approval"), None)
        if senior_step:
            steps.append({
                **senior_step,
                "step_number": 5,
                "status": "pending",
                "will_activate_after": "All donor HODs approve"
            })

        return {
            "request_id": str(request.id),
            "status": request.status,
            "current_step": 4,
            "workflow_preview": {
                "total_steps": len(steps),
                "steps": steps
            }
        }

    async def _preview_during_donor_hod_approvals(
        self,
        request: CrossUtilizationRequest,
        account_id: UUID,
        allocations: List
    ) -> Dict[str, Any]:
        """
        Preview while donor HODs are approving.

        Shows real-time progress of parallel approvals.
        """
        # Get donor HOD steps with current status
        donor_hod_steps = await self.workflow_generator.generate_donor_hod_steps(
            request_id=request.id,
            account_id=account_id
        )

        # Update status based on allocation status
        approved_count = 0
        for step in donor_hod_steps:
            # Check if all allocations for this dept are approved
            allocation_ids = step.get("allocation_ids", [])
            all_approved = all(
                alloc.status == "approved"
                for alloc in allocations
                if str(alloc.id) in allocation_ids
            )

            if all_approved:
                step["status"] = "approved"
                approved_count += 1

        return {
            "request_id": str(request.id),
            "status": request.status,
            "current_step": 4,
            "workflow_preview": {
                "steps": [
                    {"step_number": 1, "status": "completed"},
                    {"step_number": 2, "status": "completed"},
                    {"step_number": 3, "status": "completed"},
                    {
                        "step_number": 4,
                        "step_name": "Donor HOD Approvals",
                        "status": "in_progress",
                        "substeps": donor_hod_steps,
                        "progress": f"{approved_count} of {len(donor_hod_steps)} approved"
                    }
                ]
            }
        }

    async def _preview_completed(
        self,
        request: CrossUtilizationRequest,
        account_id: UUID,
        allocations: List
    ) -> Dict[str, Any]:
        """
        Preview for completed workflow.
        """
        return {
            "request_id": str(request.id),
            "status": "completed",
            "workflow_preview": {
                "steps": [
                    {"step_number": 1, "status": "completed"},
                    {"step_number": 2, "status": "completed"},
                    {"step_number": 3, "status": "completed"},
                    {"step_number": 4, "status": "completed"},
                    {"step_number": 5, "status": "completed"}
                ],
                "completed_at": datetime.utcnow().isoformat()
            }
        }

    async def _preview_basic(
        self,
        request: CrossUtilizationRequest,
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Fallback basic preview.
        """
        workflow = await self.workflow_generator.generate_workflow(
            request_id=request.id,
            account_id=account_id
        )

        return {
            "request_id": str(request.id),
            "status": request.status,
            "workflow_preview": workflow
        }
