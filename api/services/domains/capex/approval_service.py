"""
CapEx Approval Service - Handles approval workflow logic
"""

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from api.entities.assistants.approval import (
    Approval,
    ApprovalAudit,
    ApprovalComment,
    ApprovalLevel,
    ApprovalStatus,
    ApprovalTemplate,
    ApprovalWorkflow,
)
from api.entities.assistants.capex import CapExProposal
from api.entities.core.user import User

logger = logging.getLogger(__name__)


class ApprovalService:
    """Service for managing approval workflows"""

    def __init__(self, db: Session):
        self.db = db

    def create_workflow_template(
        self, template_data: Dict[str, Any]
    ) -> ApprovalTemplate:
        """Create a new approval workflow template"""
        template = ApprovalTemplate(**template_data)
        self.db.add(template)
        self.db.commit()
        self.db.refresh(template)

        logger.info(f"Created approval template: {template.name}")
        return template

    def get_applicable_workflow(
        self, proposal: CapExProposal
    ) -> Optional[ApprovalWorkflow]:
        """Find the most applicable workflow for a proposal"""
        query = self.db.query(ApprovalWorkflow).filter(
            ApprovalWorkflow.account_id == proposal.account_id,
            ApprovalWorkflow.is_active == True,
            ApprovalWorkflow.min_amount <= proposal.estimated_cost,
        )  # Check max amount
        query = query.filter(
            or_(
                ApprovalWorkflow.max_amount.is_(None),
                ApprovalWorkflow.max_amount >= proposal.estimated_cost,
            )
        )  # Check department if specified
        if proposal.department:
            query = query.filter(
                or_(
                    ApprovalWorkflow.department.is_(None),
                    ApprovalWorkflow.department == proposal.department,
                )
            )  # Get the most specific workflow (highest min_amount)
        workflow = query.order_by(ApprovalWorkflow.min_amount.desc()).first()

        if not workflow:  # Create default workflow
            workflow = self._create_default_workflow(
                proposal.account_id, proposal.organization_id
            )

        return workflow

    def initiate_approval_process(
        self, proposal: CapExProposal, user: User
    ) -> List[Approval]:
        """Start the approval process for a proposal"""
        workflow = self.get_applicable_workflow(proposal)

        if not workflow:
            raise ValueError("No applicable approval workflow found")

        approvals = []
        approval_levels = workflow.approval_levels

        for step_order, level_config in enumerate(approval_levels):
            approval = Approval(
                proposal_id=proposal.id,
                workflow_id=workflow.id,
                level=ApprovalLevel(level_config["level"]),
                step_order=step_order,
                approver_email=level_config["approver_email"],
                approver_name=level_config["approver_name"],
                approver_id=level_config.get("approver_id"),
                account_id=proposal.account_id,
                organization_id=proposal.organization_id,
                created_by=user.id,
            )

            self.db.add(approval)
            approvals.append(approval)  # Update proposal status
        proposal.status = "pending_approval"
        proposal.submitted_at = datetime.utcnow()
        proposal.submitted_by = user.id

        self.db.commit()  # Create audit entry
        self._create_audit_entry(
            approvals[0].id if approvals else None,
            user.id,
            "initiated",
            None,
            "pending",
            {"proposal_id": str(proposal.id), "workflow_id": str(workflow.id)},
        )  # Send notifications for first approval level
        if approvals and not workflow.parallel_approvals:
            self._send_approval_notification(approvals[0])
        elif approvals and workflow.parallel_approvals:
            for approval in approvals:
                self._send_approval_notification(approval)

        logger.info(
            f"Initiated approval process for proposal {proposal.id} with {len(approvals)} steps"
        )
        return approvals

    def process_approval_decision(
        self, approval_id: str, decision: str, user: User, notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """Process an approval decision"""
        approval = (
            self.db.query(Approval)
            .filter(Approval.id == approval_id, Approval.account_id == user.account_id)
            .first()
        )

        if not approval:
            raise ValueError("Approval not found")

        if approval.status != ApprovalStatus.PENDING:
            raise ValueError(
                f"Approval already processed with status: {approval.status}"
            )  # Validate approver
        if approval.approver_id and approval.approver_id != user.id:
            raise ValueError("User not authorized to make this approval decision")

        old_status = approval.status.value  # Update approval
        if decision.lower() == "approve":
            approval.status = ApprovalStatus.APPROVED
        elif decision.lower() == "reject":
            approval.status = ApprovalStatus.REJECTED
        elif decision.lower() == "return":
            approval.status = ApprovalStatus.RETURNED
        else:
            raise ValueError(
                "Invalid decision. Must be 'approve', 'reject', or 'return'"
            )

        approval.approved_at = datetime.utcnow()
        approval.decision_notes = notes
        approval.approver_id = user.id  # In case it wasn't set  # Create audit entry
        self._create_audit_entry(
            approval.id,
            user.id,
            f"decision_{decision.lower()}",
            old_status,
            approval.status.value,
            {"notes": notes},
        )  # Check if proposal can proceed
        proposal_status = self._check_proposal_status(approval.proposal_id)

        self.db.commit()

        logger.info(
            f"Processed approval decision: {decision} for approval {approval_id}"
        )

        return {
            "approval_id": approval_id,
            "decision": decision,
            "proposal_status": proposal_status,
            "next_actions": self._get_next_actions(approval.proposal_id),
        }

    def _check_proposal_status(self, proposal_id: str) -> str:
        """Check and update the overall proposal status"""
        approvals = (
            self.db.query(Approval).filter(Approval.proposal_id == proposal_id).all()
        )

        proposal = (
            self.db.query(CapExProposal).filter(CapExProposal.id == proposal_id).first()
        )

        if not proposal:
            return "not_found"  # Count statuses
        pending_count = sum(1 for a in approvals if a.status == ApprovalStatus.PENDING)
        approved_count = sum(
            1 for a in approvals if a.status == ApprovalStatus.APPROVED
        )
        rejected_count = sum(
            1 for a in approvals if a.status == ApprovalStatus.REJECTED
        )
        returned_count = sum(
            1 for a in approvals if a.status == ApprovalStatus.RETURNED
        )  # Determine overall status
        if rejected_count > 0:
            proposal.status = "rejected"
        elif returned_count > 0:
            proposal.status = "returned_for_revision"
        elif pending_count == 0 and approved_count > 0:
            proposal.status = "approved"
        elif pending_count > 0:
            proposal.status = (
                "pending_approval"  # Send next approval notifications if needed
            )
        if proposal.status == "pending_approval":
            self._send_next_approval_notifications(proposal_id)

        return proposal.status

    def _send_next_approval_notifications(self, proposal_id: str):
        """Send notifications for the next pending approvals"""
        pending_approvals = (
            self.db.query(Approval)
            .filter(
                Approval.proposal_id == proposal_id,
                Approval.status == ApprovalStatus.PENDING,
            )
            .order_by(Approval.step_order)
            .all()
        )

        if (
            pending_approvals
        ):  # Get the workflow to check if parallel approvals are allowed
            workflow = (
                self.db.query(ApprovalWorkflow)
                .filter(ApprovalWorkflow.id == pending_approvals[0].workflow_id)
                .first()
            )

            if (
                workflow and workflow.parallel_approvals
            ):  # Send to all pending approvers
                for approval in pending_approvals:
                    self._send_approval_notification(approval)
            else:  # Send to next approver in sequence
                next_step = min(a.step_order for a in pending_approvals)
                next_approvals = [
                    a for a in pending_approvals if a.step_order == next_step
                ]
                for approval in next_approvals:
                    self._send_approval_notification(approval)

    def _send_approval_notification(self, approval: Approval):
        """Send approval notification (placeholder for actual implementation)"""  # TODO: Implement actual notification sending (email, Slack, etc.)
        logger.info(
            f"Would send approval notification to {approval.approver_email} for approval {approval.id}"
        )

        approval.notification_sent_at = datetime.utcnow()

    def get_pending_approvals(self, user: User) -> List[Dict[str, Any]]:
        """Get pending approvals for a user"""
        approvals = (
            self.db.query(Approval)
            .join(CapExProposal)
            .filter(
                Approval.account_id == user.account_id,
                or_(
                    Approval.approver_id == user.id,
                    Approval.approver_email == user.email,
                ),
                Approval.status == ApprovalStatus.PENDING,
            )
            .all()
        )

        result = []
        for approval in approvals:
            proposal = (
                self.db.query(CapExProposal)
                .filter(CapExProposal.id == approval.proposal_id)
                .first()
            )

            result.append(
                {
                    "approval_id": str(approval.id),
                    "proposal_id": str(approval.proposal_id),
                    "proposal_title": proposal.project_name if proposal else "Unknown",
                    "estimated_cost": float(proposal.estimated_cost) if proposal else 0,
                    "level": approval.level.value,
                    "step_order": approval.step_order,
                    "created_at": approval.created_at.isoformat(),
                    "days_pending": (datetime.utcnow() - approval.created_at).days,
                }
            )

        return result

    def _create_default_workflow(
        self, account_id: str, organization_id: str
    ) -> ApprovalWorkflow:
        """Create a default approval workflow"""
        workflow = ApprovalWorkflow(
            name="Default CapEx Approval",
            description="Default approval workflow for CapEx proposals",
            min_amount=0,
            max_amount=None,
            approval_levels=[
                {
                    "level": "manager",
                    "approver_email": "manager@company.com",
                    "approver_name": "Manager",
                },
                {
                    "level": "director",
                    "approver_email": "director@company.com",
                    "approver_name": "Director",
                },
            ],
            escalation_hours=72,
            account_id=account_id,
            organization_id=organization_id,
        )

        self.db.add(workflow)
        self.db.commit()
        self.db.refresh(workflow)

        return workflow

    def _create_audit_entry(
        self,
        approval_id: Optional[str],
        user_id: str,
        action: str,
        old_status: Optional[str],
        new_status: Optional[str],
        details: Optional[Dict[str, Any]] = None,
    ):
        """Create an audit trail entry"""
        audit = ApprovalAudit(
            approval_id=approval_id,
            user_id=user_id,
            action=action,
            old_status=old_status,
            new_status=new_status,
            details=details,
        )

        self.db.add(audit)

    def _get_next_actions(self, proposal_id: str) -> List[str]:
        """Get possible next actions for a proposal"""
        proposal = (
            self.db.query(CapExProposal).filter(CapExProposal.id == proposal_id).first()
        )

        if not proposal:
            return []

        if proposal.status == "approved":
            return ["execute", "archive"]
        elif proposal.status == "rejected":
            return ["revise", "archive"]
        elif proposal.status == "returned_for_revision":
            return ["revise", "cancel"]
        elif proposal.status == "pending_approval":
            return ["cancel", "escalate"]

        return []
