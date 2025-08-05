"""
Workflow Service V2

This service provides methods for managing the workflow v2 records
and integrating with the Temporal workflow engine.
"""

import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from uuid import UUID
import uuid

from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from apps.api.models.workflow import Workflow, Step, StepAction, WorkflowStatus, StepType, StepStatus, ActionType
from apps.api.models.capex import CapExProposal, CapExApprovalThreshold
from apps.api.db.database import get_db_session
from decimal import Decimal

logger = logging.getLogger(__name__)


class WorkflowService:
    """Service for managing workflow v2 records"""

    def __init__(self, db: Session):
        self.db = db

    def create_approval_steps(
        self,
        workflow_id: UUID,
        proposal_amount: float,
        account_id: UUID,
        organization_id: UUID
    ) -> List[Step]:
        """
        Create approval steps for a workflow based on the proposal amount and threshold configuration

        Args:
            workflow_id: The workflow ID
            proposal_amount: The amount of the proposal
            account_id: Account ID for tenant scoping
            organization_id: Organization ID for tenant scoping

        Returns:
            List of created Step objects
        """
        try:
            # Get applicable threshold
            threshold = self.db.query(CapExApprovalThreshold).filter(
                and_(
                    CapExApprovalThreshold.account_id == account_id,
                    CapExApprovalThreshold.organization_id == organization_id,
                    CapExApprovalThreshold.min_amount <= Decimal(str(proposal_amount)),
                    or_(
                        CapExApprovalThreshold.max_amount.is_(None),
                        CapExApprovalThreshold.max_amount >= Decimal(str(proposal_amount))
                    )
                )
            ).order_by(CapExApprovalThreshold.min_amount.desc()).first()

            steps = []

            if not threshold:
                logger.info(f"No threshold found for amount {proposal_amount}, using default approval steps")
                steps = self._create_default_approval_steps(workflow_id, proposal_amount)
            elif threshold.auto_approve:
                logger.info(f"Amount {proposal_amount} qualifies for auto-approval")
                # Update workflow status to auto-approved
                workflow = self.db.query(Workflow).filter(Workflow.id == workflow_id).first()
                if workflow:
                    workflow.status = WorkflowStatus.APPROVED
                    workflow.auto_approved = True
                    workflow.completed_at = datetime.utcnow()
                    workflow.total_steps = 0
                    self.db.commit()
                return []  # No steps needed for auto-approval
            else:
                # Create steps from threshold configuration
                approval_levels = threshold.required_approvals or []
                steps = self._create_steps_from_threshold(workflow_id, approval_levels)

            # Update workflow with total steps
            workflow = self.db.query(Workflow).filter(Workflow.id == workflow_id).first()
            if workflow:
                workflow.total_steps = len(steps)
                workflow.current_step_number = 1 if steps else 0
                workflow.status = WorkflowStatus.PENDING if steps else WorkflowStatus.APPROVED
                self.db.commit()

            return steps

        except Exception as e:
            logger.error(f"Error creating approval steps: {e}", exc_info=True)
            # Fallback to default steps
            return self._create_default_approval_steps(workflow_id, proposal_amount)

    def _create_default_approval_steps(self, workflow_id: UUID, amount: float) -> List[Step]:
        """Create default approval steps based on amount when no threshold is configured"""
        steps = []

        # Default rules matching existing hardcoded logic
        if amount <= 5000:
            # Auto-approve amounts <= $5K (return empty list)
            return []
        elif amount <= 10000:
            # Manager approval for $5K-$10K
            steps.append(self._create_step(workflow_id, 1, "Manager Approval", "Manager"))
        elif amount <= 20000:
            # Manager + Director for $10K-$20K
            steps.extend([
                self._create_step(workflow_id, 1, "Manager Approval", "Manager"),
                self._create_step(workflow_id, 2, "Director Approval", "Director")
            ])
        elif amount <= 100000:
            # Manager + Director + VP for $20K-$100K
            steps.extend([
                self._create_step(workflow_id, 1, "Manager Approval", "Manager"),
                self._create_step(workflow_id, 2, "Director Approval", "Director"),
                self._create_step(workflow_id, 3, "VP Approval", "VP")
            ])
        else:
            # All levels for amounts > $100K
            steps.extend([
                self._create_step(workflow_id, 1, "Manager Approval", "Manager"),
                self._create_step(workflow_id, 2, "Director Approval", "Director"),
                self._create_step(workflow_id, 3, "VP Approval", "VP"),
                self._create_step(workflow_id, 4, "Executive Approval", "Executive")
            ])

        # Add all steps to database
        for step in steps:
            self.db.add(step)

        self.db.commit()
        return steps

    def _create_steps_from_threshold(self, workflow_id: UUID, approval_levels: List[str]) -> List[Step]:
        """Create steps from threshold configuration"""
        steps = []

        for idx, level in enumerate(approval_levels):
            step = self._create_step(
                workflow_id,
                idx + 1,
                f"{level.title()} Approval",
                level.title()
            )
            steps.append(step)
            self.db.add(step)

        self.db.commit()
        return steps

    def _create_step(self, workflow_id: UUID, step_number: int, name: str, approver_role: str) -> Step:
        """Create a single approval step"""
        return Step(
            workflow_id=workflow_id,
            step_number=step_number,
            name=name,
            description=f"Requires approval from {approver_role}",
            step_type=StepType.APPROVAL,
            status=StepStatus.PENDING,
            config={
                "approver_role": approver_role,
                "required_approvers": 1,
                "allow_escalation": True
            },
            timeout_hours=72,  # Default 72 hours
            expires_at=datetime.utcnow() + timedelta(hours=72)
        )

    def update_workflow_status(
        self,
        workflow_id: UUID,
        status: WorkflowStatus,
        current_step: Optional[int] = None
    ) -> Optional[Workflow]:
        """Update workflow status"""
        try:
            workflow = self.db.query(Workflow).filter(Workflow.id == workflow_id).first()
            if workflow:
                workflow.status = status
                if current_step is not None:
                    workflow.current_step_number = current_step
                if status in [WorkflowStatus.APPROVED, WorkflowStatus.REJECTED, WorkflowStatus.CANCELLED]:
                    workflow.completed_at = datetime.utcnow()
                    workflow.is_active = False

                self.db.commit()
                return workflow
            return None
        except Exception as e:
            logger.error(f"Error updating workflow status: {e}", exc_info=True)
            return None

    def add_step_action(
        self,
        step_id: UUID,
        action_type: ActionType,
        actor_id: UUID,
        actor_name: str,
        actor_email: Optional[str] = None,
        actor_role: Optional[str] = None,
        comments: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None
    ) -> Optional[StepAction]:
        """Add an action to a step"""
        try:
            action = StepAction(
                step_id=step_id,
                action_type=action_type,
                actor_id=actor_id,
                actor_name=actor_name,
                actor_email=actor_email,
                actor_role=actor_role,
                comments=comments,
                data=data or {}
            )

            self.db.add(action)
            self.db.commit()
            self.db.refresh(action)

            return action
        except Exception as e:
            logger.error(f"Error adding step action: {e}", exc_info=True)
            return None

    def get_workflow_by_temporal_id(self, temporal_workflow_id: str) -> Optional[Workflow]:
        """Get workflow by Temporal workflow ID"""
        try:
            return self.db.query(Workflow).filter(
                Workflow.temporal_workflow_id == temporal_workflow_id
            ).first()
        except Exception as e:
            logger.error(f"Error getting workflow by temporal ID: {e}", exc_info=True)
            return None

    def get_pending_steps(self, workflow_id: UUID) -> List[Step]:
        """Get pending steps for a workflow"""
        try:
            return self.db.query(Step).filter(
                and_(
                    Step.workflow_id == workflow_id,
                    Step.status == StepStatus.PENDING
                )
            ).order_by(Step.step_number).all()
        except Exception as e:
            logger.error(f"Error getting pending steps: {e}", exc_info=True)
            return []


def get_workflow_service(db: Session = None) -> WorkflowService:
    """Get workflow service instance"""
    if db is None:
        db = get_db_session()
    return WorkflowService(db)
