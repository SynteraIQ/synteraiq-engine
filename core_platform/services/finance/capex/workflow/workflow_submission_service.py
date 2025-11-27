"""
Workflow Submission Service - Handles proposal workflow submission

Clean architecture implementation:
- All workflow submission logic extracted from router
- Manages workflow definitions, runs, and steps
- No HTTP concerns, pure business logic
"""

import logging
from typing import Dict, Any, Optional, List
from uuid import UUID, uuid4
from datetime import datetime, timezone, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
# Removed: from sqlalchemy import select, text
# ✅ All queries now go through repositories

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.exceptions.business import ValidationException, BusinessException
from core_platform.entities.workflow import WorkflowDefinition
from core_platform.entities.workflow.workflow_run import WorkflowRun
from core_platform.entities.workflow.step_run import StepRun
from core_platform.entities.finance.capex import CapExProposal
from core_platform.repositories.core.user import UserRepository
from core_platform.repositories.core.business_role import BusinessRoleRepository
from core_platform.repositories.finance.capex.approval.approval_matrix_repository import ApprovalMatrixRepository
from core_platform.services.finance.capex.workflow.resolver_registry import ResolverRegistry
from core_platform.entities.workflow.steps import ApprovalStep
from core_platform.entities.workflow.steps.assignment_types import BusinessRoleAssignment
from core_platform.entities.core.business_role import BusinessRole

from .cross_util_metadata_enricher import enrich_steps_with_cross_util_metadata
from core_platform.utils.currency_utils import normalize_unit, to_display


def _ensure_json_serializable(obj: Any) -> Any:
    """
    Recursively convert UUID and other non-JSON-serializable objects to strings.

    Args:
        obj: Object to serialize (dict, list, UUID, datetime, etc.)

    Returns:
        JSON-serializable version of obj
    """
    if isinstance(obj, UUID):
        return str(obj)
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, dict):
        return {k: _ensure_json_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_ensure_json_serializable(item) for item in obj]
    elif isinstance(obj, (str, int, float, bool, type(None))):
        return obj
    else:
        # For other types, try to convert to string
        return str(obj)


logger = logging.getLogger(__name__)

# Temporal imports (lazy loaded to avoid import errors if not installed)
# MUST match the queue that Temporal worker is listening on!
# See: flow/temporal/worker.py:262 (run_fast_worker)
TEMPORAL_TASK_QUEUE = "workflow-execution-queue"

# Workflow constants
WORKFLOW_TYPE_CAPEX = "capex_approval"
ENTITY_TYPE = "capex_proposal"
TEMPORAL_WORKFLOW_ID_PREFIX = "capex"
AUTO_APPROVE_THRESHOLD = 100000  # 1 Lac
DEFAULT_SLA_DAYS = 7


class WorkflowSubmissionService(BaseService):
    """
    Service for handling workflow submission for proposals.

    Extracted from proposal router to follow clean architecture.
    Manages the complex workflow submission process.
    """

    def __init__(
        self,
        session: AsyncSession,
        workflow_resolution_service: 'CapExWorkflowResolutionService'
    ):
        super().__init__(session)
        self._workflow_resolution_service = workflow_resolution_service
        self._business_role_repo = BusinessRoleRepository(session)
        self._business_role_cache: Dict[str, Optional[BusinessRole]] = {}

        if workflow_resolution_service is None:
            raise ValueError("workflow_resolution_service is required (dependency injection)")

    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "WorkflowSubmissionService"

    async def submit_proposal(
        self,
        proposal_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        submitted_by: UUID,
        notes: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Convenience method for router: Submit a proposal by ID to workflow.

        Args:
            proposal_id: Proposal ID to submit
            account_id: Account ID
            workspace_id: Workspace ID
            submitted_by: User ID who is submitting
            notes: Optional submission notes

        Returns:
            ServiceResult with workflow submission results
        """
        try:
            # Get the proposal first
            from ..proposal import CapExProposalService
            proposal_service = CapExProposalService(self.session)

            proposal = await proposal_service.get_proposal(proposal_id, workspace_id)
            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Call the main submission method
            return await self.submit_proposal_to_workflow(
                proposal=proposal,
                current_user_id=submitted_by,
                account_id=account_id,
                workspace_id=workspace_id,
                notes=notes
            )

        except Exception as e:
            logger.error(f"Error in submit_proposal: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to submit proposal to workflow",
                errors=[str(e)]
            )

    async def submit_proposal_with_visual_workflow(
        self,
        proposal_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        submitted_by: UUID,
        notes: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Submit a proposal using visual workflow (POC approach).

        This method:
        1. Finds the default visual workflow for the workspace
        2. Executes it via VisualWorkflowExecutor
        3. Updates and locks the proposal
        4. Falls back to legacy workflow if no visual workflow exists

        Args:
            proposal_id: Proposal ID to submit
            account_id: Account ID
            workspace_id: Workspace ID
            submitted_by: User ID who is submitting
            notes: Optional submission notes

        Returns:
            ServiceResult with workflow execution results
        """
        logger.info("="*80)
        logger.info(f"🎨 VISUAL WORKFLOW SUBMISSION - Proposal ID: {proposal_id}")
        logger.info("="*80)

        try:
            # 1. Get the proposal
            from ..proposal import CapExProposalService
            proposal_service = CapExProposalService(self.session)

            proposal = await proposal_service.get_proposal(proposal_id, workspace_id)
            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            logger.info(f"📄 Proposal: {proposal.proposal_no} - {proposal.name}")
            logger.info(f"💰 Amount: {proposal.amount}, Category: {proposal.category}")

            # Set submitted_by early (needed for workflow inputs)
            if not proposal.submitted_by:
                proposal.submitted_by = submitted_by
                proposal.submitted_at = datetime.now(timezone.utc).replace(tzinfo=None)
                proposal.notes_for_approval = notes

            # 2. Find default visual workflow for workspace
            logger.info(f"🔍 Looking for visual workflow in workspace {workspace_id}...")

            # Use repository instead of direct query
            workflow_def = await self._workflow_def_repo.get_active_visual_workflow(
                workspace_id=workspace_id
            )

            if not workflow_def:
                logger.warning("⚠️  No visual workflow found, falling back to legacy workflow")
                # Fallback to legacy workflow for backward compatibility
                return await self.submit_proposal(
                    proposal_id=proposal_id,
                    account_id=account_id,
                    workspace_id=workspace_id,
                    submitted_by=submitted_by,
                    notes=notes
                )

            logger.info(f"✅ Found visual workflow: {workflow_def.id} - {workflow_def.name}")

            # 3. Prepare workflow inputs from proposal
            workflow_inputs = {
                "proposal_id": str(proposal.id),
                "proposal_no": proposal.proposal_no,
                "title": proposal.name,
                "amount": float(proposal.amount),
                "currency": "INR",  # Default to INR for now
                "department_id": str(proposal.department_id) if proposal.department_id else None,
                "category": proposal.category,
                "priority": proposal.priority,
                "submitter_id": str(submitted_by),
                "submitted_at": datetime.now(timezone.utc).isoformat(),
                "notes": notes or ""
            }

            # Get submitter email if available (use repository)
            try:
                from core_platform.repositories.core import UserRepository
                user_repo = UserRepository(self.session)
                user = await user_repo.find_by_id(submitted_by)
                if user and user.email:
                    workflow_inputs["submitter_email"] = user.email
            except Exception as e:
                logger.warning(f"Could not fetch submitter email: {e}")
                workflow_inputs["submitter_email"] = "unknown@example.com"

            logger.info(f"📦 Prepared workflow inputs with {len(workflow_inputs)} fields")

            # 4. Execute visual workflow via VisualWorkflowExecutor
            logger.info(f"🚀 Starting visual workflow execution via Temporal...")

            from core_platform.services.workflow.execution.visual_workflow_executor import VisualWorkflowExecutor
            executor = VisualWorkflowExecutor(self.session)

            execution_result = await executor.execute_visual_workflow(
                workflow_id=workflow_def.id,
                entity_type="proposal",
                entity_id=proposal.id,
                inputs=workflow_inputs,
                account_id=account_id,
                workspace_id=workspace_id,
                started_by=submitted_by
            )

            if not execution_result.success:
                logger.error(f"❌ Visual workflow execution failed: {execution_result.message}")
                return execution_result

            workflow_run_id = execution_result.data.get("workflow_run_id")
            logger.info(f"✅ Visual workflow started: WorkflowRun ID = {workflow_run_id}")

            # 5. Update proposal with workflow information and lock it
            logger.info(f"🔒 Locking proposal and updating workflow information...")

            proposal.status = 'submitted'  # Will change to pending_approval after workflow starts
            proposal.is_locked = True
            proposal.locked_at = datetime.now(timezone.utc).replace(tzinfo=None)
            proposal.locked_by = submitted_by
            proposal.lock_reason = 'submitted_for_approval_visual_workflow'
            proposal.workflow_definition_id = workflow_def.id
            proposal.workflow_run_id = workflow_run_id
            proposal.workflow_state = {
                'workflow_run_id': str(workflow_run_id),
                'workflow_type': 'visual',
                'workflow_name': workflow_def.name,
                'submitted_at': datetime.now(timezone.utc).isoformat()
            }
            # Note: submitted_by, submitted_at already set early in method
            proposal.updated_by = submitted_by
            # FastAPI will commit at end of request

            logger.info("="*80)
            logger.info(f"🎆 VISUAL WORKFLOW SUBMISSION COMPLETE")
            logger.info(f"🎨 Workflow: {workflow_def.name} ({workflow_def.id})")
            logger.info(f"🏃 Workflow Run: {workflow_run_id}")
            logger.info(f"📄 Proposal: {proposal.proposal_no} - Status: {proposal.status}")
            logger.info(f"🔒 Locked: {proposal.is_locked}")
            logger.info(f"⏱️  Temporal is now executing the workflow automatically!")
            logger.info("="*80)

            return ServiceResult.success_result(
                message=f"Proposal {proposal.proposal_no} submitted with visual workflow successfully",
                data={
                    "workflow_definition_id": str(workflow_def.id),
                    "workflow_run_id": str(workflow_run_id),
                    "workflow_name": workflow_def.name,
                    "workflow_type": "visual",
                    "proposal_status": proposal.status,
                    "is_locked": proposal.is_locked,
                    "temporal_workflow_id": f"visual-workflow-run-{workflow_run_id}"
                },
                metadata={
                    "proposal_id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "submission_time": datetime.now(timezone.utc).isoformat()
                }
            )

        except Exception as e:
            logger.error(f"❌ Failed to submit proposal with visual workflow: {e}", exc_info=True)

            # Try to unlock the proposal on error
            try:
                if proposal:
                    proposal.is_locked = False
                    proposal.workflow_definition_id = None
                    proposal.workflow_run_id = None
                    # FastAPI will rollback on exception
            except Exception as rollback_error:
                logger.error(f"Failed to rollback proposal state: {rollback_error}")

            return ServiceResult.error_result(
                message="Failed to submit proposal with visual workflow",
                errors=[str(e)],
                metadata={
                    "proposal_id": str(proposal_id) if proposal_id else None,
                    "error_type": type(e).__name__
                }
            )

    async def submit_proposal_to_workflow(
        self,
        proposal: CapExProposal,
        current_user_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        notes: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Submit a proposal to workflow for approval.

        Args:
            proposal: The proposal entity to submit
            current_user_id: Current user's ID
            account_id: Account ID
            workspace_id: Workspace ID
            notes: Optional submission notes

        Returns:
            Dictionary with workflow submission results
        """
        logger.info("="*80)
        logger.info(f"🏁 WORKFLOW SUBMISSION START - Proposal: {proposal.id}")
        logger.info(f"📄 Proposal: {proposal.proposal_no} - {proposal.name}")
        logger.info(f"💰 Amount: {proposal.amount} Lacs, Category: {proposal.category}")
        logger.info(f"👤 Submitted by: user_id={current_user_id}")
        logger.info(f"🏢 Workspace: {workspace_id}, Account: {account_id}")
        logger.info(f"📝 Notes: {notes or 'No notes provided'}")
        logger.info("="*80)

        try:
            # 0. Set submitted_by FIRST (needed for workflow resolution)
            # This ensures workflow definition can access submitter details
            if not proposal.submitted_by:
                proposal.submitted_by = current_user_id
                proposal.submitted_at = datetime.now(timezone.utc).replace(tzinfo=None)
                proposal.notes_for_approval = notes
                logger.info(f"✓ Set proposal.submitted_by = {current_user_id}")

            # 1. Get or create workflow definition (idempotent - no DB writes yet)
            logger.info(f"🔍 [STEP 1/7] Getting or creating workflow definition...")
            workflow_def = await self._get_or_create_workflow_definition(
                proposal, workspace_id, account_id, current_user_id
            )
            logger.info(f"✅ Workflow definition ready: {workflow_def.id} - {workflow_def.name}")

            # 2. Validate approver assignments BEFORE starting workflow
            # Ensures all business roles have assigned users (prevents Temporal failures)
            logger.info(f"🔍 [STEP 2/7] Validating approver assignments...")
            await self._validate_approver_assignments(
                workflow_def, proposal, account_id, workspace_id
            )
            logger.info(f"✅ All approver assignments validated")

            # 3. Validate Temporal availability BEFORE any DB writes
            # This ensures we fail fast if Temporal is unavailable, preventing orphaned records
            logger.info(f"🔍 [STEP 3/7] Validating Temporal availability...")
            temporal_available = await self._validate_temporal_availability()
            if not temporal_available:
                raise BusinessException(
                    message="Workflow orchestration service is currently unavailable. Please try again later.",
                    code="TEMPORAL_UNAVAILABLE"
                )
            logger.info(f"✅ Temporal service is available")

            # 4. Create workflow run (deterministic ID - idempotent)
            logger.info(f"🎯 [STEP 4/7] Creating workflow run record...")
            workflow_run = await self._create_workflow_run(
                workflow_def, proposal, current_user_id, account_id, workspace_id, notes
            )
            logger.info(f"✅ Workflow run created: {workflow_run.id} (Run #{workflow_run.run_number})")

            # 5. Create step runs (deterministic IDs - idempotent)
            logger.info(f"📋 [STEP 5/7] Creating workflow step runs...")
            step_count = await self._create_step_runs(
                workflow_def, workflow_run, proposal, current_user_id, account_id, workspace_id
            )
            logger.info(f"✅ Created {step_count} step runs for workflow execution")

            # 6. Start Temporal workflow (should succeed since we validated availability)
            # If this fails, transaction will rollback (no orphaned records)
            logger.info(f"🚀 [STEP 6/7] Starting Temporal workflow execution...")
            temporal_workflow_id = await self._start_temporal_workflow(
                workflow_def=workflow_def,
                workflow_run=workflow_run,
                proposal=proposal
            )
            logger.info(f"✅ Temporal workflow started: {temporal_workflow_id}")

            # Store Temporal workflow ID for signal routing
            workflow_run.temporal_workflow_id = temporal_workflow_id
            logger.info(f"📝 Stored Temporal workflow ID in workflow_run for signal routing")

            # 7. Update proposal status ONLY AFTER workflow infrastructure is ready
            logger.info(f"🔄 [STEP 7/7] Updating proposal with workflow information...")
            await self._update_proposal_for_workflow(
                proposal, workflow_def, workflow_run, current_user_id, notes
            )
            logger.info(f"✅ Proposal updated: status='{proposal.status}', locked={proposal.is_locked}")

            # FastAPI will commit at end of request

            logger.info("="*80)
            logger.info(f"🎆 WORKFLOW SUBMISSION COMPLETE")
            logger.info(f"🏭 Workflow Definition: {workflow_def.id} - {workflow_def.name}")
            logger.info(f"🎯 Workflow Run: {workflow_run.id} (Run #{workflow_run.run_number})")
            logger.info(f"📋 Steps Created: {step_count}")
            logger.info(f"📄 Proposal Status: {proposal.status}")
            logger.info(f"🔒 Is Locked: {proposal.is_locked}")
            logger.info(f"⏱️  Temporal: {'Started: ' + temporal_workflow_id if temporal_workflow_id else 'Not started (database-only mode)'}")
            logger.info(f"✅ Trigger step auto-completed, proposal ready for approval")
            logger.info("="*80)

            result_data = {
                "workflow_definition_id": workflow_def.id,
                "workflow_run_id": workflow_run.id,
                "run_number": workflow_run.run_number,
                "steps_created": step_count,
                "proposal_status": proposal.status,
                "is_locked": proposal.is_locked
            }

            return ServiceResult.success_result(
                message=f"Proposal {proposal.proposal_no} submitted to workflow successfully",
                data=result_data,
                metadata={
                    "proposal_id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "workflow_run_id": str(workflow_run.id),
                    "steps_created": step_count,
                    "submission_time": datetime.now(timezone.utc).isoformat()
                }
            )

        except ValidationException as e:
            logger.error(f"Validation error submitting proposal to workflow: {e}")

            # Try to unlock the proposal if submission failed
            await self._rollback_proposal_on_error(proposal)

            return ServiceResult.error_result(
                message=str(e),
                errors=[f"Validation error: {str(e)}"],
                metadata={
                    "proposal_id": str(proposal.id),
                    "validation_error": True
                }
            )

        except BusinessException as e:
            logger.error(f"Business error submitting proposal to workflow: {e}")

            # Try to unlock the proposal if submission failed
            await self._rollback_proposal_on_error(proposal)

            return ServiceResult.error_result(
                message=str(e),
                errors=[f"Business error: {str(e)}"],
                metadata={
                    "proposal_id": str(proposal.id),
                    "business_error": True
                }
            )

        except Exception as e:
            logger.error(f"Failed to submit proposal to workflow: {e}", exc_info=True)

            # Try to unlock the proposal if submission failed
            await self._rollback_proposal_on_error(proposal)

            return ServiceResult.error_result(
                message="Failed to submit proposal to workflow",
                errors=[f"System error: {str(e)}"],
                metadata={
                    "proposal_id": str(proposal.id),
                    "error_type": type(e).__name__
                }
            )

    async def _rollback_proposal_on_error(self, proposal: CapExProposal):
        """Helper method to rollback proposal state on error."""
        try:
            proposal.is_locked = False
            proposal.workflow_definition_id = None
            proposal.workflow_run_id = None
            proposal.workflow_state = {}
            # FastAPI will rollback on exception
        except Exception as rollback_error:
            logger.error(f"Failed to rollback proposal state: {rollback_error}")

    async def _get_or_create_workflow_definition(
        self,
        proposal: CapExProposal,
        workspace_id: Optional[UUID],
        account_id: UUID,
        current_user_id: UUID
    ) -> WorkflowDefinition:
        """
        Get workflow definition for this proposal.

        Delegates to CapExWorkflowResolutionService which:
        1. Matches approval matrix (amount, category, department, priority)
        2. Resolves approvers for each level
        3. Injects cross-utilization steps if needed
        4. Generates workflow definition with dynamic name
        5. Creates and returns WorkflowDefinition entity

        No hardcoded workflow names - all workflows generated from
        approval matrix business rules.
        """

        logger.info(
            f"Getting workflow definition for proposal {proposal.id} | "
            f"amount={proposal.amount} | category={proposal.category} | "
            f"cross_util={proposal.cross_util_type}"
        )

        # Delegate to resolution service (returns WorkflowDefinition entity)
        return await self._workflow_resolution_service.create_workflow_definition_for_proposal(
            proposal=proposal,
            account_id=account_id,
            workspace_id=workspace_id,
            current_user_id=current_user_id
        )

    async def _validate_approver_assignments(
        self,
        workflow_def: WorkflowDefinition,
        proposal: CapExProposal,
        account_id: UUID,
        workspace_id: Optional[UUID]
    ) -> None:
        """
        Validate that all business role assignments in the workflow have valid approvers.

        This validation happens BEFORE starting the Temporal workflow to prevent
        failures during workflow execution when approvers cannot be resolved.

        Raises:
            BusinessException: If any business role lacks assigned users
        """
        from core_platform.services.workflow.core.approver_resolution_service import ApproverResolutionService

        approver_service = ApproverResolutionService(self.session)
        missing_roles = []

        # Extract workflow steps from the definition
        definition = workflow_def.definition or {}
        items = definition.get('items', [])

        for item in items:
            # Check if item has polymorphic assignment with BUSINESS_ROLE
            assignment = item.get('assignment')
            if not assignment or not isinstance(assignment, dict):
                continue

            assignment_type = assignment.get('type')
            if assignment_type != 'BUSINESS_ROLE':
                continue

            business_role_id = assignment.get('business_role_id')
            if not business_role_id:
                continue

            # Determine scope and context
            scope = assignment.get('scope', 'department')
            department_id = proposal.department_id if scope == 'department' else None

            try:
                # Try to resolve approvers - this will raise if none found
                await approver_service.resolve_approvers_for_role(
                    business_role_id=UUID(business_role_id) if isinstance(business_role_id, str) else business_role_id,
                    department_id=department_id,
                    workspace_id=workspace_id if scope == 'workspace' else None,
                    account_id=account_id if scope == 'account' else None
                )
            except BusinessException as e:
                # Collect missing role info for better error message
                role_code = assignment.get('business_role_code', 'Unknown')
                step_name = item.get('name', item.get('id', 'Unknown step'))
                missing_roles.append({
                    'step': step_name,
                    'role': role_code,
                    'scope': scope,
                    'error': str(e)
                })

        if missing_roles:
            # Build user-friendly error message
            role_names = [f"{r['role']} ({r['scope']})" for r in missing_roles]
            raise BusinessException(
                message=f"Cannot submit proposal: Missing approver assignments for: {', '.join(role_names)}. "
                        f"Please assign users to these roles before submitting.",
                code="MISSING_APPROVER_ASSIGNMENT"
            )

        logger.info(f"✅ All business role assignments have valid approvers")

    async def _create_workflow_run(
        self,
        workflow_def: WorkflowDefinition,
        proposal: CapExProposal,
        current_user_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        notes: Optional[str]
    ) -> WorkflowRun:
        """
        Create workflow run for the proposal.

        IDEMPOTENCY: Uses deterministic ID generation to prevent duplicate runs
        if submission is retried (user double-click, network retry, etc).

        Deterministic ID formula:
          UUID v5(NAMESPACE, f"workflow_run:{proposal_id}:{workflow_def_id}")

        This ensures same proposal + workflow definition always gets same run ID.
        """

        logger.info(f"Creating WorkflowRun...")

        # Generate deterministic UUID for idempotency
        # Same proposal + workflow def = same UUID (prevents duplicates)
        from uuid import uuid5, NAMESPACE_DNS
        idempotency_key = f"workflow_run:{str(proposal.id)}:{str(workflow_def.id)}"
        workflow_run_id = uuid5(NAMESPACE_DNS, idempotency_key)

        run_number = f"WF-{proposal.id.hex[:8]}-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        # Check if workflow run already exists (idempotency)
        from core_platform.repositories.workflow import WorkflowRunRepository
        workflow_run_repo = WorkflowRunRepository(self.session)
        existing_run = await workflow_run_repo.get_by_id(workflow_run_id)

        if existing_run:
            logger.info(
                f"✓ WorkflowRun already exists (idempotent): {workflow_run_id}",
                extra={
                    "workflow_run_id": str(workflow_run_id),
                    "proposal_id": str(proposal.id),
                    "idempotent": True
                }
            )
            return existing_run

        # Runtime context (workflow-level data)
        context_data = {
            "submission_notes": notes,  # User input
            "submitted_at": (proposal.submitted_at or datetime.now(timezone.utc)).isoformat()
        }

        # Entity snapshot (immutable proposal state at submission)
        from core_platform.repositories.core.user import UserRepository
        user_repo = UserRepository(self.session)
        submitter = None
        if proposal.submitted_by:
            submitter = await user_repo.get_by_id(proposal.submitted_by)
        if not submitter and proposal.created_by:
            submitter = await user_repo.get_by_id(proposal.created_by)

        submitter_name = "Unknown User"
        if submitter:
            submitter_name = f"{submitter.first_name} {submitter.last_name}".strip()
            if not submitter_name:
                submitter_name = submitter.email or "Unknown User"

        entity_snapshot = {
            "proposal_no": proposal.proposal_no,
            "name": proposal.name,
            "amount": float(str(proposal.amount)),  # Will be in rupees after standardization
            "currency": proposal.currency,
            "category": proposal.category,
            "priority": proposal.priority,
            "department_id": str(proposal.department_id) if proposal.department_id else None,
            "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
            "submitted_at": (proposal.submitted_at or datetime.now(timezone.utc)).isoformat(),
            "submitted_by": str(proposal.submitted_by) if proposal.submitted_by else str(proposal.created_by),
            "submitted_by_name": submitter_name,
            "cross_util_type": proposal.cross_util_type or "none",
            "description": proposal.description[:200] if proposal.description else None  # Truncate for snapshot
        }

        workflow_run = WorkflowRun(
            id=workflow_run_id,
            workflow_definition_id=workflow_def.id,
            workspace_id=workspace_id,
            account_id=account_id,
            run_number=run_number,
            entity_type=ENTITY_TYPE,
            entity_id=proposal.id,
            current_step=None,  # Will be set when first step starts
            status="running",
            started_at=datetime.now(timezone.utc).replace(tzinfo=None),
            started_by=current_user_id,
            created_by=current_user_id,
            context=context_data,  # ✅ Minimal runtime data
            entity_snapshot=entity_snapshot  # ✅ Immutable snapshot
        )

        self.session.add(workflow_run)
        # FastAPI will commit at end of request

        logger.info(f"✓ Created WorkflowRun: {workflow_run.id}")
        return workflow_run

    async def _expand_approval_chain_step(
        self,
        approval_chain_item: Dict[str, Any],
        proposal: CapExProposal,
        account_id: UUID,
        workspace_id: UUID
    ) -> List[Dict[str, Any]]:
        """
        Expand approval_chain item into concrete StepRuns or placeholders.

        Uses resolver system to determine which steps can be resolved now
        vs. which need to be deferred to runtime.

        Args:
            approval_chain_item: The approval_chain dict from workflow definition
            proposal: The proposal being submitted
            account_id: Account ID for context
            workspace_id: Workspace ID for context

        Returns:
            List of step dictionaries (mix of concrete steps and placeholders)
        """
        logger.info(f"🔧 Expanding approval_chain: {approval_chain_item.get('name')}")

        # Load approval matrix from metadata
        metadata = approval_chain_item.get('metadata', {})
        matrix_id = metadata.get('matrix_id')
        deferred_resolution = metadata.get('deferred_resolution', False)

        # Handle deferred resolution (for cross-util proposals where regular matrix is resolved at runtime)
        if deferred_resolution or not matrix_id or matrix_id == 'None' or matrix_id is None:
            logger.info(
                f"⏸️  Matrix resolution deferred to runtime | "
                f"deferred_resolution={deferred_resolution} | "
                f"matrix_id={matrix_id} | "
                f"creating placeholder"
            )
            return [self._create_placeholder_step(approval_chain_item, "Matrix resolution deferred to runtime")]

        # Validate matrix_id is a valid UUID string
        try:
            matrix_uuid = UUID(str(matrix_id))
        except (ValueError, TypeError) as e:
            logger.warning(
                f"⚠️ Invalid matrix_id format: {matrix_id} | "
                f"error={e} | creating placeholder"
            )
            return [self._create_placeholder_step(approval_chain_item, f"Invalid matrix_id: {matrix_id}")]

        # Fetch approval matrix
        matrix_repo = ApprovalMatrixRepository(self.session)
        approval_matrix = await matrix_repo.get_by_id(matrix_uuid)
        if not approval_matrix:
            logger.warning(f"⚠️ Approval matrix {matrix_id} not found - creating placeholder")
            return [self._create_placeholder_step(approval_chain_item, f"Matrix {matrix_id} not found")]

        logger.info(f"📋 Loaded approval matrix: {approval_matrix.name}")

        # Build resolution context
        context = {
            "account_id": str(account_id) if account_id else None,
            "workspace_id": str(workspace_id) if workspace_id else None,
            "proposal_id": str(proposal.id),
            "department_id": str(proposal.department_id) if proposal.department_id else None,
            "amount": float(proposal.amount),
            "cross_util_type": proposal.cross_util_type,
        }

        # Expand each level
        expanded_steps = []
        for level_idx, level_config in enumerate(approval_matrix.approval_levels or []):
            # Get required fields from level config
            resolver_code = level_config.get('resolver')
            business_role_code = level_config.get('business_role_code')
            level_name = level_config.get('name', f"Level {level_idx + 1}")

            # Validate required fields
            if not business_role_code:
                logger.error(f"  ❌ Level {level_idx + 1}: {level_name} - No business_role_code configured in approval matrix")
                logger.error(f"     Please update approval matrix '{approval_matrix.name}' via Admin UI to add business_role_code field")
                raise BusinessException(
                    message=f"Approval matrix '{approval_matrix.name}' level {level_idx + 1} ({level_name}) is missing required 'business_role_code' field. Please configure it via Admin UI.",
                    code="MISSING_BUSINESS_ROLE_CONFIG"
                )

            business_role = await self._get_business_role(account_id, business_role_code)

            if not resolver_code:
                resolver_code = self._infer_resolver_from_business_role(business_role)
                logger.info(
                    f"  ℹ️ Level {level_idx + 1}: {level_name} - no resolver configured, "
                    f"defaulting to '{resolver_code}' (role scope='{getattr(business_role, 'scope', 'unknown')}')"
                )

            logger.info(f"  📍 Level {level_idx + 1}: {level_name} (resolver={resolver_code}, role={business_role_code})")

            # Get resolver
            resolver = ResolverRegistry.get(resolver_code)
            if not resolver:
                logger.warning(f"    ⚠️ Resolver '{resolver_code}' not found - creating placeholder")
                expanded_steps.append(
                    self._create_placeholder_step(
                        approval_chain_item,
                        f"Resolver '{resolver_code}' not found",
                        level_idx
                    )
                )
                continue

            # Build level-specific context
            level_context = {**context, "business_role_code": business_role_code}

            # Add resolver-specific context
            if resolver_code == "source":
                level_context["department_id"] = str(proposal.department_id) if proposal.department_id else None
            elif resolver_code == "donors":
                # IMPORTANT: multi-department resolver should ALWAYS be resolved at runtime, not at submission time
                # Reason: Source HOD can change allocations during approval, so donor departments
                # should be determined based on final allocations (after source HOD approval),
                # not initial selections. Creating concrete steps at submission would be incorrect
                # if source HOD modifies allocations.
                logger.info(
                    f"    ⏸️  multi-department resolver - ALWAYS deferred to runtime | "
                    f"reason: Source HOD can change allocations, so donor departments must be "
                    f"determined at runtime based on final allocations"
                )
                # Don't set department_ids - this ensures can_resolve() returns False
                # and we always create a placeholder for runtime expansion
                level_context["department_ids"] = []
            else:
                # For other resolvers, build context normally
                pass

            # Check if resolver can resolve now
            # For donor department approvals, this will ALWAYS be False (empty department_ids)
            # because we always want runtime expansion to get final allocations
            if resolver.can_resolve(level_context) and resolver_code != "donors":
                logger.info(f"    ✅ Can resolve now - creating concrete step(s)")
                concrete_steps = await self._create_concrete_steps_from_level(
                    level_config,
                    level_context,
                    approval_chain_item,
                    level_idx,
                    resolver_code,
                    business_role=business_role
                )
                expanded_steps.extend(concrete_steps)
            else:
                logger.info(f"    ⏸️  Cannot resolve now - creating placeholder")
                placeholder = self._create_placeholder_step(
                    approval_chain_item,
                    f"Awaiting {resolver_code} resolution",
                    level_idx,
                    level_config
                )

                # For donors resolver, ensure placeholder is configured for parallel expansion
                if resolver_code == "donors":
                    # NOTE: execution_type must be 'sequential' (ApprovalChainStep requirement)
                    # Parallel execution is handled by the expanded approval steps themselves
                    # (multiple steps at same level with different level_order = parallel execution)

                    # Store resolver info in metadata for runtime expansion
                    placeholder['metadata']['resolver'] = resolver_code
                    placeholder['metadata']['business_role_code'] = business_role_code
                    placeholder['metadata']['runtime_expansion'] = True
                    placeholder['metadata']['expansion_type'] = 'departments'
                    # Indicate that expanded steps should execute in parallel
                    placeholder['metadata']['expanded_steps_execution'] = 'parallel'
                    # Store reason: source HOD can change allocations, so we need runtime expansion
                    placeholder['metadata']['deferred_reason'] = 'Source HOD can modify allocations during approval'
                    logger.info(
                        f"    ⏸️  Created multi-department placeholder | "
                        f"expanded_steps_execution=parallel | "
                        f"reason: Source HOD can change allocations | "
                        f"will expand at runtime into multiple parallel steps (one per donor department) "
                        f"based on final allocations after source HOD approval"
                    )

                expanded_steps.append(placeholder)

        logger.info(f"✅ Expanded into {len(expanded_steps)} step(s)")

        # Enrich steps with cross-util metadata (if applicable)
        # Get cross_util_request_id from proposal relationship or query it directly
        cross_util_request_id = None
        if proposal.is_cross_util:
            # Try to get from proposal relationship (if loaded)
            if proposal.cross_util_request:
                cross_util_request_id = str(proposal.cross_util_request.id)
                logger.info(f"  ✓ Found cross_util_request_id from proposal relationship: {cross_util_request_id}")
            else:
                # Query directly if relationship not loaded
                from ..budget import CrossUtilizationService
                cross_util_service = CrossUtilizationService(self.session)
                try:
                    existing_request_id = await cross_util_service.get_request_id_by_triggering_entity(
                        triggering_entity_type='CapExProposal',
                        triggering_entity_id=proposal.id
                    )
                    if existing_request_id:
                        cross_util_request_id = str(existing_request_id)
                        logger.info(f"  ✓ Found cross_util_request_id by query: {cross_util_request_id}")
                    else:
                        logger.warning(
                            f"  ⚠️ cross_util_request not found for proposal {proposal.id} | "
                            f"is_cross_util={proposal.is_cross_util} | "
                            f"cross_util_type={proposal.cross_util_type}"
                        )
                except Exception as e:
                    logger.warning(f"  ⚠️ Error querying cross_util_request: {e}")

        enrich_steps_with_cross_util_metadata(
            expanded_steps,
            proposal,
            approval_matrix.approval_levels or [],
            cross_util_request_id,
        )

        return expanded_steps

    async def _get_business_role(
        self,
        account_id: Optional[UUID],
        business_role_code: Optional[str]
    ) -> Optional[BusinessRole]:
        """
        Fetch and cache BusinessRole entities by (account_id, role_code).
        """
        if not account_id or not business_role_code:
            return None

        try:
            normalized_account_id = account_id if isinstance(account_id, UUID) else UUID(str(account_id))
        except (ValueError, TypeError):
            logger.warning(
                f"    ⚠️ Invalid account_id '{account_id}' while resolving business role '{business_role_code}'"
            )
            return None

        cache_key = f"{normalized_account_id}:{business_role_code}"
        if cache_key in self._business_role_cache:
            return self._business_role_cache[cache_key]

        try:
            role = await self._business_role_repo.find_by_code(
                account_id=normalized_account_id,
                code=business_role_code
            )
        except Exception as exc:
            logger.warning(
                f"    ⚠️ Failed to look up business role '{business_role_code}': {exc}"
            )
            role = None

        self._business_role_cache[cache_key] = role
        return role

    def _infer_resolver_from_business_role(
        self,
        business_role: Optional[BusinessRole]
    ) -> str:
        """
        Infer resolver based on business role scope.
        Maps to new canonical resolver codes: source, donors, strategic.
        """
        if not business_role or not getattr(business_role, "scope", None):
            return "strategic"  # Default to strategic (central) level

        scope = (business_role.scope or "").lower()
        scope_map = {
            "department": "source",
            "project": "source",
            "multi_department": "donors",
            "account": "strategic",
            "workspace": "strategic",
        }

        inferred = scope_map.get(scope, "strategic")
        if scope not in scope_map:
            logger.debug(
                f"    ℹ️ Unmapped business role scope '{scope}' - defaulting resolver to '{inferred}'"
            )
        return inferred

    def _generate_step_name(
        self,
        business_role: Optional[BusinessRole],
        resolver_code: str,
        level_config: Dict[str, Any],
        level_idx: int
    ) -> str:
        """
        Auto-generate a descriptive step name based on business role and resolver.

        Format examples:
        - "HOD Approval" (role resolver)
        - "HOD (Requesting Department)" (source resolver)
        - "HOD (Contributing Departments)" (donors resolver)
        - "VP (Strategic)" (strategic resolver)

        Args:
            business_role: BusinessRole entity (if available)
            resolver_code: Resolver code (role, source, donors, strategic)
            level_config: Approval level configuration
            level_idx: Level index (0-based)

        Returns:
            Generated step name
        """
        # 1. Check if user provided explicit name in level_config (respect user choice)
        if level_config.get('name'):
            return level_config['name']

        # 2. Get role name (prefer entity name, fallback to code)
        role_name = None
        if business_role and business_role.name:
            role_name = business_role.name
        elif business_role and business_role.code:
            role_name = business_role.code
        else:
            role_name = level_config.get('business_role_code', 'Approver')

        # 3. Add resolver context suffix
        resolver_suffix_map = {
            'role': '',  # No suffix for simple role-based
            'source': ' (Requesting Department)',
            'donors': ' (Contributing Departments)',
            'strategic': ' (Strategic)'
        }

        suffix = resolver_suffix_map.get(resolver_code, '')

        # 4. Combine role + suffix
        step_name = f"{role_name}{suffix}"

        return step_name

    async def _get_donor_department_ids(self, proposal: CapExProposal) -> List[UUID]:
        """
        Extract donor department IDs from proposal's cross-util project selections.

        For cross-util proposals, users select projects during proposal creation.
        These selections are stored in `cross_util_initiator_selections` as JSONB.
        We need to find which departments own those projects.

        Args:
            proposal: The cross-util proposal with project selections

        Returns:
            List of unique donor department UUIDs
        """
        from core_platform.repositories.finance.capex.aop.aop_project import AOPProjectRepository

        # Get project selections from proposal
        selections = proposal.cross_util_initiator_selections or []
        if not selections:
            logger.info("  No project selections - donor HOD steps will be placeholders")
            return []

        # Extract unique project IDs
        project_ids = []
        for selection in selections:
            project_id = selection.get('project_id')
            if project_id:
                project_ids.append(UUID(project_id) if isinstance(project_id, str) else project_id)

        if not project_ids:
            logger.info("  No valid project IDs in selections")
            return []

        # Query projects to get their department IDs
        project_repo = AOPProjectRepository(self.session)
        donor_dept_ids = set()

        for project_id in project_ids:
            project = await project_repo.get_by_id(project_id)
            if project and project.department_id:
                donor_dept_ids.add(project.department_id)

        donor_dept_ids_list = list(donor_dept_ids)
        logger.info(f"  Found {len(donor_dept_ids_list)} unique donor department(s) from {len(project_ids)} project selection(s)")
        return donor_dept_ids_list

    async def _create_concrete_steps_from_level(
        self,
        level_config: Dict[str, Any],
        context: Dict[str, Any],
        approval_chain_item: Dict[str, Any],
        level_idx: int,
        resolver_code: str,
        business_role: Optional[BusinessRole] = None
    ) -> List[Dict[str, Any]]:
        """
        Create concrete approval step(s) from a level config.

        Creates approval steps based on business role requirement.
        User assignment happens later (either at submission if users found, or at runtime).

        Args:
            level_config: Approval level configuration
            context: Resolution context
            approval_chain_item: Parent approval_chain item
            level_idx: Level index (for IDs)
            resolver_code: Resolver code

        Returns:
            List of concrete step dictionaries
        """
        resolver = ResolverRegistry.get(resolver_code)

        # Try to resolve users, but don't fail if not found
        users = await resolver.resolve(self.session, context)

        steps = []
        chain_id = approval_chain_item.get('id', 'approval_chain')
        business_role_code = context.get('business_role_code')
        account_id = context.get('account_id')

        # CRITICAL: Look up business role entity to get role_id and role_name
        # This ensures we store the UUID for proper matching, not just the code
        if (business_role is None) and business_role_code and account_id:
            business_role = await self._get_business_role(account_id, business_role_code)
            if business_role:
                logger.debug(
                    f"    ✅ Looked up business role: {business_role.name} (id={business_role.id}, code={business_role.code})"
                )
            else:
                logger.warning(
                    f"    ⚠️ Business role '{business_role_code}' not found in account {account_id} - will use code only"
                )

        # CRITICAL: Always create BusinessRoleAssignment based on approval matrix requirement
        # Store resolved users in metadata only (for tracking/debugging)
        # Permission checks happen at runtime based on assignment type
        step_id = f"{chain_id}_level_{level_idx + 1}"
        
        # Auto-generate step name based on business role + resolver
        step_name = self._generate_step_name(
            business_role=business_role,
            resolver_code=resolver_code,
            level_config=level_config,
            level_idx=level_idx
        )

        # Build BusinessRoleAssignment (always, regardless of whether users were resolved)
        business_role_assignment = BusinessRoleAssignment(
            role_code=business_role_code,
            role_id=business_role.id if business_role else None,
            role_name=business_role.name if business_role else None
        )

        # Store resolved user IDs in metadata for tracking/debugging
        resolved_user_ids = [str(user.id) for user in users] if users else []

        # Get ApprovalStep fields from level_config
        decision_type = level_config.get('decision_type', 'any')
        sla_hours = level_config.get('sla_hours', 72)
        allows_delegation = level_config.get('can_delegate', level_config.get('allows_delegation', True))

        # For multi-department resolver, create one step per user (parallel)
        if resolver_code == "donors" and users:
            for user_idx, user in enumerate(users):
                step_id = f"{chain_id}_level_{level_idx + 1}_user_{user_idx + 1}"
                # Ensure step_name_with_user is always valid
                user_display = user.full_name or user.email or "User"
                step_name_with_user = f"{step_name} - {user_display}" if step_name else f"Level {level_idx + 1} - {user_display}"

                # Create ApprovalStep Pydantic instance
                approval_step = ApprovalStep(
                    id=step_id,
                    name=step_name_with_user,
                    level=level_idx + 1,
                    level_order=user_idx + 1,
                    assignment=business_role_assignment,
                    decision_type=decision_type,
                    sla_hours=sla_hours,
                    allows_delegation=allows_delegation,
                    status='pending',
                    metadata={
                        'resolved_user_ids': resolved_user_ids,
                        'resolver': resolver_code,
                        'business_role_code': business_role_code,
                        'business_role_id': str(business_role.id) if business_role else None,
                        'resolved_at_submission': bool(users),
                        'parent_group_id': chain_id,
                        'sequence': level_idx,
                        # CRITICAL: Include department_id for permission resolver scope filtering
                        'department_id': context.get('department_id'),
                    }
                )

                # Convert to dict for StepRun.context (exclude computed properties)
                step_dict = approval_step.model_dump(
                    mode='json',
                    exclude_none=True,
                    exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action'}
                )
                # Add sequence and parent_group_id at root level (for StepRun entity)
                step_dict['sequence'] = level_idx
                step_dict['parent_group_id'] = chain_id
                # Ensure JSON serializable (UUIDs → strings, etc.)
                step_dict = _ensure_json_serializable(step_dict)
                steps.append(step_dict)
        else:
            # Single step (department, account, or no users found)
            # Create ApprovalStep Pydantic instance
            approval_step = ApprovalStep(
                id=step_id,
                name=step_name,
                level=level_idx + 1,
                level_order=1,
                assignment=business_role_assignment,
                decision_type=decision_type,
                sla_hours=sla_hours,
                allows_delegation=allows_delegation,
                status='pending',
                metadata={
                    'resolved_user_ids': resolved_user_ids,
                    'resolver': resolver_code,
                    'business_role_code': business_role_code,
                    'business_role_id': str(business_role.id) if business_role else None,
                    'resolved_at_submission': bool(users),
                    'requires_runtime_assignment': not bool(users),
                    'parent_group_id': chain_id,
                    'sequence': level_idx,
                    # CRITICAL: Include department_id for permission resolver scope filtering
                    'department_id': context.get('department_id'),
                }
            )

            # Convert to dict for StepRun.context (exclude computed properties)
            step_dict = approval_step.model_dump(
                mode='json',
                exclude_none=True,
                exclude={'description', 'display_name', 'assignment_type', 'is_assigned_to_user', 'is_runtime_resolution', 'is_auto_complete', 'requires_human_action'}
            )
            # Add sequence and parent_group_id at root level (for StepRun entity)
            step_dict['sequence'] = level_idx
            step_dict['parent_group_id'] = chain_id
            # Ensure JSON serializable (UUIDs → strings, etc.)
            step_dict = _ensure_json_serializable(step_dict)
            steps.append(step_dict)

        logger.info(
            f"    Created {len(steps)} approval step(s) with business role requirement: {business_role_code} "
            f"(resolved {len(resolved_user_ids)} user(s) at submission)"
        )
        return steps

    def _format_business_role_label(self, role_code: Optional[str]) -> Optional[str]:
        """Return human-friendly label for a business role code."""
        if not role_code:
            return None
        label = str(role_code).replace("_", " ").replace("-", " ").strip()
        if not label:
            return None
        if label.isupper():
            return label
        return label.title()

    def _derive_step_name(self, step: Dict[str, Any], idx: int) -> str:
        """
        Derive a meaningful fallback step name when explicit name is missing.
        Priority:
        1. Business role label (metadata.assignment)
        2. Step type
        3. Generic Step N
        """
        metadata = step.get('metadata', {}) or {}
        assignment = step.get('assignment', {}) or {}
        role_code = (
            metadata.get('business_role_code')
            or assignment.get('role_code')
            or assignment.get('role_slug')
            or assignment.get('role')
            or step.get('assigned_to_role')
            or step.get('assigned_to_business_role')
        )

        role_label = self._format_business_role_label(role_code)
        step_type = step.get('type') or 'Step'
        step_type_label = step_type.title() if isinstance(step_type, str) else 'Step'

        if role_label:
            return f"{role_label} {step_type_label}".strip()

        return f"{step_type_label} {idx + 1}".strip()

    def _create_placeholder_step(
        self,
        approval_chain_item: Dict[str, Any],
        reason: str,
        level_idx: Optional[int] = None,
        level_config: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Create a placeholder approval_chain step for runtime expansion.

        Args:
            approval_chain_item: Parent approval_chain item
            reason: Why this is a placeholder
            level_idx: Optional level index
            level_config: Optional level configuration

        Returns:
            Placeholder step dictionary
        """
        chain_id = approval_chain_item.get('id', 'approval_chain')
        step_id = f"{chain_id}_placeholder" if level_idx is None else f"{chain_id}_level_{level_idx + 1}_placeholder"

        chain_name = approval_chain_item.get('name')
        chain_name = chain_name.strip() if isinstance(chain_name, str) else None
        if not chain_name:
            chain_name = "Approval Chain"

        level_label: Optional[str] = None
        if level_config:
            raw_level_name = level_config.get('name')
            if isinstance(raw_level_name, str) and raw_level_name.strip():
                level_label = raw_level_name.strip()
            else:
                level_label = self._format_business_role_label(level_config.get('business_role_code'))

        # Fallback to approval chain metadata business role if level config absent
        if not level_label:
            level_label = self._format_business_role_label(
                approval_chain_item.get('metadata', {}).get('business_role_code')
            )

        if level_label and chain_name:
            step_name = f"{chain_name} - {level_label}"
        elif level_label:
            step_name = level_label
        else:
            step_name = chain_name

        # Final fallback to ensure step_name is never None or empty
        if not step_name or not isinstance(step_name, str) or not step_name.strip():
            if level_idx is not None:
                step_name = f"Approval Step {level_idx + 1} (Placeholder)"
            else:
                step_name = "Approval Step (Placeholder)"

        # Extract required fields for ApprovalChainStep Pydantic model
        # Extract level: from level_idx, level_config, or approval_chain_item
        if level_idx is not None:
            level = level_idx + 1
        elif level_config and 'level' in level_config:
            level = level_config['level']
        else:
            level = approval_chain_item.get('level', 1)  # Fallback to 1

        # Extract strategy from approval_chain_item (required field)
        strategy = approval_chain_item.get('strategy', 'approval_matrix')

        # Extract execution_type (has default in Pydantic, but be explicit)
        execution_type = approval_chain_item.get('execution_type', 'sequential')

        # Extract expansion_config
        expansion_config = approval_chain_item.get('expansion_config', {})

        return {
            'id': step_id,
            'name': step_name,
            'type': 'approval_chain',
            'execution_type': execution_type,
            'steps': [],  # Empty - will be populated at runtime
            'strategy': strategy,  # REQUIRED for ApprovalChainStep
            'expansion_config': expansion_config,
            'level': level,  # REQUIRED for ApprovalChainStep
            'sequence': level_idx if level_idx is not None else approval_chain_item.get('sequence', 0),
            'parent_group_id': approval_chain_item.get('id'),
            'status': 'pending',
            'icon': approval_chain_item.get('icon', '🔗'),
            'color': approval_chain_item.get('color', 'purple'),
            'metadata': {
                'placeholder': True,
                'reason': reason,
                'pending_expansion': True,
                'level_config': level_config,
                **approval_chain_item.get('metadata', {})
            }
        }

    async def _create_step_runs(
        self,
        workflow_def: WorkflowDefinition,
        workflow_run: WorkflowRun,
        proposal: CapExProposal,
        current_user_id: UUID,
        account_id: UUID,
        workspace_id: UUID
    ) -> int:
        """Create step runs based on workflow definition."""

        logger.info(f"Processing workflow steps...")

        # Get steps from workflow definition
        # Extract steps from 'items' (can contain Steps or StepGroups)
        workflow_steps = []
        if isinstance(workflow_def.definition, dict):
            items = workflow_def.definition.get('items', [])

            for item in items:
                # Check if item is an approval_chain (dynamic group)
                if item.get('type') == 'approval_chain':
                    # Expand approval_chain into concrete steps or placeholders
                    logger.info(f"   🔧 Expanding approval_chain: {item.get('name')}")
                    expanded = await self._expand_approval_chain_step(
                        item,
                        proposal,
                        account_id,
                        workspace_id
                    )
                    workflow_steps.extend(expanded)
                    logger.info(f"   ✅ Expanded into {len(expanded)} step(s)")

                # Check if item is a StepGroup (has nested 'steps')
                elif 'steps' in item and isinstance(item['steps'], list):
                    workflow_steps.extend(item['steps'])

                else:
                    # It's a direct Step
                    workflow_steps.append(item)

            if workflow_steps:
                logger.info(f"  Extracted {len(workflow_steps)} steps from items")

        # If no pre-defined steps, check for approval_matrix in definition
        if not workflow_steps and isinstance(workflow_def.definition, dict):
            # Look for approval_matrix in multiple possible locations
            approval_matrix = workflow_def.definition.get('approval_matrix', [])

            # If not at root level, check in workflow.activities for the approval_matrix activity
            if not approval_matrix and 'workflow' in workflow_def.definition:
                workflow_data = workflow_def.definition['workflow']
                if 'activities' in workflow_data:
                    for activity in workflow_data['activities']:
                        if activity.get('id') == 'approval_matrix' and 'matrix' in activity:
                            approval_matrix = activity['matrix']
                            break

            if approval_matrix:
                logger.info(f"  Generating steps from approval matrix...")
                logger.info(f"  Amount: {proposal.amount} Lacs")

                # Find the matching range for the proposal amount
                workflow_steps = []
                proposal_amount = float(proposal.amount)

                for matrix_entry in approval_matrix:
                    # Handle both formats: range array or min_amount/max_amount
                    if 'range' in matrix_entry:
                        # New format: "range": [min, max]
                        range_values = matrix_entry['range']
                        min_amount = range_values[0] if len(range_values) > 0 else 0
                        max_amount = range_values[1] if len(range_values) > 1 else None
                    else:
                        # Old format: separate min_amount/max_amount fields
                        min_amount = matrix_entry.get('min_amount', 0)
                        max_amount = matrix_entry.get('max_amount')

                    # Check if proposal amount falls in this range
                    if min_amount is not None and proposal_amount < min_amount:
                        continue
                    if max_amount is not None and proposal_amount >= max_amount:
                        continue

                    # This is the matching range - use its steps
                    steps = matrix_entry.get('steps', matrix_entry.get('levels', []))
                    logger.info(f"  Found matching range: {min_amount} - {max_amount} Lacs with {len(steps)} approval levels")

                    for step in steps:
                        step_id = f"approval_{step.get('role', 'unknown').lower()}_{step.get('level', 1)}"
                        workflow_steps.append({
                            'id': step_id,
                            'name': f"{step.get('name', 'Approval')} Approval",
                            'type': 'approval',
                            'role': step.get('role', 'unknown'),
                            'level': step.get('level', 1),
                            'timeout_hours': step.get('timeout', step.get('timeout_hours', 48)),
                            'required': True,
                            'sequence': step.get('level', 1)
                        })

                    # Found matching range, stop looking
                    break

                logger.info(f"  Generated {len(workflow_steps)} steps from approval matrix")

        # Validate we have steps (resolution service should always provide them)
        if not workflow_steps:
            logger.error(f"❌ No steps found in workflow definition!")
            raise BusinessException(
                message=f"Workflow definition {workflow_def.id} has no steps. This should never happen with CapExWorkflowResolutionService.",
                code="NO_WORKFLOW_STEPS"
            )

        logger.info(f"  Creating {len(workflow_steps)} StepRun entities...")

        # ✅ PERFORMANCE OPTIMIZATION: Batch fetch users for all roles upfront (eliminates N+1 query)
        # Collect all unique role slugs from legacy steps (non-polymorphic assignment)
        role_slugs_to_fetch = set()
        for step in workflow_steps:
            # Skip if step uses new polymorphic assignment (runtime resolution)
            if step.get('assignment') and isinstance(step.get('assignment'), dict):
                continue  # Will be resolved at runtime

            # Skip if step uses new assigned_to_type field (runtime resolution for non-USER types)
            assigned_to_type = step.get('assigned_to_type')
            if assigned_to_type and assigned_to_type != 'user':
                continue  # Will be resolved at runtime

            # Legacy format: collect role slugs
            role = step.get('role')
            if role and role != 'unknown':
                role_slugs_to_fetch.add(role)

        # Batch fetch users for all roles in ONE query
        users_by_role: Dict[str, List] = {}
        if role_slugs_to_fetch:
            logger.info(
                f"  ⚡ Batch fetching users for {len(role_slugs_to_fetch)} role(s): "
                f"{', '.join(role_slugs_to_fetch)}"
            )

            from core_platform.repositories.core.user import UserRepository
            user_repo = UserRepository(self.session)

            # Determine workspace filter
            # Global roles (admin, account_admin, account_owner) don't need workspace filter
            global_roles = {'admin', 'account_admin', 'account_owner'}
            needs_workspace = any(r not in global_roles for r in role_slugs_to_fetch)
            ws_id = workspace_id if needs_workspace else None

            users_by_role = await user_repo.get_users_by_roles_bulk(
                role_slugs=list(role_slugs_to_fetch),
                account_id=account_id,
                workspace_id=ws_id
            )

            # Log results
            for role_slug, users in users_by_role.items():
                logger.info(f"    ✓ {role_slug}: {len(users)} user(s)")

        # Import for deterministic ID generation
        from uuid import uuid5, NAMESPACE_DNS

        # Check existing step runs for idempotency
        from core_platform.repositories.workflow import StepRunRepository
        step_run_repo = StepRunRepository(self.session)
        existing_step_runs = await step_run_repo.find_by_workflow_run_id(workflow_run.id)
        existing_step_ids = {sr.step_definition_id: sr for sr in existing_step_runs}

        if existing_step_runs:
            logger.info(
                f"  Found {len(existing_step_runs)} existing StepRuns (idempotent)",
                extra={
                    "workflow_run_id": str(workflow_run.id),
                    "existing_steps": len(existing_step_runs),
                    "idempotent": True
                }
            )

        for idx, step in enumerate(workflow_steps):
            step_id = step.get('id', f'step_{idx}')

            # Skip if step run already exists (idempotency)
            if step_id in existing_step_ids:
                logger.debug(f"  StepRun already exists for {step_id}, skipping")
                continue

            # Generate deterministic UUID for idempotency
            # Same workflow run + step ID = same UUID
            idempotency_key = f"step_run:{str(workflow_run.id)}:{step_id}"
            step_run_id = uuid5(NAMESPACE_DNS, idempotency_key)

            raw_step_name = step.get('name')
            step_name = raw_step_name.strip() if isinstance(raw_step_name, str) else None
            if not step_name:
                step_name = self._derive_step_name(step, idx)
            original_type = step.get('type', 'approval')

            # Debug: Log step structure for approval steps
            if step.get('type') == 'approval':
                assignment = step.get('assignment', {})
                logger.debug(
                    f"  📋 Step '{step_name}' structure:\n"
                    f"     - type: {step.get('type')}\n"
                    f"     - assignment.type: {assignment.get('type')}\n"
                    f"     - assignment: {assignment}\n"
                    f"     - All keys: {list(step.keys())}"
                )

            # Map step types to valid database values
            # Valid step types from STEP_TYPE_REGISTRY: trigger, approval, approval_chain, automation, conditional
            step_type = original_type
            if step_type == 'validation':
                step_type = 'automation'  # Map validation to automation (valid type)
            elif step_type not in ['approval', 'approval_chain', 'trigger', 'automation', 'conditional', 'notification', 'condition', 'parallel', 'sequential']:
                # Unknown type - map to automation as safe default
                logger.warning(f"  ⚠️ Unknown step type '{step_type}' - mapping to 'automation'")
                step_type = 'automation'

            # Get initial status from step (typed steps set this)
            initial_status = step.get('status', 'pending')

            # ✅ Resolve assignees - support BOTH polymorphic and legacy formats
            assigned_to = []

            # Check for NEW polymorphic assignment format first
            assignment = step.get('assignment')

            if assignment and isinstance(assignment, dict):
                # ✅ NEW polymorphic format!
                assignment_type = assignment.get('type')
                logger.debug(f"  Step '{step_name}' uses polymorphic assignment: {assignment_type}")

                if assignment_type == 'user':
                    # Direct user assignment - resolve now (static)
                    user_ids = assignment.get('users', [])
                    assigned_to = [str(uid) for uid in user_ids]
                    logger.info(f"  USER assignment: {len(assigned_to)} users (static)")

                elif assignment_type in ['role', 'business_role', 'dynamic']:
                    # Runtime resolution: Don't resolve users now!
                    role_info = (
                        assignment.get('role_slug') or
                        assignment.get('role_code') or
                        assignment.get('path') or
                        'N/A'
                    )
                    logger.info(f"  {assignment_type.upper()} assignment: {role_info} (runtime resolution)")
                    assigned_to = []  # Empty - will be resolved when step activates

                elif assignment_type == 'none':
                    logger.info(f"  NONE assignment - auto-executed")
                    assigned_to = []

            # Legacy format fallback (OLD assigned_to_type field)
            elif step.get('assigned_to_type'):
                assigned_to_type = step.get('assigned_to_type')
                logger.debug(f"  Step '{step_name}' uses legacy assigned_to_type format: {assigned_to_type}")

                if assigned_to_type == 'user':
                    # Direct user assignment - resolve now (static)
                    user_ids = step.get('assigned_to_users', [])
                    assigned_to = [str(uid) for uid in user_ids]
                    logger.info(
                        f"  Step '{step_name}' uses USER assignment "
                        f"({len(assigned_to)} users) - static assignment"
                    )

                elif assigned_to_type in ['role', 'business_role', 'dynamic']:
                    # Runtime resolution: Don't resolve users now!
                    role_info = (
                        step.get('assigned_to_role') or
                        step.get('assigned_to_business_role') or
                        step.get('business_role_code') or
                        step.get('assigned_to_dynamic') or
                        'N/A'
                    )
                    logger.info(
                        f"  Step '{step_name}' uses {assigned_to_type.upper()} assignment "
                        f"({role_info}) - users will be resolved at runtime"
                    )
                    assigned_to = []  # Empty - will be resolved when step activates

                elif assigned_to_type == 'none':
                    # No assignment - system/auto step
                    logger.info(
                        f"  Step '{step_name}' uses NONE assignment - "
                        f"auto-executed or system step"
                    )
                    assigned_to = []

                else:
                    # Unknown assignment type
                    logger.warning(
                        f"  Unknown assignment_type '{assignment_type}' for step '{step_name}' "
                        f"- falling back to empty assignment"
                    )
                    assigned_to = []

            elif step.get('type') == 'trigger':
                # Legacy trigger step: assigned_to_users already resolved in definition
                assigned_to = [str(uid) for uid in step.get('assigned_to_users', [])]

            elif step.get('type') == 'approval':
                # Legacy approval step with pre-resolved users (old format)
                # BUT: If step has business_role fields, treat as BUSINESS_ROLE (runtime resolution)
                has_business_role = bool(
                    step.get('assigned_to_business_role') or
                    step.get('business_role_code') or
                    step.get('metadata', {}).get('business_role_code') or
                    step.get('metadata', {}).get('business_role_id')
                )

                if has_business_role:
                    # This looks like a BUSINESS_ROLE step but missing assigned_to_type
                    # Treat as BUSINESS_ROLE - don't resolve now!
                    logger.warning(
                        f"⚠️ Step '{step_name}' has business_role fields but missing 'assigned_to_type'. "
                        f"Treating as BUSINESS_ROLE (runtime resolution)."
                    )
                    assigned_to = []  # Empty - runtime resolution
                else:
                    # True legacy step - use pre-resolved users
                    user_ids = step.get('metadata', {}).get('approver_user_ids', [])
                    assigned_to = [str(uid) for uid in user_ids]

                    # Fallback: If no pre-resolved users, use cached user data (batch fetched)
                    if not assigned_to:
                        assigned_to = await self._resolve_step_assignees(
                            step, account_id, workspace_id, proposal, users_by_role
                        )
            else:
                # Other legacy step types: Use cached user data (batch fetched)
                assigned_to = await self._resolve_step_assignees(
                    step, account_id, workspace_id, proposal, users_by_role
                )

            # Determine actor_id and timestamps for trigger steps
            actor_id = None
            started_at = None
            completed_at = None
            now = datetime.now(timezone.utc).replace(tzinfo=None)

            if step_type == 'trigger':
                # Trigger step is performed by the submitter
                actor_id = proposal.submitted_by or proposal.created_by
                # Auto-complete trigger steps immediately
                if initial_status == 'completed':
                    started_at = now
                    completed_at = now

            # Build step context - FLATTENED structure (no config/data wrappers)
            # All step fields directly in context, along with resolved_assignees
            # Determine resolved_assignees based on assignment type
            assignment_obj = step.get('assignment')
            if assignment_obj and isinstance(assignment_obj, dict):
                # New polymorphic format
                if assignment_obj.get('type') == 'user':
                    resolved_assignees = assigned_to  # Static (resolved now)
                else:
                    resolved_assignees = []  # Runtime resolution (for business_role/role/dynamic)
            else:
                # Legacy format or no assignment
                resolved_assignees = assigned_to

            # Ensure step_name is valid before creating context
            if not step_name or not step_name.strip():
                step_name = self._derive_step_name(step, idx)
                logger.warning(
                    "Step definition missing valid name, using fallback",
                    extra={
                        "step_id": step_id,
                        "original_name": raw_step_name,
                        "fallback_name": step_name,
                        "step_type": step_type
                    }
                )

            # Flatten: all step fields + type + resolved_assignees at root level
            # IMPORTANT: Ensure 'name' is always a valid string in context (required by Pydantic ApprovalStep model)
            step_context = {
                **step,  # Spread all step configuration fields
                'type': step_type,  # Ensure type is present (discriminator for deserialization)
                'name': step_name,  # Ensure name is always a valid string (overrides any None value from step dict)
                'resolved_assignees': resolved_assignees or []
            }

            # CRITICAL: For approval steps, ensure 'level' and 'level_order' are set (optional fields but provide defaults for better UX)
            if step_type == 'approval':
                # Use existing values if present, otherwise derive from sequence or use defaults
                if 'level' not in step_context or step_context.get('level') is None:
                    step_context['level'] = step.get('level') or (idx + 1) if idx is not None else 1
                if 'level_order' not in step_context or step_context.get('level_order') is None:
                    step_context['level_order'] = step.get('level_order') or step.get('sequence', 0) + 1 or 1

                logger.debug(
                    f"  ✅ Ensured level/level_order for approval step '{step_name}': "
                    f"level={step_context.get('level')}, level_order={step_context.get('level_order')}"
                )

            step_run = StepRun(
                id=step_run_id,
                workflow_run_id=workflow_run.id,
                workspace_id=workspace_id,
                account_id=account_id,
                step_definition_id=step_id,  # Logical step ID from workflow definition (e.g., "approval_level_1")
                step_name=step_name,
                step_type=step_type,
                sequence=idx,  # ✅ Set sequence for ordering
                status=initial_status,
                actor_id=actor_id,  # ✅ Set actor for trigger steps
                started_at=started_at,  # ✅ Set timestamp for auto-complete
                completed_at=completed_at,  # ✅ Set timestamp for auto-complete
                context=step_context,  # ✅ Minimal runtime data only
                created_by=current_user_id
            )
            self.session.add(step_run)

            # If trigger step is auto-completed, update proposal status immediately
            # (Don't wait for Temporal executor - it won't process completed steps)
            if idx == 0 and step_type == 'trigger' and initial_status == 'completed':
                logger.info(
                    f"✓ Trigger step created as completed (sequence 0). "
                    f"Updating proposal status immediately..."
                )

                # Use entity lifecycle handler
                from .capex_workflow_lifecycle_handler import CapExProposalWorkflowLifecycleHandler
                handler = CapExProposalWorkflowLifecycleHandler(self.session)

                await handler.on_workflow_started(
                    proposal_id=proposal.id,
                    workflow_run_id=workflow_run.id,
                    step_name=step_name
                )

                logger.info(
                    f"✅ Proposal status updated: {proposal.status} "
                    f"(triggered by auto-completed trigger step)"
                )

        # FastAPI will commit at end of request
        logger.info(f"✓ Created {len(workflow_steps)} StepRuns")

        return len(workflow_steps)

    async def _update_proposal_for_workflow(
        self,
        proposal: CapExProposal,
        workflow_def: WorkflowDefinition,
        workflow_run: WorkflowRun,
        current_user_id: UUID,
        notes: Optional[str]
    ):
        """
        Link proposal to workflow infrastructure.

        Note: Status and locking are handled by lifecycle handler in _create_step_runs()
        when trigger step is created. This method just links the workflow references.

        Lock: False → True (via handler)
        Status: 'draft' → 'pending_approval' (via handler)
        """

        logger.info(f"Linking proposal to workflow...")

        # Link to workflow
        proposal.workflow_definition_id = workflow_def.id
        proposal.workflow_run_id = workflow_run.id

        # Note: Status, locking handled by CapExProposalWorkflowLifecycleHandler
        # when trigger step is created as 'completed' in _create_step_runs()

        proposal.workflow_state = {
            'workflow_run_id': str(workflow_run.id),
            'run_number': workflow_run.run_number,
            'submitted_at': datetime.now(timezone.utc).isoformat()
        }
        # Note: submitted_by, submitted_at already set at start of submit_proposal_to_workflow()
        # Note: status, is_locked already set by lifecycle handler in _create_step_runs()
        proposal.updated_by = current_user_id
        # FastAPI will commit at end of request

        logger.info(f"✓ Proposal linked to workflow")
        logger.info(f"  Status: {proposal.status} (set by lifecycle handler)")
        logger.info(f"  Is Locked: {proposal.is_locked}")
        logger.info(f"  Workflow Run ID: {proposal.workflow_run_id}")

    async def _resolve_step_assignees(
        self,
        step: Dict[str, Any],
        account_id: UUID,
        workspace_id: UUID,
        proposal: CapExProposal,
        users_by_role: Dict[str, List] = None
    ) -> List[str]:
        """
        Resolve which users should be assigned to a workflow step.

        ✅ OPTIMIZED: Uses pre-fetched users_by_role cache to avoid N+1 queries.

        Args:
            step: Step configuration
            account_id: Account ID
            workspace_id: Workspace ID
            proposal: The proposal being processed
            users_by_role: Pre-fetched users grouped by role (from batch fetch)

        Returns:
            List of user IDs as strings
        """
        try:
            assigned_users = []
            role = step.get('role', 'unknown')

            logger.debug(f"Resolving assignees for step {step.get('name', 'Unknown')} with role: {role}")

            # 1) Try to use cached users first (batch fetch optimization)
            if users_by_role and role in users_by_role:
                users = users_by_role[role]
                assigned_users = [str(user.id) for user in users]
                logger.debug(f"✓ Found {len(assigned_users)} users from cache for role {role}")

            # 2) Fallback: if not in cache, query individually (backward compatibility)
            elif role and role != 'unknown':
                logger.debug(f"Role {role} not in cache, querying individually...")
                user_repo = UserRepository(self.session)

                # For non-global roles, filter by workspace membership
                ws_id = None if role in ['admin', 'account_admin', 'account_owner'] else workspace_id

                users = await user_repo.get_users_by_role_slug_and_workspace(
                    role_slug=role,
                    account_id=account_id,
                    workspace_id=ws_id
                )

                assigned_users = [str(user.id) for user in users]
                logger.debug(f"Found {len(assigned_users)} users with role {role}")

            # 3) Fallback: if no users found, assign to proposal creator
            if not assigned_users:
                logger.warning(f"No users found for role {role}, falling back to proposal creator")
                if proposal.created_by:
                    assigned_users = [str(proposal.created_by)]

            return assigned_users

        except Exception as e:
            logger.error(f"Error resolving step assignees: {e}", exc_info=True)
            # Fallback to proposal creator
            return [str(proposal.created_by)] if proposal.created_by else []

    async def _validate_temporal_availability(self) -> bool:
        """
        Validate that Temporal service is available before starting workflow.

        This is called BEFORE any DB writes to ensure we fail fast if Temporal
        is unavailable, preventing orphaned workflow_run and step_run records.

        Returns:
            True if Temporal is available, False otherwise
        """
        try:
            from flow.temporal.client import get_temporal_client

            # Try to get Temporal client (will raise if unavailable)
            client = await get_temporal_client()

            # Simple connectivity check (can be extended with health check)
            if client is None:
                return False

            logger.info("✅ Temporal client connection successful")
            return True

        except ImportError:
            logger.error("❌ Temporal client not installed (ImportError)")
            return False
        except RuntimeError as e:
            logger.error(f"❌ Temporal server not available: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Temporal availability check failed: {e}")
            return False

    async def _start_temporal_workflow(
        self,
        workflow_def: WorkflowDefinition,
        workflow_run: WorkflowRun,
        proposal: CapExProposal
    ) -> str:
        """
        Start the Temporal workflow for execution using DefinitionExecutorWorkflow.

        CRITICAL: This method MUST succeed. If Temporal is unavailable or fails,
        it raises BusinessException, which causes FastAPI to rollback the transaction.
        This prevents orphaned proposal/workflow records.

        Returns:
            Temporal workflow ID (always successful)

        Raises:
            BusinessException: If Temporal is unavailable or workflow fails to start
        """
        logger.info(
            f"\n{'='*80}\n"
            f"🚀 STARTING TEMPORAL WORKFLOW\n"
            f"{'='*80}\n"
            f"📋 Proposal: {proposal.proposal_no} (ID: {proposal.id})\n"
            f"⚙️  Workflow Run ID: {workflow_run.id}\n"
            f"📊 Workflow Definition: {workflow_def.name} (v{workflow_def.version})\n"
            f"🎯 Entity Type: capex_proposal\n"
            f"💰 Amount: {proposal.amount} {proposal.currency or 'INR'}\n"
            f"📁 Category: {proposal.category}\n"
            f"{'='*80}"
        )

        try:
            # Import Temporal client and workflow
            logger.info("📦 Importing Temporal client and workflow classes...")
            from flow.temporal.client import get_temporal_client
            from flow.temporal.workflows.definition_executor_workflow import DefinitionExecutorWorkflow
            from flow.temporal.models import WorkflowInput
            from flow.core.models import WorkflowDefinition as FlowWorkflowDefinition
            from uuid import UUID

            # Get Temporal client
            logger.info("🔌 Connecting to Temporal server...")
            client = await get_temporal_client()
            logger.info("✅ Temporal client connected successfully")

            # Prepare entity data snapshot
            entity_data = {
                "proposal_id": str(proposal.id),
                "proposal_no": proposal.proposal_no,
                "name": proposal.name,
                "amount": float(proposal.amount),
                "currency": proposal.currency or "INR",
                "category": proposal.category,
                "priority": proposal.priority,
                "department_id": str(proposal.department_id) if proposal.department_id else None,
                "status": proposal.status
            }
            logger.info(f"📸 Entity snapshot prepared: {len(entity_data)} fields")

            # Convert database WorkflowDefinition to flow.core.models.WorkflowDefinition
            # Parse the complete workflow definition dict using Pydantic
            workflow_dict = workflow_def.definition if isinstance(workflow_def.definition, dict) else {}

            # Add top-level metadata fields
            workflow_dict['name'] = workflow_def.name
            workflow_dict['description'] = workflow_def.description or ""
            workflow_dict['version'] = str(workflow_def.version)

            # Parse using from_dict to convert dictionary to dataclass
            flow_workflow_def = FlowWorkflowDefinition.from_dict(workflow_dict)

            logger.info(
                f"✅ Flow workflow definition created: {flow_workflow_def.name}\n"
                f"   - Workflow items: {len(flow_workflow_def.items)}"
            )

            # Workflow ID format
            temporal_workflow_id = f"{TEMPORAL_WORKFLOW_ID_PREFIX}-{proposal.proposal_no}-{workflow_run.id}"
            logger.info(f"🆔 Temporal Workflow ID: {temporal_workflow_id}")

            # Build workflow context
            workflow_context = {
                "run_number": workflow_run.run_number,
                "submission_notes": workflow_run.context.get('submission_notes') if workflow_run.context else None
            }

            # Add cross-util data if present (needed for HOD allocation activity)
            if proposal.cross_util_request:
                currency_unit = normalize_unit(proposal.currency or "Lacs")
                requested_amount_abs = Decimal(str(proposal.cross_util_request.requested_amount or 0))
                requested_amount_display = to_display(requested_amount_abs, currency_unit)

                workflow_context["cross_util_request_id"] = str(proposal.cross_util_request.id)
                workflow_context["cross_util_type"] = proposal.cross_util_type
                workflow_context["cross_util_department_id"] = str(proposal.cross_util_request.requesting_department_id) if proposal.cross_util_request.requesting_department_id else None
                workflow_context["cross_util_fiscal_year"] = proposal.cross_util_request.fiscal_year
                workflow_context["cross_util_requested_amount"] = float(requested_amount_abs)
                workflow_context["cross_util_requested_amount_abs"] = float(requested_amount_abs)
                workflow_context["cross_util_requested_amount_display"] = float(requested_amount_display)
                workflow_context["cross_util_currency_unit"] = currency_unit
                logger.info(
                    f"📊 Cross-util context added: request_id={proposal.cross_util_request.id}, "
                    f"type={proposal.cross_util_type}, amount={requested_amount_abs}"
                )

            # Create WorkflowInput object
            # NOTE: Execution uses step_runs from database (already created at submission time)
            # No workflow definition needed - step_runs are the source of truth
            workflow_input = WorkflowInput(
                workflow_run_id=workflow_run.id,
                entity_type=ENTITY_TYPE,
                entity_id=proposal.id,
                entity_data=entity_data,
                workspace_id=proposal.workspace_id,
                account_id=proposal.account_id,
                started_by=proposal.created_by or workflow_run.started_by,
                context=workflow_context
            )
            logger.info(
                f"📦 WorkflowInput created:\n"
                f"   - Entity: {workflow_input.entity_type} ({workflow_input.entity_id})\n"
                f"   - Workflow Run: {workflow_input.workflow_run_id}\n"
                f"   - Account: {workflow_input.account_id}\n"
                f"   - Workspace: {workflow_input.workspace_id}\n"
                f"   - Started By: {workflow_input.started_by}"
            )

            # Start workflow in Temporal
            logger.info(f"⏳ Starting Temporal workflow: {temporal_workflow_id}...")
            logger.info(f"   Task Queue: {TEMPORAL_TASK_QUEUE}")
            logger.info(f"   Workflow: DefinitionExecutorWorkflow")

            handle = await client.start_workflow(
                DefinitionExecutorWorkflow.run,
                args=[workflow_input],
                id=temporal_workflow_id,
                task_queue=TEMPORAL_TASK_QUEUE
            )

            logger.info(
                f"\n{'='*80}\n"
                f"✅ TEMPORAL WORKFLOW STARTED SUCCESSFULLY!\n"
                f"{'='*80}\n"
                f"🆔 Workflow ID: {handle.id}\n"
                f"📋 Proposal: {proposal.proposal_no}\n"
                f"⚙️  Run ID: {workflow_run.id}\n"
                f"🎯 Status: RUNNING in Temporal\n"
                f"{'='*80}\n"
            )
            return handle.id

        except ImportError as e:
            logger.error(
                f"\n{'='*80}\n"
                f"❌ TEMPORAL IMPORT ERROR - CLIENT NOT AVAILABLE\n"
                f"{'='*80}\n"
                f"Error: {str(e)}\n"
                f"Proposal: {proposal.proposal_no}\n"
                f"Workflow Run: {workflow_run.id}\n"
                f"\n"
                f"POSSIBLE CAUSES:\n"
                f"1. Temporal client not installed: pip install temporalio\n"
                f"2. Missing temporal client module\n"
                f"3. Import path error\n"
                f"\n"
                f"ACTION: Check Temporal dependencies\n"
                f"{'='*80}\n",
                exc_info=True
            )
            raise BusinessException(
                message="Workflow orchestration system not configured properly",
                code="WORKFLOW_SYSTEM_NOT_CONFIGURED",
                details={"reason": str(e)}
            )
        except RuntimeError as e:
            # Temporal server not running
            logger.error(
                f"\n{'='*80}\n"
                f"❌ TEMPORAL SERVER UNAVAILABLE\n"
                f"{'='*80}\n"
                f"Error: {str(e)}\n"
                f"Proposal: {proposal.proposal_no}\n"
                f"Workflow Run: {workflow_run.id}\n"
                f"\n"
                f"POSSIBLE CAUSES:\n"
                f"1. Temporal server not running\n"
                f"2. Connection timeout\n"
                f"3. Wrong server address/port\n"
                f"\n"
                f"ACTION: Start Temporal server\n"
                f"Command: temporal server start-dev\n"
                f"{'='*80}\n",
                exc_info=True
            )
            raise BusinessException(
                message="Workflow orchestration service unavailable",
                code="WORKFLOW_SERVICE_UNAVAILABLE",
                details={"reason": str(e)}
            )
        except Exception as e:
            logger.error(
                f"\n{'='*80}\n"
                f"❌ FAILED TO START TEMPORAL WORKFLOW\n"
                f"{'='*80}\n"
                f"Error Type: {type(e).__name__}\n"
                f"Error: {str(e)}\n"
                f"Proposal: {proposal.proposal_no} (ID: {proposal.id})\n"
                f"Workflow Run: {workflow_run.id}\n"
                f"Workflow Def: {workflow_def.name} (v{workflow_def.version})\n"
                f"\n"
                f"TRANSACTION WILL ROLLBACK - Proposal remains unlocked\n"
                f"{'='*80}\n",
                exc_info=True
            )
            raise BusinessException(
                message="Failed to start approval workflow",
                code="WORKFLOW_START_FAILED",
                details={"reason": str(e)}
            )
