"""
Service layer for workflow execution.

Handles starting workflow runs with proper definition resolution,
snapshot creation, and Temporal integration.
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.exceptions.business import ValidationException, BusinessException
from core_platform.utils.logging import (
    get_logger,
    LogEvent,
    log_workflow_event,
    log_audit_trail
)
from core_platform.entities.workflow import (
    WorkflowDefinition,
    WorkflowRun
)
from core_platform.repositories import (
    WorkflowDefinitionRepository,
    WorkflowRunRepository
)
from core_platform.repositories.workflow.step_run import StepRunRepository
from flow.core.models import WorkflowDefinition as WorkflowModel
from flow.temporal.workflows import DefinitionExecutorWorkflow

# Constants
DEFAULT_TIMEOUT_MINUTES = 10080  # 7 days
DEFAULT_TAT_HOURS = 48
DEFAULT_STEP_TIMEOUT_HOURS = 72
TEMPORAL_TASK_QUEUE = "workflow-execution-queue"


class WorkflowApprovalService:
    """Service for workflow approval operations."""

    def __init__(
        self,
        session: AsyncSession,
        temporal_client: Optional[TemporalClient] = None
    ):
        self.session = session
        # Store the client for lazy initialization
        self._temporal_client = temporal_client
        self._definition_repo = WorkflowDefinitionRepository(session)
        self._run_repo = WorkflowRunRepository(session)
        self._step_repo = StepRunRepository(session)

        # Initialize service logger
        self.logger = get_logger(__name__)

    @property
    def temporal_client(self):
        """Lazy-load the Temporal client when needed."""
        return self._temporal_client

    async def _ensure_temporal_client(self):
        """Ensure Temporal client is initialized."""
        if not self._temporal_client:
            from flow.temporal.client import get_temporal_client
            self._temporal_client = await get_temporal_client()
            self.logger.info("Temporal client initialized successfully")

    def get_service_name(self) -> str:
        """Required by BaseService"""
        return "WorkflowApprovalService"

    async def send_approval_decision(
        self,
        workflow_run_id: UUID,
        step_run_id: UUID,
        user_id: UUID,
        decision: str,
        comment: Optional[str] = None
    ) -> bool:
        """
        Send approval decision signal to Temporal workflow.

        Args:
            workflow_run_id: The workflow run to signal
            step_run_id: The step being approved/rejected
            user_id: The user making the decision
            decision: The decision (approved/rejected)
            comment: Optional comment

        Returns:
            True if signal sent successfully
        """
        # Validate workflow run exists
        workflow_run = await self._run_repo.get_by_id(workflow_run_id)

        if not workflow_run:
            self.logger.warning(
                f"Cannot send approval signal - workflow run {workflow_run_id} not found"
            )
            return False

        # Log the approval decision event
        log_workflow_event(
            event=LogEvent.WORKFLOW_APPROVAL_DECISION,
            message=f"Sending {decision} signal for step {step_run_id} in workflow {workflow_run_id}",
            workflow_run_id=workflow_run_id,
            user_id=str(user_id),
            extra={
                'step_run_id': str(step_run_id),
                'decision': decision,
                'comment': comment,
                'workflow_status': workflow_run.status
            }
        )

        # Ensure Temporal client is initialized
        await self._ensure_temporal_client()

        # If using Temporal, send approval decision signal
        if self._temporal_client:
            try:
                handle = self._temporal_client.get_workflow_handle(
                    workflow_id=str(workflow_run_id)
                )
                await handle.signal("approval_decision", {
                    "step_id": str(step_run_id),
                    "decision": decision,
                    "user_id": str(user_id),
                    "comment": comment,
                    "timestamp": datetime.utcnow().isoformat()
                })

                self.logger.info(
                    f"Successfully sent {decision} signal to Temporal workflow {workflow_run_id}"
                )

            except Exception as e:
                # Log but don't fail - workflow might not be in Temporal
                self.logger.warning(
                    f"Failed to send approval signal to Temporal: {e}",
                    extra={
                        'workflow_run_id': str(workflow_run_id),
                        'step_run_id': str(step_run_id),
                        'decision': decision,
                        'error': str(e)
                    }
                )
                # Return False to indicate signal wasn't sent
                return False
        else:
            self.logger.debug(
                "Temporal client not configured - approval decision not sent to workflow engine"
            )

        return True

    async def approve_workflow_step(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        comment: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Approve the current pending step in a workflow.

        This method:
        1. Finds the current pending step
        2. Marks it as approved
        3. Triggers the next step (if any)
        4. Updates proposal status when workflow completes

        Args:
            workflow_run_id: The workflow run ID
            user_id: User performing the approval
            comment: Optional approval comment

        Returns:
            ServiceResult with step approval details
        """
        try:
            # Get the current pending step using repository (proper architecture!)
            all_steps = await self._step_repo.find_by_workflow_run(
                workflow_run_id=workflow_run_id,
                status=None  # Get all steps
            )

            # Filter for pending/running/waiting steps and sort by sequence
            pending_steps = [
                step for step in all_steps
                if step.status in ["pending", "running", "waiting"]
            ]
            pending_steps.sort(key=lambda s: (s.sequence, s.created_at))

            if not pending_steps:
                return ServiceResult.error_result(
                    message="No pending approval step found",
                    errors=["NO_PENDING_STEP"]
                )

            step_run = pending_steps[0]
            self.logger.info(f"Found pending step: {step_run.id} - {step_run.step_name}")

            # RBAC: Validate user can approve this step
            can_approve, error_message = await self._validate_user_can_approve_step(
                user_id=user_id,
                step_run=step_run,
                workflow_run_id=workflow_run_id
            )

            if not can_approve:
                self.logger.warning(
                    f"❌ RBAC DENIAL: User {user_id} cannot approve step {step_run.step_name}\n"
                    f"   Reason: {error_message}"
                )
                return ServiceResult.error_result(
                    message=error_message,
                    errors=["UNAUTHORIZED_APPROVAL"],
                    metadata={
                        "user_id": str(user_id),
                        "step_id": step_run.step_id,
                        "step_name": step_run.step_name,
                        "required_role": step_run.context.get('metadata', {}).get('business_role_code')
                    }
                )

            self.logger.info(f"✅ RBAC: User {user_id} authorized to approve step")

            # Concurrent approval protection: Re-check status before updating
            # (Another user might have approved between RBAC check and now)
            await self.session.refresh(step_run)

            if step_run.status not in ["pending", "running", "waiting"]:
                self.logger.warning(
                    f"⚠️  CONCURRENT APPROVAL DETECTED:\n"
                    f"   Step {step_run.step_name} already {step_run.status}\n"
                    f"   Another user may have approved this step"
                )
                return ServiceResult.error_result(
                    message=f"This step has already been {step_run.status}",
                    errors=["STEP_ALREADY_COMPLETED"],
                    metadata={
                        "step_id": step_run.step_id,
                        "current_status": step_run.status,
                        "completed_by": str(step_run.actor_id) if step_run.actor_id else None
                    }
                )

            self.logger.info(f"✅ Concurrent check passed: Step still {step_run.status}")

            # Send approval signal to Temporal
            signal_sent = await self.send_approval_decision(
                workflow_run_id=workflow_run_id,
                step_run_id=step_run.id,
                user_id=user_id,
                decision="approved",
                comment=comment
            )

            if not signal_sent:
                self.logger.warning(f"Failed to send approval signal to Temporal for step {step_run.id}")

            # Update step status to completed
            step_run.status = "completed"
            step_run.completed_at = datetime.now()
            step_run.actor_id = user_id
            step_run.action = "approved"
            step_run.result = {"comment": comment} if comment else {}


            # Check if there are more steps (pending OR not_started) using repository (proper architecture!)
            next_steps = [
                step for step in all_steps
                if step.status in ["pending", "not_started"] and step.id != step_run.id
            ]
            next_steps.sort(key=lambda s: (s.sequence, s.created_at))

            workflow_complete = len(next_steps) == 0
            next_step_name = None

            if not workflow_complete and next_steps:
                # Activate the next step (not_started → pending, or keep pending)
                next_step = next_steps[0]
                next_step.status = "pending"  # Ready for approval
                next_step.started_at = datetime.now() if not next_step.started_at else next_step.started_at
                next_step_name = next_step.step_name
                self.logger.info(f"Activated next step: {next_step_name} (sequence={next_step.sequence})")

            # Update workflow run status if complete
            if workflow_complete:
                workflow_run = await self._run_repo.get_by_id(workflow_run_id)
                if workflow_run:
                    workflow_run.status = "completed"
                    workflow_run.completed_at = datetime.now()

                # TODO: Phase 4 - Temporal Refactor (ARCHITECTURAL VIOLATION)
                # Current: Direct database query for domain-specific CapEx update
                # Target: Temporal workflow calls activity (see capex_activities.py:293)
                #
                # Migration Path:
                #   1. Temporal workflow detects completion (workflow_complete == True)
                #   2. Workflow calls update_capex_proposal_on_approval() activity
                #   3. Activity delegates to CapExProposalService.mark_approved()
                #   4. Service uses CapExProposalRepository (proper architecture)
                #   5. Remove this domain logic from WorkflowApprovalService
                #
                # Benefits:
                #   - Clean separation: Workflow service stays domain-agnostic
                #   - Reusable: Same workflow service for all domains
                #   - Visible: Temporal UI shows complete flow
                #   - Reliable: Temporal handles retries and state
                #
                # Update proposal status to approved (TEMPORARY - will be removed in Phase 4)
                from core_platform.entities.finance.capex import CapExProposal
                stmt = select(CapExProposal).where(
                    CapExProposal.workflow_run_id == workflow_run_id
                )
                prop_result = await self.session.execute(stmt)
                proposal = prop_result.scalar_one_or_none()
                if proposal:
                    proposal.status = "approved"
                    proposal.approved_by = user_id
                    proposal.approved_at = datetime.now()
                    proposal.is_locked = True  # Required by ck_capex_final_locked constraint

            return ServiceResult.success_result(
                message=f"Step '{step_run.step_name}' approved successfully",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": str(step_run.id),
                    "step_name": step_run.step_name,
                    "approved_by": str(user_id),
                    "approved_at": datetime.now().isoformat(),
                    "workflow_status": "completed" if workflow_complete else "running",
                    "next_step": next_step_name,
                    "is_complete": workflow_complete
                }
            )

        except Exception as e:
            self.logger.error(f"Error approving workflow step: {e}")
            return ServiceResult.error_result(
                message="Failed to approve workflow step",
                errors=[str(e)]
            )

    async def reject_workflow_step(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Reject the current pending step in a workflow.

        This method:
        1. Finds the current pending step
        2. Marks it as rejected
        3. Stops the workflow
        4. Updates proposal status to rejected

        Args:
            workflow_run_id: The workflow run ID
            user_id: User performing the rejection
            reason: Rejection reason

        Returns:
            ServiceResult with step rejection details
        """
        try:
            # Get the current pending step using repository (proper architecture!)
            all_steps = await self._step_repo.find_by_workflow_run(
                workflow_run_id=workflow_run_id,
                status=None  # Get all steps
            )

            # Filter for pending/running steps and sort by sequence
            pending_steps = [
                step for step in all_steps
                if step.status in ["pending", "running"]
            ]
            pending_steps.sort(key=lambda s: (s.sequence, s.created_at))

            if not pending_steps:
                return ServiceResult.error_result(
                    message="No pending approval step found",
                    errors=["NO_PENDING_STEP"]
                )

            step_run = pending_steps[0]
            self.logger.info(f"Found pending step to reject: {step_run.id} - {step_run.step_name}")

            # RBAC: Validate user can reject this step
            can_reject, error_message = await self._validate_user_can_approve_step(
                user_id=user_id,
                step_run=step_run,
                workflow_run_id=workflow_run_id
            )

            if not can_reject:
                self.logger.warning(
                    f"❌ RBAC DENIAL: User {user_id} cannot reject step {step_run.step_name}\n"
                    f"   Reason: {error_message}"
                )
                return ServiceResult.error_result(
                    message=error_message,
                    errors=["UNAUTHORIZED_REJECTION"],
                    metadata={
                        "user_id": str(user_id),
                        "step_id": step_run.step_id,
                        "step_name": step_run.step_name
                    }
                )

            self.logger.info(f"✅ RBAC: User {user_id} authorized to reject step")

            # Concurrent rejection protection: Re-check status before updating
            await self.session.refresh(step_run)

            if step_run.status not in ["pending", "running"]:
                self.logger.warning(
                    f"⚠️  CONCURRENT ACTION DETECTED:\n"
                    f"   Step {step_run.step_name} already {step_run.status}\n"
                    f"   Another user may have acted on this step"
                )
                return ServiceResult.error_result(
                    message=f"This step has already been {step_run.status}",
                    errors=["STEP_ALREADY_COMPLETED"],
                    metadata={
                        "step_id": step_run.step_id,
                        "current_status": step_run.status
                    }
                )

            self.logger.info(f"✅ Concurrent check passed: Step still {step_run.status}")

            # Send rejection signal to Temporal
            signal_sent = await self.send_approval_decision(
                workflow_run_id=workflow_run_id,
                step_run_id=step_run.id,
                user_id=user_id,
                decision="rejected",
                comment=reason
            )

            if not signal_sent:
                self.logger.warning(f"Failed to send rejection signal to Temporal for step {step_run.id}")

            # Update step status to completed with rejected action
            step_run.status = "completed"  # Use completed status (rejected is stored in action field)
            step_run.completed_at = datetime.now()
            step_run.actor_id = user_id
            step_run.action = "rejected"
            step_run.result = {"reason": reason} if reason else {}
            step_run.error_message = reason


            # Update workflow run status to failed
            workflow_run = await self._run_repo.get_by_id(workflow_run_id)
            if workflow_run:
                workflow_run.status = "failed"
                workflow_run.completed_at = datetime.now()

            # TODO: Phase 4 - Temporal Refactor (ARCHITECTURAL VIOLATION)
            # Current: Direct database query for domain-specific CapEx update
            # Target: Temporal workflow calls activity (see capex_activities.py:354)
            #
            # Migration Path:
            #   1. Temporal workflow detects rejection
            #   2. Workflow calls update_capex_proposal_on_rejection() activity
            #   3. Activity delegates to CapExProposalService.mark_rejected()
            #   4. Service uses CapExProposalRepository (proper architecture)
            #   5. Remove this domain logic from WorkflowApprovalService
            #
            # Update proposal status to rejected (TEMPORARY - will be removed in Phase 4)
            from core_platform.entities.finance.capex import CapExProposal
            stmt = select(CapExProposal).where(
                CapExProposal.workflow_run_id == workflow_run_id
            )
            prop_result = await self.session.execute(stmt)
            proposal = prop_result.scalar_one_or_none()
            if proposal:
                proposal.status = "rejected"
                proposal.rejection_reason = reason
                proposal.updated_by = user_id

            return ServiceResult.success_result(
                message=f"Step '{step_run.step_name}' rejected",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": str(step_run.id),
                    "step_name": step_run.step_name,
                    "rejected_by": str(user_id),
                    "rejected_at": datetime.now().isoformat(),
                    "rejection_reason": reason,
                    "workflow_status": "failed",
                    "proposal_status": "rejected"
                }
            )

        except Exception as e:
            self.logger.error(f"Error rejecting workflow step: {e}")
            return ServiceResult.error_result(
                message="Failed to reject workflow step",
                errors=[str(e)]
            )

    async def _validate_user_can_approve_step(
        self,
        user_id: UUID,
        step_run,
        workflow_run_id: UUID
    ) -> tuple[bool, Optional[str]]:
        """
        Comprehensive RBAC validation for approval/rejection.

        Checks:
        1. User is assigned to this step
        2. User has required business role
        3. User is in correct department (for HOD steps)
        4. Previous steps are completed

        Args:
            user_id: User attempting to approve/reject
            step_run: StepRun entity
            workflow_run_id: Workflow run ID

        Returns:
            Tuple of (can_approve: bool, error_message: Optional[str])
        """
        self.logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"🔒 RBAC VALIDATION\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"User: {user_id}\n"
            f"Step: {step_run.step_name}\n"
            f"Step Type: {step_run.step_type}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Get step metadata
        metadata = step_run.context.get('metadata', {}) if step_run.context else {}
        business_role_code = metadata.get('business_role_code')
        department_id = metadata.get('department_id')
        assigned_users = metadata.get('approver_user_ids', [])

        self.logger.info(
            f"Step Requirements:\n"
            f"  Business Role: {business_role_code or 'None'}\n"
            f"  Department: {department_id or 'None'}\n"
            f"  Assigned Users: {len(assigned_users)} user(s)"
        )

        # Check 1: User Assignment
        if assigned_users and str(user_id) not in assigned_users:
            self.logger.warning(
                f"  ❌ Check 1 FAILED: User not assigned\n"
                f"     User ID: {user_id}\n"
                f"     Assigned: {assigned_users}"
            )
            return False, "You are not assigned to approve this step"

        self.logger.info(f"  ✅ Check 1 PASSED: User assignment")

        # Check 2: Business Role (if required)
        if business_role_code:
            has_role, role_error = await self._check_user_has_business_role(
                user_id=user_id,
                business_role_code=business_role_code,
                department_id=department_id if business_role_code == 'HOD' else None
            )

            if not has_role:
                self.logger.warning(
                    f"  ❌ Check 2 FAILED: Business role\n"
                    f"     Required: {business_role_code}\n"
                    f"     Department: {department_id}"
                )
                return False, role_error or f"You do not have the required business role: {business_role_code}"

            self.logger.info(f"  ✅ Check 2 PASSED: Business role '{business_role_code}'")
        else:
            self.logger.info(f"  ⏭️  Check 2 SKIPPED: No business role required")

        # Check 3: Previous Steps Completed
        if step_run.sequence > 1:
            # Get all steps using repository (proper architecture!)
            all_steps = await self._step_repo.find_by_workflow_run(
                workflow_run_id=workflow_run_id,
                status=None  # Get all steps
            )

            # Filter for previous steps
            previous_steps = [s for s in all_steps if s.sequence < step_run.sequence]

            incomplete_steps = [s for s in previous_steps if s.status != 'completed']

            if incomplete_steps:
                self.logger.warning(
                    f"  ❌ Check 3 FAILED: Previous steps not completed\n"
                    f"     Incomplete: {[s.step_name for s in incomplete_steps]}"
                )
                return False, "Previous approval steps must be completed first"

            self.logger.info(f"  ✅ Check 3 PASSED: All previous steps completed")
        else:
            self.logger.info(f"  ⏭️  Check 3 SKIPPED: First step in workflow")

        self.logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"✅ RBAC VALIDATION PASSED\n"
            f"═══════════════════════════════════════════════════════════"
        )

        return True, None

    async def _check_user_has_business_role(
        self,
        user_id: UUID,
        business_role_code: str,
        department_id: Optional[UUID] = None
    ) -> tuple[bool, Optional[str]]:
        """
        Check if user has the required business role.

        For department-specific roles (HOD), also validates department.

        Args:
            user_id: User ID to check
            business_role_code: Required role code (HOD, VP, EVP, etc.)
            department_id: Required department (for HOD role)

        Returns:
            Tuple of (has_role: bool, error_message: Optional[str])
        """
        from sqlalchemy import select, and_

        # TODO: ARCHITECTURAL VIOLATION - Direct database query
        # Missing Infrastructure (to be created in separate PR):
        #   1. UserBusinessRole entity (many-to-many: User <-> BusinessRole)
        #   2. UserBusinessRoleRepository with methods:
        #      - get_user_business_roles(user_id, business_role_code, department_id)
        #      - has_business_role(user_id, business_role_code, department_id)
        #
        # Note: BusinessRole entity and BusinessRoleRepository already exist
        # Once UserBusinessRole is created, replace this query with:
        #   user_role_repo = UserBusinessRoleRepository(self.session)
        #   has_role = await user_role_repo.has_business_role(user_id, business_role_code, department_id)
        from core_platform.entities.core.user_business_role import UserBusinessRole
        from core_platform.entities.core.business_role import BusinessRole

        self.logger.info(
            f"    Checking business role:\n"
            f"      User: {user_id}\n"
            f"      Required Role: {business_role_code}\n"
            f"      Required Dept: {department_id or 'Any'}"
        )

        # Query user's business roles with join
        stmt = select(UserBusinessRole).join(
            BusinessRole,
            UserBusinessRole.business_role_id == BusinessRole.id
        ).where(
            and_(
                UserBusinessRole.user_id == user_id,
                BusinessRole.code == business_role_code,
                UserBusinessRole.is_active == True
            )
        )

        result = await self.session.execute(stmt)
        user_roles = result.scalars().all()

        if not user_roles:
            return False, f"User does not have business role: {business_role_code}"

        # For HOD, validate department
        if business_role_code == 'HOD' and department_id:
            # Check if any role assignment matches the department
            matching_roles = [
                r for r in user_roles
                if r.department_id == department_id
            ]

            if not matching_roles:
                user_depts = [str(r.department_id) for r in user_roles if r.department_id]
                return False, f"User is HOD of different department(s): {user_depts}. Required: {department_id}"

            self.logger.info(f"      ✓ User is HOD of required department")
        else:
            self.logger.info(f"      ✓ User has role {business_role_code}")

        return True, None

    async def complete_manual_step(
        self,
        run_id: UUID,
        step_id: UUID,
        decision: str,
        comments: Optional[str] = None,
        completed_by: UUID = None,
        account_id: UUID = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Complete a manual workflow step (approve/reject/hold/release).

        This is a flexible method for completing any manual step with a decision.
        Supports: approve, reject, hold, release decisions.

        Args:
            run_id: Workflow run ID
            step_id: Step run ID to complete
            decision: Decision action (approved/rejected/hold/release)
            comments: Optional comments
            completed_by: User ID completing the step
            account_id: Account ID for validation

        Returns:
            ServiceResult with completion details
        """
        try:
            # Validate decision
            valid_decisions = ["approved", "rejected", "hold", "release"]
            if decision not in valid_decisions:
                return ServiceResult.error_result(
                    message=f"Invalid decision. Must be one of: {valid_decisions}",
                    errors=["INVALID_DECISION"]
                )

            # Get the specific step
            step_run = await self._step_repo.get_by_id(step_id)
            if not step_run:
                return ServiceResult.error_result(
                    message=f"Step run {step_id} not found",
                    errors=["STEP_NOT_FOUND"]
                )

            # Validate step belongs to the workflow run
            if step_run.workflow_run_id != run_id:
                return ServiceResult.error_result(
                    message="Step does not belong to the specified workflow run",
                    errors=["STEP_MISMATCH"]
                )

            # Validate step is in a completable state
            if step_run.status not in ["pending", "running", "waiting"]:
                return ServiceResult.error_result(
                    message=f"Cannot complete step with status '{step_run.status}'",
                    errors=["INVALID_STATUS"],
                    metadata={
                        "current_status": step_run.status,
                        "expected_statuses": ["pending", "running", "waiting"]
                    }
                )

            # RBAC: Validate user can complete this step
            if completed_by:
                can_complete, error_message = await self._validate_user_can_approve_step(
                    user_id=completed_by,
                    step_run=step_run,
                    workflow_run_id=run_id
                )

                if not can_complete:
                    self.logger.warning(
                        f"❌ RBAC DENIAL: User {completed_by} cannot complete step {step_run.step_name}\n"
                        f"   Reason: {error_message}"
                    )
                    return ServiceResult.error_result(
                        message=error_message,
                        errors=["UNAUTHORIZED_ACTION"],
                        metadata={
                            "user_id": str(completed_by),
                            "step_id": str(step_id),
                            "step_name": step_run.step_name
                        }
                    )

                self.logger.info(f"✅ RBAC: User {completed_by} authorized to complete step")

            # Concurrent modification protection: Re-check status
            await self.session.refresh(step_run)

            if step_run.status not in ["pending", "running", "waiting"]:
                return ServiceResult.error_result(
                    message=f"This step has already been {step_run.status}",
                    errors=["STEP_ALREADY_COMPLETED"],
                    metadata={
                        "step_id": str(step_id),
                        "current_status": step_run.status
                    }
                )

            # Send decision signal to Temporal
            signal_sent = await self.send_approval_decision(
                workflow_run_id=run_id,
                step_run_id=step_id,
                user_id=completed_by,
                decision=decision,
                comment=comments
            )

            if not signal_sent:
                self.logger.warning(f"Failed to send {decision} signal to Temporal for step {step_id}")

            # Update step status based on decision
            step_run.status = "completed"
            step_run.completed_at = datetime.now()
            step_run.actor_id = completed_by
            step_run.action = decision
            step_run.result = {"comments": comments} if comments else {}

            # For rejected decisions, also set error message
            if decision == "rejected":
                step_run.error_message = comments

            # Get all steps to determine workflow state
            all_steps = await self._step_repo.find_by_workflow_run(
                workflow_run_id=run_id,
                status=None
            )

            # Determine workflow completion based on decision
            workflow_complete = False
            next_step_name = None
            workflow_status = "running"

            if decision in ["approved", "release"]:
                # Check if there are more pending steps
                next_steps = [
                    step for step in all_steps
                    if step.status in ["pending", "not_started"] and step.id != step_id
                ]
                next_steps.sort(key=lambda s: (s.sequence, s.created_at))

                workflow_complete = len(next_steps) == 0

                if not workflow_complete and next_steps:
                    # Activate the next step
                    next_step = next_steps[0]
                    next_step.status = "pending"
                    next_step.started_at = datetime.now() if not next_step.started_at else next_step.started_at
                    next_step_name = next_step.step_name
                    self.logger.info(f"Activated next step: {next_step_name}")

                if workflow_complete:
                    workflow_status = "completed"

            elif decision in ["rejected", "hold"]:
                # Workflow is stopped on rejection or hold
                workflow_complete = True
                workflow_status = "failed" if decision == "rejected" else "paused"

            # Update workflow run status
            workflow_run = await self._run_repo.get_by_id(run_id)
            if workflow_run:
                workflow_run.status = workflow_status
                if workflow_complete:
                    workflow_run.completed_at = datetime.now()

                # Handle domain-specific updates (CapEx)
                # TODO: Phase 4 - Move to Temporal activity
                if workflow_complete and decision in ["approved", "rejected"]:
                    from core_platform.entities.finance.capex import CapExProposal
                    stmt = select(CapExProposal).where(
                        CapExProposal.workflow_run_id == run_id
                    )
                    prop_result = await self.session.execute(stmt)
                    proposal = prop_result.scalar_one_or_none()
                    if proposal:
                        if decision == "approved":
                            proposal.status = "approved"
                            proposal.approved_by = completed_by
                            proposal.approved_at = datetime.now()
                            proposal.is_locked = True
                        elif decision == "rejected":
                            proposal.status = "rejected"
                            proposal.rejection_reason = comments
                            proposal.updated_by = completed_by

            return ServiceResult.success_result(
                message=f"Step '{step_run.step_name}' completed with decision: {decision}",
                data={
                    "workflow_run_id": str(run_id),
                    "step_id": str(step_id),
                    "step_name": step_run.step_name,
                    "decision": decision,
                    "completed_by": str(completed_by) if completed_by else None,
                    "completed_at": datetime.now().isoformat(),
                    "comments": comments,
                    "workflow_status": workflow_status,
                    "next_step": next_step_name,
                    "is_complete": workflow_complete
                }
            )

        except Exception as e:
            self.logger.error(f"Error completing manual step: {e}")
            return ServiceResult.error_result(
                message="Failed to complete manual step",
                errors=[str(e)]
            )
