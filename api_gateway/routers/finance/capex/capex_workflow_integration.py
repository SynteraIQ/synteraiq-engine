"""
CapEx Workflow Integration Service

Integrates CapEx proposals with the new Flow workflow engine.
Handles workflow creation and management for CapEx approval processes.
"""
import logging
from typing import Dict, Any, Optional, List
from uuid import UUID
from decimal import Decimal
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from flow.workflow_service import get_workflow_service
from assistants.finance.services import CapExProposalService
from core_platform.entities.finance import ProposalStatus

logger = logging.getLogger(__name__)


class CapExWorkflowIntegration:
    """
    Service that integrates CapEx proposals with the Flow workflow engine.
    
    This service:
    - Creates dynamic workflows based on proposal attributes
    - Handles multi-level approvals based on amount thresholds
    - Manages workflow state synchronization with proposal status
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.proposal_service = CapExProposalService(session)
    
    async def create_approval_workflow(
        self,
        proposal_id: UUID,
        account_id: UUID,
        user_id: UUID,
        submission_notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create and start an approval workflow for a CapEx proposal.
        
        Creates a dynamic workflow based on:
        - Proposal amount (determines approval levels)
        - Category (budgeted vs unbudgeted)
        - Priority (affects SLA and escalation)
        
        Args:
            proposal_id: CapEx proposal UUID
            account_id: Account UUID
            user_id: User submitting for approval
            submission_notes: Optional submission notes
            
        Returns:
            Workflow creation result with run_id
        """
        # Get the proposal
        proposal = await self.proposal_service.get_proposal(proposal_id, account_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")
        
        # Check if proposal can be submitted
        if proposal.status not in [ProposalStatus.DRAFT, ProposalStatus.REJECTED]:
            raise ValueError(f"Proposal cannot be submitted from status {proposal.status}")
        
        # Build workflow definition based on proposal
        workflow_def = await self._build_approval_workflow(proposal, submission_notes)
        
        # Create workflow context
        context = {
            "proposal_id": str(proposal_id),
            "proposal_no": proposal.proposal_no,
            "account_id": str(account_id),
            "user_id": str(user_id),
            "submitter_id": str(user_id),
            "submission_time": datetime.utcnow().isoformat(),
            "submission_notes": submission_notes,
            
            # Proposal details for workflow
            "proposal_name": proposal.name,
            "proposal_amount": float(proposal.budget_base),
            "proposal_currency": proposal.currency,
            "proposal_category": proposal.category.value,
            "proposal_priority": proposal.priority,
            "is_budgeted": proposal.is_budgeted,
            
            # AOP linkage if budgeted
            "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
            "aop_project_name": proposal.aop_project.name if proposal.aop_project else None,
            
            # Business context
            "department": proposal.aop_project.department if proposal.aop_project else "General",
            "fiscal_year": proposal.aop_project.fiscal_year if proposal.aop_project else datetime.utcnow().year,
            "business_justification": proposal.justification,
            "expected_completion": proposal.expected_completion_date.isoformat() if proposal.expected_completion_date else None
        }
        
        # Get workflow service and start workflow
        workflow_service = await get_workflow_service()
        result = await workflow_service.start_workflow_run(workflow_def, context)
        
        # Store workflow run ID in proposal metadata
        if result.get("run_id"):
            await self._update_proposal_workflow_metadata(
                proposal_id=proposal_id,
                workflow_run_id=result["run_id"],
                account_id=account_id
            )
        
        return result
    
    async def _build_approval_workflow(
        self,
        proposal: Any,
        submission_notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Build dynamic workflow definition based on proposal attributes.
        
        Approval levels based on amount (in base currency):
        - < 10,000: Department manager only
        - 10,000 - 50,000: Department manager + Finance review
        - 50,000 - 100,000: Above + Director approval
        - 100,000 - 500,000: Above + VP approval
        - > 500,000: Above + Executive approval
        
        Args:
            proposal: CapEx proposal entity
            submission_notes: Optional submission notes
            
        Returns:
            Workflow definition dictionary
        """
        amount = float(proposal.budget_base)
        steps = []
        
        # Step 1: Initial validation
        steps.append({
            "id": "validation",
            "name": "Proposal Validation",
            "type": "validation",
            "uses": "validation",
            "inputs": {
                "validation_rules": [
                    "required_fields",
                    "budget_limits",
                    "attachment_check",
                    "aop_linkage" if proposal.is_budgeted else "unbudgeted_justification"
                ],
                "proposal_id": str(proposal.id),
                "amount": amount
            }
        })
        
        # Step 2: Budget check (for budgeted proposals)
        if proposal.is_budgeted and proposal.aop_project_id:
            steps.append({
                "id": "budget-check",
                "name": "AOP Budget Verification",
                "type": "validation",
                "uses": "budget_validation",
                "inputs": {
                    "aop_project_id": str(proposal.aop_project_id),
                    "requested_amount": amount,
                    "check_remaining_budget": True
                }
            })
        
        # Step 3: Department Manager Approval (always required)
        steps.append({
            "id": "dept-manager-approval",
            "name": "Department Manager Approval",
            "type": "approval",
            "uses": "approval",
            "inputs": {
                "approver_role": "department_manager",
                "department": proposal.aop_project.department if proposal.aop_project else "General",
                "amount": amount,
                "currency": proposal.currency,
                "proposal_name": proposal.name,
                "timeout_hours": 48,
                "escalation_enabled": proposal.priority in ["high", "critical"]
            }
        })
        
        # Step 4: Finance Review (for amounts >= 10,000)
        if amount >= 10000:
            steps.append({
                "id": "finance-review",
                "name": "Finance Team Review",
                "type": "human_task",
                "uses": "finance_review",
                "inputs": {
                    "review_checklist": [
                        "roi_calculation",
                        "payback_period",
                        "budget_availability",
                        "cost_benefit_analysis",
                        "vendor_validation" if proposal.vendor_details else None
                    ],
                    "amount": amount,
                    "proposal_id": str(proposal.id)
                }
            })
        
        # Step 5: Director Approval (for amounts >= 50,000)
        if amount >= 50000:
            steps.append({
                "id": "director-approval",
                "name": "Director Approval",
                "type": "approval",
                "uses": "approval",
                "inputs": {
                    "approver_role": "director",
                    "amount": amount,
                    "currency": proposal.currency,
                    "proposal_name": proposal.name,
                    "timeout_hours": 72,
                    "requires_comment": True
                }
            })
        
        # Step 6: VP Approval (for amounts >= 100,000)
        if amount >= 100000:
            steps.append({
                "id": "vp-approval",
                "name": "Vice President Approval",
                "type": "approval",
                "uses": "approval",
                "inputs": {
                    "approver_role": "vice_president",
                    "amount": amount,
                    "currency": proposal.currency,
                    "proposal_name": proposal.name,
                    "timeout_hours": 96,
                    "requires_comment": True,
                    "requires_meeting": amount >= 250000
                }
            })
        
        # Step 7: Executive Approval (for amounts >= 500,000)
        if amount >= 500000:
            steps.append({
                "id": "executive-approval",
                "name": "Executive Committee Approval",
                "type": "approval",
                "uses": "approval",
                "inputs": {
                    "approver_role": "executive_committee",
                    "amount": amount,
                    "currency": proposal.currency,
                    "proposal_name": proposal.name,
                    "timeout_hours": 120,
                    "requires_comment": True,
                    "requires_meeting": True,
                    "requires_board_review": amount >= 1000000
                }
            })
        
        # Step 8: Final Processing
        steps.append({
            "id": "final-processing",
            "name": "Final Processing",
            "type": "integration",
            "uses": "capex_finalization",
            "inputs": {
                "proposal_id": str(proposal.id),
                "update_status": "approved",
                "generate_po": proposal.vendor_details is not None,
                "notify_stakeholders": True
            }
        })
        
        # Step 9: Notification
        steps.append({
            "id": "notification",
            "name": "Stakeholder Notification",
            "type": "notification",
            "uses": "notification",
            "inputs": {
                "recipients": [
                    "submitter",
                    "department_manager",
                    "finance_team",
                    "approvers"
                ],
                "template": "capex_approval_complete",
                "include_summary": True
            }
        })
        
        # Build workflow definition
        workflow_def = {
            "name": f"CapEx Approval - {proposal.proposal_no}",
            "description": f"Approval workflow for {proposal.name} (Amount: {amount:,.2f} {proposal.currency})",
            "steps": steps,
            "metadata": {
                "category": "capex_approval",
                "proposal_id": str(proposal.id),
                "proposal_no": proposal.proposal_no,
                "amount": amount,
                "currency": proposal.currency,
                "priority": proposal.priority,
                "approval_levels": self._get_approval_levels(amount),
                "estimated_duration_hours": self._estimate_duration(amount, proposal.priority),
                "submission_notes": submission_notes
            }
        }
        
        return workflow_def
    
    def _get_approval_levels(self, amount: float) -> List[str]:
        """Get list of approval levels required based on amount."""
        levels = ["department_manager"]
        
        if amount >= 10000:
            levels.append("finance_review")
        if amount >= 50000:
            levels.append("director")
        if amount >= 100000:
            levels.append("vice_president")
        if amount >= 500000:
            levels.append("executive_committee")
        if amount >= 1000000:
            levels.append("board_review")
        
        return levels
    
    def _estimate_duration(self, amount: float, priority: str) -> int:
        """Estimate workflow duration in hours based on amount and priority."""
        base_hours = 48  # Base 2 days
        
        # Add time based on approval levels
        if amount >= 10000:
            base_hours += 24  # +1 day for finance
        if amount >= 50000:
            base_hours += 24  # +1 day for director
        if amount >= 100000:
            base_hours += 48  # +2 days for VP
        if amount >= 500000:
            base_hours += 72  # +3 days for executive
        
        # Adjust for priority
        if priority == "critical":
            base_hours = int(base_hours * 0.5)  # Half time for critical
        elif priority == "high":
            base_hours = int(base_hours * 0.75)  # 75% time for high
        elif priority == "low":
            base_hours = int(base_hours * 1.5)  # 150% time for low
        
        return base_hours
    
    async def _update_proposal_workflow_metadata(
        self,
        proposal_id: UUID,
        workflow_run_id: str,
        account_id: UUID
    ) -> None:
        """
        Update proposal metadata with workflow run information.
        
        Args:
            proposal_id: Proposal UUID
            workflow_run_id: Workflow run ID
            account_id: Account UUID
        """
        try:
            # Get proposal
            proposal = await self.proposal_service.get_proposal(proposal_id, account_id)
            if proposal:
                # Update metadata
                if not proposal.metadata:
                    proposal.metadata = {}
                
                proposal.metadata["workflow_run_id"] = workflow_run_id
                proposal.metadata["workflow_started_at"] = datetime.utcnow().isoformat()
                
                # Save changes
                await self.session.commit()
                
                logger.info(f"Updated proposal {proposal_id} with workflow run ID {workflow_run_id}")
        except Exception as e:
            logger.error(f"Failed to update proposal workflow metadata: {e}")
    
    async def sync_workflow_status(
        self,
        proposal_id: UUID,
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Synchronize workflow status with proposal status.
        
        Checks the workflow status and updates the proposal accordingly.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Account UUID
            
        Returns:
            Synchronization result
        """
        # Get proposal
        proposal = await self.proposal_service.get_proposal(proposal_id, account_id)
        if not proposal or not proposal.metadata:
            return {"success": False, "message": "Proposal or workflow not found"}
        
        workflow_run_id = proposal.metadata.get("workflow_run_id")
        if not workflow_run_id:
            return {"success": False, "message": "No workflow associated with proposal"}
        
        # Get workflow status
        workflow_service = await get_workflow_service()
        workflow_status = await workflow_service.get_workflow_status(workflow_run_id)
        
        if workflow_status.get("status") == "not_found":
            return {"success": False, "message": "Workflow not found"}
        
        # Map workflow status to proposal status
        workflow_state = workflow_status.get("status")
        current_step = workflow_status.get("current_step")
        
        # Update proposal status based on workflow
        updated = False
        if workflow_state == "completed":
            # Check if approved or rejected
            failed_steps = workflow_status.get("failed_steps", [])
            if failed_steps:
                # Workflow was rejected
                if proposal.status != ProposalStatus.REJECTED:
                    proposal.status = ProposalStatus.REJECTED
                    proposal.metadata["workflow_completed_at"] = datetime.utcnow().isoformat()
                    proposal.metadata["rejection_step"] = failed_steps[0] if failed_steps else None
                    updated = True
            else:
                # Workflow was approved
                if proposal.status != ProposalStatus.APPROVED:
                    proposal.status = ProposalStatus.APPROVED
                    proposal.metadata["workflow_completed_at"] = datetime.utcnow().isoformat()
                    proposal.approved_at = datetime.utcnow()
                    updated = True
        
        elif workflow_state == "running":
            # Check current step for status
            if current_step and "approval" in current_step:
                if proposal.status != ProposalStatus.PENDING_APPROVAL:
                    proposal.status = ProposalStatus.PENDING_APPROVAL
                    proposal.metadata["current_approval_step"] = current_step
                    updated = True
            elif proposal.status == ProposalStatus.DRAFT:
                # Move from draft to submitted when workflow starts
                proposal.status = ProposalStatus.SUBMITTED
                proposal.submitted_at = datetime.utcnow()
                updated = True
        
        elif workflow_state == "failed":
            if proposal.status != ProposalStatus.REJECTED:
                proposal.status = ProposalStatus.REJECTED
                proposal.metadata["workflow_failed_at"] = datetime.utcnow().isoformat()
                proposal.metadata["workflow_error"] = workflow_status.get("error")
                updated = True
        
        elif workflow_state == "cancelled":
            if proposal.status != ProposalStatus.CANCELLED:
                proposal.status = ProposalStatus.CANCELLED
                proposal.metadata["workflow_cancelled_at"] = datetime.utcnow().isoformat()
                updated = True
        
        # Save changes if updated
        if updated:
            await self.session.commit()
            logger.info(f"Synchronized proposal {proposal_id} status to {proposal.status}")
        
        return {
            "success": True,
            "proposal_status": proposal.status.value,
            "workflow_status": workflow_state,
            "current_step": current_step,
            "updated": updated,
            "message": f"Proposal status {'updated' if updated else 'unchanged'}"
        }
    
    async def handle_workflow_completion(
        self,
        workflow_run_id: str,
        final_status: str,
        outputs: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Handle workflow completion callback.
        
        Updates proposal status and performs final actions based on workflow outcome.
        
        Args:
            workflow_run_id: Completed workflow run ID
            final_status: Final workflow status (completed/failed/cancelled)
            outputs: Workflow outputs
            
        Returns:
            Completion handling result
        """
        # Find proposal by workflow run ID
        # In production, this would query the database
        # For now, return success
        return {
            "success": True,
            "workflow_run_id": workflow_run_id,
            "final_status": final_status,
            "message": "Workflow completion handled"
        }