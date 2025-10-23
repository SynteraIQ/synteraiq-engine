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
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.exceptions.business import ValidationException, BusinessException
from core_platform.entities.workflow import WorkflowDefinition
from core_platform.entities.workflow.workflow_run import WorkflowRun
from core_platform.entities.workflow.step_run import StepRun
from core_platform.entities.finance.capex import CapExProposal
from core_platform.repositories.core.user import UserRepository

logger = logging.getLogger(__name__)

# Temporal imports (lazy loaded to avoid import errors if not installed)
TEMPORAL_TASK_QUEUE = "workflow-queue"

# Workflow constants
WORKFLOW_TYPE_CAPEX = "capex_approval"
AUTO_APPROVE_THRESHOLD = 100000  # 1 Lac
DEFAULT_SLA_DAYS = 7


class WorkflowSubmissionService(BaseService):
    """
    Service for handling workflow submission for proposals.

    Extracted from proposal router to follow clean architecture.
    Manages the complex workflow submission process.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)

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
            from core_platform.services.finance.capex.proposal_service import CapExProposalService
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
        4. Falls back to template-based workflow if no visual workflow exists
        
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
            from core_platform.services.finance.capex.proposal_service import CapExProposalService
            proposal_service = CapExProposalService(self.session)
            
            proposal = await proposal_service.get_proposal(proposal_id, workspace_id)
            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )
            
            logger.info(f"📄 Proposal: {proposal.proposal_no} - {proposal.name}")
            logger.info(f"💰 Amount: {proposal.amount}, Category: {proposal.category}")
            
            # 2. Find default visual workflow for workspace
            logger.info(f"🔍 Looking for visual workflow in workspace {workspace_id}...")
            
            from sqlalchemy import select, or_
            stmt = select(WorkflowDefinition).where(
                WorkflowDefinition.workflow_flavor == 'visual',
                WorkflowDefinition.is_active == True
            ).order_by(WorkflowDefinition.created_at.desc())
            
            # Apply workspace filter if workspace_id is not None
            if workspace_id is not None:
                stmt = stmt.where(WorkflowDefinition.workspace_id == workspace_id)
            
            result = await self.session.execute(stmt)
            workflow_def = result.scalar_one_or_none()
            
            if not workflow_def:
                logger.warning("⚠️  No visual workflow found, falling back to template-based workflow")
                # Fallback to template-based workflow for backward compatibility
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
                "department": proposal.department,
                "category": proposal.category,
                "priority": proposal.priority,
                "submitter_id": str(submitted_by),
                "submitted_at": datetime.now(timezone.utc).isoformat(),
                "notes": notes or ""
            }
            
            # Get submitter email if available
            try:
                from core_platform.entities.core.user import User
                user_stmt = select(User).where(User.id == submitted_by)
                user_result = await self.session.execute(user_stmt)
                user = user_result.scalar_one_or_none()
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
            
            proposal.status = 'pending_approval'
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
            proposal.submitted_by = submitted_by
            proposal.submitted_at = datetime.now(timezone.utc).replace(tzinfo=None)
            proposal.notes_for_approval = notes
            proposal.updated_by = submitted_by
            
            await self.session.flush()
            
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
                    await self.session.flush()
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
            # 1. Get or create workflow definition
            logger.info(f"🔍 [STEP 1/4] Getting or creating workflow definition...")
            workflow_def = await self._get_or_create_workflow_definition(
                proposal, workspace_id, account_id, current_user_id
            )
            logger.info(f"✅ Workflow definition ready: {workflow_def.id} - {workflow_def.name}")

            # 2. Create workflow run
            logger.info(f"🎯 [STEP 2/4] Creating workflow run record...")
            workflow_run = await self._create_workflow_run(
                workflow_def, proposal, current_user_id, account_id, workspace_id, notes
            )
            logger.info(f"✅ Workflow run created: {workflow_run.id} (Run #{workflow_run.run_number})")

            # 3. Create step runs
            logger.info(f"📋 [STEP 3/4] Creating workflow step runs...")
            step_count = await self._create_step_runs(
                workflow_def, workflow_run, proposal, current_user_id, account_id, workspace_id
            )
            logger.info(f"✅ Created {step_count} step runs for workflow execution")

            # 4. Update proposal with workflow information
            logger.info(f"🔄 [STEP 4/4] Updating proposal with workflow information...")
            await self._update_proposal_for_workflow(
                proposal, workflow_def, workflow_run, current_user_id, notes
            )
            logger.info(f"✅ Proposal updated: status='{proposal.status}', locked={proposal.is_locked}")

            # Commit all changes
            await self.session.flush()

            # 5. Start Temporal workflow (if available)
            temporal_workflow_id = None
            try:
                logger.info(f"🚀 [STEP 5/5] Starting Temporal workflow execution...")
                temporal_workflow_id = await self._start_temporal_workflow(
                    workflow_def=workflow_def,
                    workflow_run=workflow_run,
                    proposal=proposal
                )
                logger.info(f"✅ Temporal workflow started: {temporal_workflow_id}")
            except Exception as e:
                logger.warning(f"⚠️ Failed to start Temporal workflow (continuing without orchestration): {e}")
                # Don't fail the submission if Temporal isn't available
                # The workflow can still be tracked via database

            logger.info("="*80)
            logger.info(f"🎆 WORKFLOW SUBMISSION COMPLETE")
            logger.info(f"🏭 Workflow Definition: {workflow_def.id} - {workflow_def.name}")
            logger.info(f"🎯 Workflow Run: {workflow_run.id} (Run #{workflow_run.run_number})")
            logger.info(f"📋 Steps Created: {step_count}")
            logger.info(f"📄 Proposal Status: {proposal.status}")
            logger.info(f"🔒 Is Locked: {proposal.is_locked}")
            logger.info(f"⏱️ Temporal: {'Started: ' + temporal_workflow_id if temporal_workflow_id else 'Not started (database-only mode)'}")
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
            await self.session.flush()
        except Exception as rollback_error:
            logger.error(f"Failed to rollback proposal state: {rollback_error}")

    async def _get_or_create_workflow_definition(
        self,
        proposal: CapExProposal,
        workspace_id: Optional[UUID],
        account_id: UUID,
        current_user_id: UUID
    ) -> WorkflowDefinition:
        """Get existing or create new workflow definition based on templates."""

        logger.info(f"Checking for existing workflow definition...")

        # Determine workflow type based on proposal
        is_budgeted = proposal.aop_project_id is not None
        workflow_name = "WF_CAPEX_BUDGETED" if is_budgeted else "WF_CAPEX_UNBUDGETED"
        logger.info(f"  Proposal type: {'Budgeted' if is_budgeted else 'Unbudgeted'}")
        logger.info(f"  Looking for workflow: {workflow_name}")

        # First, check for existing workflow definition with matching name, account, and workspace
        # Build filter conditions
        filter_conditions = [
            WorkflowDefinition.account_id == account_id,
            WorkflowDefinition.workflow_type == 'capex_approval',
            WorkflowDefinition.name == workflow_name,
            WorkflowDefinition.is_active == True
        ]

        # Only filter by workspace if provided
        if workspace_id is not None:
            filter_conditions.append(WorkflowDefinition.workspace_id == workspace_id)

        stmt = select(WorkflowDefinition).where(*filter_conditions)

        result = await self.session.execute(stmt)
        workflow_def = result.scalar_one_or_none()

        if workflow_def:
            logger.info(f"✓ Found existing workflow definition: {workflow_def.id} ({workflow_def.name})")
            return workflow_def

        # If no definition exists, look for the template
        logger.info(f"  No existing definition found. Looking for template: {workflow_name}")

        # Map workflow names to template slugs
        template_slug = "wf-capex-budgeted" if is_budgeted else "wf-capex-unbudgeted"

        from core_platform.entities.workflow.workflow_template import WorkflowTemplate
        template_stmt = select(WorkflowTemplate).where(
            WorkflowTemplate.account_id == account_id,
            WorkflowTemplate.slug == template_slug,
            WorkflowTemplate.is_published == True
        ).order_by(WorkflowTemplate.created_at.desc())

        template_result = await self.session.execute(template_stmt)
        template = template_result.scalar_one_or_none()

        if template:
            logger.info(f"✓ Found template: {template.id} ({template.name})")

            # Create workflow definition from template
            workflow_def = WorkflowDefinition(
                id=uuid4(),
                workspace_id=workspace_id,
                account_id=account_id,
                name=workflow_name,
                description=template.description or f"CapEx Approval Workflow - {workflow_name}",
                workflow_type=WORKFLOW_TYPE_CAPEX,
                definition=template.template_schema,  # Use template schema
                settings=template.default_config or {
                    "auto_approve_threshold": AUTO_APPROVE_THRESHOLD,
                    "sla_days": DEFAULT_SLA_DAYS,
                    "category": "budgeted" if is_budgeted else "unbudgeted"
                },
                template_id=template.id,  # Link to template
                created_by=current_user_id,
                is_active=True
            )
            self.session.add(workflow_def)
            await self.session.flush()
            logger.info(f"✓ Created workflow definition from template: {workflow_def.id}")

        else:
            # If no template exists either, create templates first
            logger.warning(f"  No template found. Creating core templates...")

            from core_platform.services.workflow.management.template_service import WorkflowTemplateService
            template_service = WorkflowTemplateService(self.session)

            # Create core templates
            await template_service.create_core_templates(
                account_id=account_id,
                created_by=current_user_id
            )
            await self.session.flush()

            # Now retrieve the appropriate template
            template_stmt2 = select(WorkflowTemplate).where(
                WorkflowTemplate.account_id == account_id,
                WorkflowTemplate.slug == template_slug,
                WorkflowTemplate.is_published == True
            ).order_by(WorkflowTemplate.created_at.desc())

            template_result2 = await self.session.execute(template_stmt2)
            template = template_result2.scalar_one_or_none()

            if template:
                # Create definition from the newly created template
                workflow_def = WorkflowDefinition(
                    id=uuid4(),
                    workspace_id=workspace_id,
                    account_id=account_id,
                    name=workflow_name,
                    description=template.description or f"CapEx Approval Workflow - {workflow_name}",
                    workflow_type="capex_approval",
                    definition=template.template_schema,
                    settings=template.default_config or {
                        "auto_approve_threshold": 0,
                        "sla_days": 10,
                        "category": "budgeted" if is_budgeted else "unbudgeted"
                    },
                    template_id=template.id,
                    created_by=current_user_id,
                    is_active=True
                )
                self.session.add(workflow_def)
                await self.session.flush()
                logger.info(f"✓ Created workflow definition from new template: {workflow_def.id}")
            else:
                raise Exception(f"Failed to create or find template: {workflow_name}")

        return workflow_def

    async def _create_workflow_run(
        self,
        workflow_def: WorkflowDefinition,
        proposal: CapExProposal,
        current_user_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        notes: Optional[str]
    ) -> WorkflowRun:
        """Create workflow run for the proposal."""

        logger.info(f"Creating WorkflowRun...")

        workflow_run_id = uuid4()
        run_number = f"WF-{proposal.id.hex[:8]}-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        context_data = {
            "proposal_id": str(proposal.id),
            "proposal_no": proposal.proposal_no,
            "proposal_name": proposal.name,
            "amount": float(str(proposal.amount)),
            "approval_amount": float(str(proposal.amount)),
            "category": proposal.category,
            "priority": proposal.priority,
            "submitter_id": str(current_user_id),
            "submission_notes": notes
        }

        workflow_run = WorkflowRun(
            id=workflow_run_id,
            workflow_definition_id=workflow_def.id,
            workspace_id=workspace_id,
            account_id=account_id,
            run_number=run_number,
            entity_type="capex_proposal",
            entity_id=proposal.id,
            current_step=None,
            status="running",
            started_at=datetime.now(timezone.utc).replace(tzinfo=None),
            started_by=current_user_id,
            created_by=current_user_id,
            context=context_data
        )

        self.session.add(workflow_run)
        await self.session.flush()

        logger.info(f"✓ Created WorkflowRun: {workflow_run.id}")
        return workflow_run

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
        workflow_steps = workflow_def.definition.get('steps', []) if isinstance(workflow_def.definition, dict) else []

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

        # If still no steps, try using the service to extract approval levels
        if not workflow_steps:
            logger.info(f"  Using service to extract approval levels...")
            from core_platform.services.workflow.management.definition_service import WorkflowDefinitionService

            workflow_service = WorkflowDefinitionService(self.session)
            approval_levels = workflow_service.extract_approval_levels(workflow_def, proposal.amount)
            logger.info(f"  Amount: {proposal.amount} Lacs, found {len(approval_levels)} approval levels")

            # Convert approval levels to step format
            workflow_steps = []
            for idx, level in enumerate(approval_levels):
                workflow_steps.append({
                    'id': f"approval_{level['role'].lower()}",
                    'name': f"{level['name']} Approval",
                    'type': 'approval',
                    'role': level['role'],
                    'timeout_hours': level.get('timeout_hours', 48),
                    'required': level.get('required', True),
                    'sequence': idx + 1,
                    'threshold_amount': level.get('threshold_amount', 0)
                })

        logger.info(f"  Creating {len(workflow_steps)} StepRun entities...")

        for idx, step in enumerate(workflow_steps):
            step_run_id = uuid4()
            step_id = step.get('id', f'step_{idx}')
            step_name = step.get('name', f'Step {idx+1}')
            original_type = step.get('type', 'approval')

            # Map step types to valid database values
            step_type = original_type
            if step_type == 'validation':
                step_type = 'action'
            elif step_type not in ['approval', 'notification', 'action', 'condition', 'parallel', 'sequential']:
                step_type = 'action'

            # Resolve assignees for this step
            assigned_to = await self._resolve_step_assignees(
                step, account_id, workspace_id, proposal
            )

            step_run = StepRun(
                id=step_run_id,
                workflow_run_id=workflow_run.id,
                workspace_id=workspace_id,
                account_id=account_id,
                step_id=step_id,
                step_name=step_name,
                step_type=step_type,
                status='pending',
                context={
                    'step_config': step,
                    'proposal_id': str(proposal.id),
                    'amount': float(str(proposal.amount)),
                    'original_type': original_type,
                    'assigned_to': assigned_to,
                    'assigned_on': datetime.now(timezone.utc).isoformat(),
                    'role': step.get('role', 'unknown')
                },
                created_by=current_user_id
            )
            self.session.add(step_run)

        await self.session.flush()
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
        """Update proposal with workflow information and lock it."""

        logger.info(f"Updating proposal for workflow submission...")

        # Update proposal fields
        proposal.status = 'pending_approval'
        proposal.is_locked = True
        proposal.locked_at = datetime.now(timezone.utc).replace(tzinfo=None)
        proposal.locked_by = current_user_id
        proposal.lock_reason = 'submitted_for_approval'
        proposal.workflow_definition_id = workflow_def.id
        proposal.workflow_run_id = workflow_run.id
        proposal.workflow_state = {
            'workflow_run_id': str(workflow_run.id),
            'run_number': workflow_run.run_number,
            'submitted_at': datetime.now(timezone.utc).isoformat()
        }
        proposal.submitted_by = current_user_id
        proposal.submitted_at = datetime.now(timezone.utc).replace(tzinfo=None)
        proposal.notes_for_approval = notes
        proposal.updated_by = current_user_id

        await self.session.flush()

        logger.info(f"✓ Proposal updated and locked")
        logger.info(f"  Status: {proposal.status}")
        logger.info(f"  Is Locked: {proposal.is_locked}")
        logger.info(f"  Workflow Run ID: {proposal.workflow_run_id}")

    async def _resolve_step_assignees(
        self,
        step: Dict[str, Any],
        account_id: UUID,
        workspace_id: UUID,
        proposal: CapExProposal
    ) -> List[str]:
        """
        Resolve which users should be assigned to a workflow step.

        Args:
            step: Step configuration
            account_id: Account ID
            workspace_id: Workspace ID
            proposal: The proposal being processed

        Returns:
            List of user IDs as strings
        """
        try:
            assigned_users = []
            role = step.get('role', 'unknown')

            logger.info(f"Resolving assignees for step {step.get('name', 'Unknown')} with role: {role}")

            # Helper to query users by role slug using repository
            async def _users_for_role_slug(role_slug: str) -> List[str]:
                user_repo = UserRepository(self.session)

                # For non-global roles, filter by workspace membership
                ws_id = None if role_slug in ['admin', 'account_admin', 'account_owner'] else workspace_id

                users = await user_repo.get_users_by_role_slug_and_workspace(
                    role_slug=role_slug,
                    account_id=account_id,
                    workspace_id=ws_id
                )

                return [str(user.id) for user in users]

            # 1) If role provided on step, resolve normally
            if role and role != 'unknown':
                # Find users with this role in the account/workspace
                assigned_users = await _users_for_role_slug(role)
                logger.info(f"Found {len(assigned_users)} users with role {role}: {assigned_users}")

            # 2) If none found or role unknown, consult approval thresholds to derive role(s)
            if not assigned_users:
                try:
                    from decimal import Decimal
                    from core_platform.repositories.finance.approval_threshold_repository import ApprovalThresholdRepository
                    # Derive candidate role slugs from thresholds for the proposal amount
                    amount_dec = Decimal(str(proposal.amount))
                    th_repo = ApprovalThresholdRepository(self.session)
                    thresholds = await th_repo.get_thresholds_for_amount_range(workspace_id, amount_dec)

                    def _slugify(title: str) -> str:
                        import re
                        return re.sub(r"[^a-z0-9_]+", "_", (title or "").strip().lower()).strip("_")

                    candidate_slugs: List[str] = []
                    for th in thresholds:
                        th_role = getattr(th, 'approval_role', None)
                        if th_role:
                            candidate_slugs.append(_slugify(th_role))

                    # Resolve users for each candidate slug until we get at least one
                    resolved: List[str] = []
                    seen = set()
                    for slug in candidate_slugs:
                        users = await _users_for_role_slug(slug)
                        for uid in users:
                            if uid not in seen:
                                seen.add(uid)
                                resolved.append(uid)
                    if resolved:
                        assigned_users = resolved
                        logger.info(f"Resolved assignees from thresholds: {assigned_users}")
                except Exception as ex:
                    logger.warning(f"Threshold-based assignee resolution failed: {ex}")

            # Fallback: if no users found, assign to proposal creator or admin
            if not assigned_users:
                logger.warning(f"No users found for role {role}, falling back to proposal creator")
                if proposal.created_by:
                    assigned_users = [str(proposal.created_by)]

            return assigned_users

        except Exception as e:
            logger.error(f"Error resolving step assignees: {e}", exc_info=True)
            # Fallback to proposal creator
            return [str(proposal.created_by)] if proposal.created_by else []

    async def _start_temporal_workflow(
        self,
        workflow_def: WorkflowDefinition,
        workflow_run: WorkflowRun,
        proposal: CapExProposal
    ) -> Optional[str]:
        """
        Start the Temporal workflow for execution.

        Returns:
            Temporal workflow ID if started, None if Temporal not available
        """
        try:
            # Import Temporal client
            from flow.temporal.client import get_temporal_client
            from flow.temporal.workflows.conductor_workflow import ConductorWorkflow, ConductorInput

            # Get Temporal client
            client = await get_temporal_client()

            # Prepare workflow context
            context = {
                "workflow_run_id": str(workflow_run.id),
                "proposal_id": str(proposal.id),
                "proposal_no": proposal.proposal_no,
                "account_id": str(proposal.account_id),
                "workspace_id": str(proposal.workspace_id) if proposal.workspace_id else None,
                "amount": float(proposal.amount),
                "currency": proposal.currency or "INR",
                "created_by": str(proposal.created_by) if proposal.created_by else None
            }

            # Workflow ID format
            temporal_workflow_id = f"capex-{proposal.proposal_no}-{workflow_run.id}"

            # Create ConductorInput object
            conductor_input = ConductorInput(
                workflow_definition={
                    "id": str(workflow_def.id),
                    "name": workflow_def.name,
                    "version": workflow_def.version,
                    "description": workflow_def.description or "",
                    "groups": []  # Will be loaded from step_runs
                },
                context=context,
                workflow_run_id=str(workflow_run.id),
                account_id=str(proposal.account_id),
                user_id=str(proposal.created_by) if proposal.created_by else None
            )

            # Start workflow in Temporal
            handle = await client.start_workflow(
                ConductorWorkflow.run,
                args=[conductor_input],
                id=temporal_workflow_id,
                task_queue=TEMPORAL_TASK_QUEUE
            )

            logger.info(f"Started Temporal workflow: {handle.id}")
            return handle.id

        except ImportError as e:
            logger.warning(f"Temporal not available (import error): {e}")
            return None
        except RuntimeError as e:
            # Temporal server not running
            logger.warning(f"Temporal server not available: {e}")
            return None
        except Exception as e:
            logger.error(f"Failed to start Temporal workflow: {e}", exc_info=True)
            return None
