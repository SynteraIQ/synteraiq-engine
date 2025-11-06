"""
Workflow Step Orchestration Service (Generic, Temporal-First)

Orchestrates workflow step actions (RBAC + Signal sending).
Works for ALL entity types (CapEx, PurchaseOrders, Invoices, etc.).

Does NOT update database - leaves that to Temporal activities.

ARCHITECTURE:
- Validates user permissions (RBAC)
- Checks step context (workflow, step state)
- Sends signal to Temporal
- Returns enriched response for UI

DATABASE UPDATES:
- None! Database updates happen via Temporal activities
- This ensures consistency and recoverability
"""

from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories.workflow import WorkflowRunRepository, StepRunRepository
from core_platform.exceptions import BusinessException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkflowStepOrchestrationService:
    """
    Generic orchestration service for workflow step actions.

    Responsibilities:
    1. RBAC validation (can user act on this step?)
    2. State validation (is step actionable?)
    3. Signal sending (to Temporal)
    4. Response enrichment (for UI)

    NOT responsible for:
    - Database updates (handled by Temporal activities)
    - Workflow state transitions (handled by Temporal)
    - Entity status updates (handled by activities)

    GENERIC:
    - Works for ALL entity types (CapEx, PO, Invoice, etc.)
    - No domain-specific logic
    - Dispatches to entity-specific activities via Temporal
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.workflow_run_repo = WorkflowRunRepository(session)
        self.step_run_repo = StepRunRepository(session)

        # Lazy-load Temporal client
        self._temporal_client = None

    async def _ensure_temporal_client(self):
        """Lazy-load Temporal client."""
        if not self._temporal_client:
            from flow.temporal.client import get_temporal_client
            self._temporal_client = await get_temporal_client()
            logger.info("Temporal client initialized")

    async def approve_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        user_id: UUID,
        comment: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Approve a specific workflow step (GENERIC - works for all entities).

        This method:
        1. Validates step exists and belongs to workflow
        2. Validates RBAC (can user approve this step?)
        3. Validates state (is step approvable?)
        4. Sends signal to Temporal
        5. Returns enriched response (for UI)

        Does NOT update database - that's done by Temporal activities!

        Args:
            workflow_run_id: Workflow run ID
            step_id: Step ID to approve (explicit!)
            user_id: User making the approval
            comment: Optional approval comment
            account_id: Account ID (for RBAC)
            workspace_id: Workspace ID (for RBAC)

        Returns:
            ServiceResult with approval details
        """
        try:
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"🎯 WORKFLOW STEP ORCHESTRATION - APPROVE\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Workflow: {workflow_run_id}\n"
                f"Step: {step_id}\n"
                f"User: {user_id}\n"
                f"Action: APPROVE\n"
                f"═══════════════════════════════════════════════════════════"
            )

            # 1. Get workflow run
            workflow_run = await self.workflow_run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=["WORKFLOW_NOT_FOUND"]
                )

            # 2. Get all steps for this workflow
            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run_id)

            # 3. Find the specific step to approve (by step run UUID)
            target_step = None
            for step in all_steps:
                if str(step.id) == str(step_id):
                    target_step = step
                    break

            if not target_step:
                return ServiceResult.error_result(
                    message=f"Step run '{step_id}' not found in workflow",
                    errors=["STEP_NOT_FOUND"]
                )

            logger.info(f"Target step: {target_step.step_name} (status={target_step.status})")

            # 4. RBAC validation
            can_approve, rbac_error = await self._validate_can_act_on_step(
                user_id=user_id,
                step_run=target_step,
                workflow_run=workflow_run
            )

            if not can_approve:
                logger.warning(f"❌ RBAC DENIED: {rbac_error}")
                return ServiceResult.error_result(
                    message=rbac_error or "Not authorized to approve this step",
                    errors=["UNAUTHORIZED_APPROVAL"]
                )

            logger.info(f"✅ RBAC passed")

            # 5. State validation
            if target_step.status not in ["pending", "running", "waiting"]:
                return ServiceResult.error_result(
                    message=f"Step is not approvable (status: {target_step.status})",
                    errors=["STEP_NOT_APPROVABLE"],
                    metadata={"current_status": target_step.status}
                )

            logger.info(f"✅ State validation passed")

            # 6. Send signal to Temporal (use step definition ID, not step run UUID)
            await self._ensure_temporal_client()

            # Get Temporal workflow ID (not the database workflow_run_id!)
            temporal_workflow_id = workflow_run.temporal_workflow_id
            if not temporal_workflow_id:
                logger.error(f"❌ No temporal_workflow_id found for workflow_run {workflow_run_id}")
                return ServiceResult.error_result(
                    message="Workflow not properly initialized (missing Temporal workflow ID)",
                    errors=["TEMPORAL_ID_MISSING"]
                )

            logger.info(f"🎯 Temporal Workflow ID: {temporal_workflow_id}")

            signal_data = {
                "step_id": target_step.step_id,  # Step definition ID for Temporal
                "decision": "approved",
                "user_id": str(user_id),
                "comment": comment,
                "timestamp": datetime.utcnow().isoformat()
            }

            try:
                # Temporal workflow ID uses "workflow-run-" prefix
                temporal_workflow_id = f"workflow-run-{workflow_run_id}"
                workflow_handle = self._temporal_client.get_workflow_handle(
                    workflow_id=temporal_workflow_id  # ✅ Use correct Temporal ID!
                )
                await workflow_handle.signal("approval_decision", signal_data)
                logger.info(f"✅ Signal sent to Temporal workflow: {temporal_workflow_id}")
            except Exception as e:
                logger.error(f"❌ Failed to send signal to Temporal: {e}")
                return ServiceResult.error_result(
                    message="Failed to send approval signal",
                    errors=["SIGNAL_FAILED"],
                    metadata={"error": str(e)}
                )

            # 7. Build enriched response
            next_steps = [s for s in all_steps if s.sequence > target_step.sequence]
            next_step_name = next_steps[0].step_name if next_steps else None

            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"✅ APPROVAL ORCHESTRATION COMPLETE\n"
                f"═══════════════════════════════════════════════════════════"
            )

            return ServiceResult.success_result(
                message=f"Approval signal sent for step '{target_step.step_name}'",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "step_name": target_step.step_name,
                    "approved_by": str(user_id),
                    "comment": comment,
                    "next_step": next_step_name,
                    "signal_sent_at": datetime.utcnow().isoformat(),
                    "note": "Database updates will be performed by Temporal activities"
                }
            )

        except Exception as e:
            logger.error(f"Error in approval orchestration: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to orchestrate approval",
                errors=[str(e)]
            )

    async def reject_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        user_id: UUID,
        reason: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Reject a specific workflow step (GENERIC - works for all entities).

        Similar to approve_step but sends 'rejected' decision.

        Args:
            workflow_run_id: Workflow run ID
            step_id: Step ID to reject (explicit!)
            user_id: User making the rejection
            reason: Rejection reason (recommended)
            account_id: Account ID (for RBAC)
            workspace_id: Workspace ID (for RBAC)

        Returns:
            ServiceResult with rejection details
        """
        try:
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"🚫 WORKFLOW STEP ORCHESTRATION - REJECT\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Workflow: {workflow_run_id}\n"
                f"Step: {step_id}\n"
                f"User: {user_id}\n"
                f"Action: REJECT\n"
                f"═══════════════════════════════════════════════════════════"
            )

            # 1. Get workflow run
            workflow_run = await self.workflow_run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=["WORKFLOW_NOT_FOUND"]
                )

            # 2. Get all steps for this workflow
            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run_id)

            # 3. Find the specific step to reject (by step run UUID)
            target_step = None
            for step in all_steps:
                if str(step.id) == str(step_id):
                    target_step = step
                    break

            if not target_step:
                return ServiceResult.error_result(
                    message=f"Step run '{step_id}' not found in workflow",
                    errors=["STEP_NOT_FOUND"]
                )

            logger.info(f"Target step: {target_step.step_name} (status={target_step.status})")

            # 4. RBAC validation (same as approve)
            can_reject, rbac_error = await self._validate_can_act_on_step(
                user_id=user_id,
                step_run=target_step,
                workflow_run=workflow_run
            )

            if not can_reject:
                logger.warning(f"❌ RBAC DENIED: {rbac_error}")
                return ServiceResult.error_result(
                    message=rbac_error or "Not authorized to reject this step",
                    errors=["UNAUTHORIZED_REJECTION"]
                )

            logger.info(f"✅ RBAC passed")

            # 5. State validation
            if target_step.status not in ["pending", "running", "waiting"]:
                return ServiceResult.error_result(
                    message=f"Step is not rejectable (status: {target_step.status})",
                    errors=["STEP_NOT_REJECTABLE"],
                    metadata={"current_status": target_step.status}
                )

            logger.info(f"✅ State validation passed")

            # 6. Send signal to Temporal (use step definition ID, not step run UUID)
            await self._ensure_temporal_client()

            # Get Temporal workflow ID
            temporal_workflow_id = workflow_run.temporal_workflow_id
            if not temporal_workflow_id:
                return ServiceResult.error_result(
                    message="Workflow not properly initialized (missing Temporal workflow ID)",
                    errors=["TEMPORAL_ID_MISSING"]
                )

            logger.info(f"🎯 Temporal Workflow ID: {temporal_workflow_id}")

            signal_data = {
                "step_id": target_step.step_id,  # Step definition ID for Temporal
                "decision": "rejected",
                "user_id": str(user_id),
                "comment": reason,
                "timestamp": datetime.utcnow().isoformat()
            }

            try:
                # Temporal workflow ID uses "workflow-run-" prefix
                temporal_workflow_id = f"workflow-run-{workflow_run_id}"
                workflow_handle = self._temporal_client.get_workflow_handle(
                    workflow_id=temporal_workflow_id  # ✅ Use correct Temporal ID!
                )
                await workflow_handle.signal("approval_decision", signal_data)
                logger.info(f"✅ Signal sent to Temporal workflow: {temporal_workflow_id}")
            except Exception as e:
                logger.error(f"❌ Failed to send signal to Temporal: {e}")
                return ServiceResult.error_result(
                    message="Failed to send rejection signal",
                    errors=["SIGNAL_FAILED"],
                    metadata={"error": str(e)}
                )

            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"✅ REJECTION ORCHESTRATION COMPLETE\n"
                f"═══════════════════════════════════════════════════════════"
            )

            return ServiceResult.success_result(
                message=f"Rejection signal sent for step '{target_step.step_name}'",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "step_name": target_step.step_name,
                    "rejected_by": str(user_id),
                    "rejection_reason": reason,
                    "signal_sent_at": datetime.utcnow().isoformat(),
                    "note": "Database updates will be performed by Temporal activities"
                }
            )

        except Exception as e:
            logger.error(f"Error in rejection orchestration: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to orchestrate rejection",
                errors=[str(e)]
            )

    async def hold_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        user_id: UUID,
        reason: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Put a workflow step on hold (GENERIC - works for all entities).

        Similar to approve_step but sends 'hold' decision.

        Args:
            workflow_run_id: Workflow run ID
            step_id: Step ID to hold (explicit!)
            user_id: User putting on hold
            reason: Hold reason (recommended)
            account_id: Account ID (for RBAC)
            workspace_id: Workspace ID (for RBAC)

        Returns:
            ServiceResult with hold details
        """
        try:
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"⏸️  WORKFLOW STEP ORCHESTRATION - HOLD\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Workflow: {workflow_run_id}\n"
                f"Step: {step_id}\n"
                f"User: {user_id}\n"
                f"Action: HOLD\n"
                f"═══════════════════════════════════════════════════════════"
            )

            # Same validation logic as approve/reject
            workflow_run = await self.workflow_run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=["WORKFLOW_NOT_FOUND"]
                )

            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run_id)

            # Find step by step run UUID
            target_step = None
            for step in all_steps:
                if str(step.id) == str(step_id):
                    target_step = step
                    break

            if not target_step:
                return ServiceResult.error_result(
                    message=f"Step run '{step_id}' not found in workflow",
                    errors=["STEP_NOT_FOUND"]
                )

            logger.info(f"Target step: {target_step.step_name} (status={target_step.status})")

            can_hold, rbac_error = await self._validate_can_act_on_step(
                user_id=user_id,
                step_run=target_step,
                workflow_run=workflow_run
            )

            if not can_hold:
                logger.warning(f"❌ RBAC DENIED: {rbac_error}")
                return ServiceResult.error_result(
                    message=rbac_error or "Not authorized to hold this step",
                    errors=["UNAUTHORIZED_HOLD"]
                )

            if target_step.status not in ["pending", "running", "waiting"]:
                return ServiceResult.error_result(
                    message=f"Step cannot be held (status: {target_step.status})",
                    errors=["STEP_NOT_HOLDABLE"],
                    metadata={"current_status": target_step.status}
                )

            # Send signal to Temporal (use step definition ID, not step run UUID)
            await self._ensure_temporal_client()

            # Get Temporal workflow ID
            temporal_workflow_id = workflow_run.temporal_workflow_id
            if not temporal_workflow_id:
                return ServiceResult.error_result(
                    message="Workflow not properly initialized (missing Temporal workflow ID)",
                    errors=["TEMPORAL_ID_MISSING"]
                )

            logger.info(f"🎯 Temporal Workflow ID: {temporal_workflow_id}")

            signal_data = {
                "step_id": target_step.step_id,  # Step definition ID for Temporal
                "decision": "hold",
                "user_id": str(user_id),
                "comment": reason,
                "timestamp": datetime.utcnow().isoformat()
            }

            try:
                # Temporal workflow ID uses "workflow-run-" prefix
                temporal_workflow_id = f"workflow-run-{workflow_run_id}"
                workflow_handle = self._temporal_client.get_workflow_handle(
                    workflow_id=temporal_workflow_id  # ✅ Use correct Temporal ID!
                )
                await workflow_handle.signal("approval_decision", signal_data)
                logger.info(f"✅ Hold signal sent to Temporal workflow: {temporal_workflow_id}")
            except Exception as e:
                logger.error(f"❌ Failed to send hold signal to Temporal: {e}")
                return ServiceResult.error_result(
                    message="Failed to send hold signal",
                    errors=["SIGNAL_FAILED"],
                    metadata={"error": str(e)}
                )

            return ServiceResult.success_result(
                message=f"Hold signal sent for step '{target_step.step_name}'",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "step_name": target_step.step_name,
                    "held_by": str(user_id),
                    "hold_reason": reason,
                    "signal_sent_at": datetime.utcnow().isoformat(),
                    "note": "Database updates will be performed by Temporal activities"
                }
            )

        except Exception as e:
            logger.error(f"Error in hold orchestration: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to orchestrate hold",
                errors=[str(e)]
            )

    async def release_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        user_id: UUID,
        comment: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Release a workflow step from hold (GENERIC - works for all entities).

        Similar to approve_step but sends 'release' decision.

        Args:
            workflow_run_id: Workflow run ID
            step_id: Step ID to release (explicit!)
            user_id: User releasing from hold
            comment: Optional release comment
            account_id: Account ID (for RBAC)
            workspace_id: Workspace ID (for RBAC)

        Returns:
            ServiceResult with release details
        """
        try:
            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"▶️  WORKFLOW STEP ORCHESTRATION - RELEASE\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Workflow: {workflow_run_id}\n"
                f"Step: {step_id}\n"
                f"User: {user_id}\n"
                f"Action: RELEASE\n"
                f"═══════════════════════════════════════════════════════════"
            )

            workflow_run = await self.workflow_run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=["WORKFLOW_NOT_FOUND"]
                )

            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run_id)

            # Find step by step run UUID
            target_step = None
            for step in all_steps:
                if str(step.id) == str(step_id):
                    target_step = step
                    break

            if not target_step:
                return ServiceResult.error_result(
                    message=f"Step run '{step_id}' not found in workflow",
                    errors=["STEP_NOT_FOUND"]
                )

            logger.info(f"Target step: {target_step.step_name} (status={target_step.status})")

            can_release, rbac_error = await self._validate_can_act_on_step(
                user_id=user_id,
                step_run=target_step,
                workflow_run=workflow_run
            )

            if not can_release:
                logger.warning(f"❌ RBAC DENIED: {rbac_error}")
                return ServiceResult.error_result(
                    message=rbac_error or "Not authorized to release this step",
                    errors=["UNAUTHORIZED_RELEASE"]
                )

            # Send signal to Temporal (use step definition ID, not step run UUID)
            await self._ensure_temporal_client()

            # Get Temporal workflow ID
            temporal_workflow_id = workflow_run.temporal_workflow_id
            if not temporal_workflow_id:
                return ServiceResult.error_result(
                    message="Workflow not properly initialized (missing Temporal workflow ID)",
                    errors=["TEMPORAL_ID_MISSING"]
                )

            logger.info(f"🎯 Temporal Workflow ID: {temporal_workflow_id}")

            signal_data = {
                "step_id": target_step.step_id,  # Step definition ID for Temporal
                "decision": "release",
                "user_id": str(user_id),
                "comment": comment,
                "timestamp": datetime.utcnow().isoformat()
            }

            try:
                # Temporal workflow ID uses "workflow-run-" prefix
                temporal_workflow_id = f"workflow-run-{workflow_run_id}"
                workflow_handle = self._temporal_client.get_workflow_handle(
                    workflow_id=temporal_workflow_id  # ✅ Use correct Temporal ID!
                )
                await workflow_handle.signal("approval_decision", signal_data)
                logger.info(f"✅ Release signal sent to Temporal workflow: {temporal_workflow_id}")
            except Exception as e:
                logger.error(f"❌ Failed to send release signal to Temporal: {e}")
                return ServiceResult.error_result(
                    message="Failed to send release signal",
                    errors=["SIGNAL_FAILED"],
                    metadata={"error": str(e)}
                )

            next_steps = [s for s in all_steps if s.sequence > target_step.sequence]
            next_step_name = next_steps[0].step_name if next_steps else None

            return ServiceResult.success_result(
                message=f"Release signal sent for step '{target_step.step_name}'",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "step_name": target_step.step_name,
                    "released_by": str(user_id),
                    "comment": comment,
                    "next_step": next_step_name,
                    "signal_sent_at": datetime.utcnow().isoformat(),
                    "note": "Database updates will be performed by Temporal activities"
                }
            )

        except Exception as e:
            logger.error(f"Error in release orchestration: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to orchestrate release",
                errors=[str(e)]
            )

    async def _validate_can_act_on_step(
        self,
        user_id: UUID,
        step_run,
        workflow_run
    ) -> tuple[bool, Optional[str]]:
        """
        Validate if user can act on this step (GENERIC RBAC).

        Checks:
        1. User is assigned to this step
        2. User has required business role (if specified)
        3. Previous steps are completed

        Args:
            user_id: User attempting to act
            step_run: StepRun entity
            workflow_run: WorkflowRun entity

        Returns:
            Tuple of (can_act: bool, error_message: Optional[str])
        """
        # ✅ Use centralized helper methods for clean, type-safe access
        from core_platform.entities.workflow.steps import (
            ApprovalStepConfig,
            BusinessRoleAssignment,
            UserAssignment
        )

        logger.info(
            f"🔒 RBAC Validation:\n"
            f"  User: {user_id}\n"
            f"  Step: {step_run.step_name}\n"
            f"  Step Type: {step_run.step_type}"
        )

        # Check 1: User assignment (using helper method!)
        if not step_run.is_assigned_to_user(user_id):
            # Check if this is a runtime resolution step that hasn't resolved users yet
            if step_run.requires_runtime_resolution():
                resolved_users = step_run.get_resolved_users()
                if not resolved_users:
                    logger.warning(f"  ⚠️ Step requires runtime resolution but no users resolved yet")
                    # ✅ FIX: Check business role membership before rejecting
                    try:
                        config = step_run.get_config()
                        if isinstance(config, ApprovalStepConfig):
                            if isinstance(config.assignment, BusinessRoleAssignment):
                                # User must have this business role
                                has_role = await self._check_user_has_business_role(
                                    user_id=user_id,
                                    business_role_code=config.assignment.role_code
                                )

                                if not has_role:
                                    logger.warning(f"  ❌ Missing business role: {config.assignment.role_code}")
                                    return False, f"You do not have the required business role: {config.assignment.role_name or config.assignment.role_code}"

                                logger.info(f"  ✅ User has required business role: {config.assignment.role_code} (unresolved assignment)")
                                # Continue to other checks
                            else:
                                # Not a business role assignment but needs resolution
                                return False, "This step is not yet assigned to any users. Please contact an administrator."
                    except Exception as e:
                        logger.warning(f"  ⚠️ Could not verify business role: {e}")
                        return False, "This step is not yet assigned to any users. Please contact an administrator."
                else:
                    # Has resolved users but current user not in list
                    logger.warning(f"  ❌ User not assigned to this step")
                    return False, "You are not assigned to this step"
            else:
                logger.warning(f"  ❌ User not assigned to this step")
                return False, "You are not assigned to this step"
        else:
            logger.info(f"  ✅ User assignment check passed")

        # Check 2: Business role (if required) - using centralized config!
        # This check is now redundant if we already checked above, but kept for explicit assigned cases
        try:
            config = step_run.get_config()

            if isinstance(config, ApprovalStepConfig):
                if isinstance(config.assignment, BusinessRoleAssignment):
                    # User must have this business role
                    has_role = await self._check_user_has_business_role(
                        user_id=user_id,
                        business_role_code=config.assignment.role_code
                    )

                    if not has_role:
                        logger.warning(f"  ❌ Missing business role: {config.assignment.role_code}")
                        return False, f"You do not have the required business role: {config.assignment.role_name or config.assignment.role_code}"

                    logger.info(f"  ✅ Business role verified: {config.assignment.role_code}")
        except Exception as e:
            logger.warning(f"  ⚠️ Could not verify business role: {e}")

        # Check 3: Previous steps completed
        if step_run.sequence > 1:
            all_steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run.id)
            previous_steps = [s for s in all_steps if s.sequence < step_run.sequence]
            incomplete = [s for s in previous_steps if s.status != 'completed']

            if incomplete:
                logger.warning(f"  ❌ Previous steps incomplete: {[s.step_name for s in incomplete]}")
                return False, "Previous approval steps must be completed first"

            logger.info(f"  ✅ Previous steps completed")

        logger.info(f"✅ RBAC validation passed")
        return True, None

    async def _check_user_has_business_role(
        self,
        user_id: UUID,
        business_role_code: str
    ) -> bool:
        """
        Check if user has the required business role (GENERIC).

        Args:
            user_id: User ID
            business_role_code: Required role code (HOD, VP, CFO, etc.)

        Returns:
            True if user has the role
        """
        from sqlalchemy import select, and_
        from core_platform.entities.core.user_business_role import UserBusinessRole
        from core_platform.entities.core.business_role import BusinessRole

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

        return len(user_roles) > 0

