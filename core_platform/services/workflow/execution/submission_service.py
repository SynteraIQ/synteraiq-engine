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

logger = logging.getLogger(__name__)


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
        logger.info(f"WORKFLOW SUBMISSION START - Proposal: {proposal.id}")
        logger.info(f"Proposal: {proposal.proposal_no} - {proposal.name}")
        logger.info(f"Amount: {proposal.amount}, Category: {proposal.category}")
        logger.info("="*80)
        
        try:
            # 1. Get or create workflow definition
            workflow_def = await self._get_or_create_workflow_definition(
                proposal, workspace_id, account_id, current_user_id
            )
            
            # 2. Create workflow run
            workflow_run = await self._create_workflow_run(
                workflow_def, proposal, current_user_id, account_id, workspace_id, notes
            )
            
            # 3. Create step runs
            step_count = await self._create_step_runs(
                workflow_def, workflow_run, proposal, current_user_id, account_id, workspace_id
            )
            
            # 4. Update proposal with workflow information
            await self._update_proposal_for_workflow(
                proposal, workflow_def, workflow_run, current_user_id, notes
            )
            
            # Commit all changes
            await self.session.flush()
            
            logger.info("="*80)
            logger.info(f"WORKFLOW SUBMISSION COMPLETE")
            logger.info(f"  Workflow Definition: {workflow_def.id}")
            logger.info(f"  Workflow Run: {workflow_run.id}")
            logger.info(f"  Steps Created: {step_count}")
            logger.info(f"  Proposal Status: {proposal.status}")
            logger.info(f"  Is Locked: {proposal.is_locked}")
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
        workspace_id: UUID,
        account_id: UUID,
        current_user_id: UUID
    ) -> WorkflowDefinition:
        """Get existing or create new workflow definition."""
        
        logger.info(f"Checking for existing workflow definition...")
        
        # Determine workflow category based on proposal
        workflow_category = "unbudgeted" if proposal.aop_project_id is None else "budgeted"
        logger.info(f"  Proposal category: {workflow_category}")
        
        # Check for existing workflow definition
        stmt = select(WorkflowDefinition).where(
            WorkflowDefinition.workspace_id == workspace_id,
            WorkflowDefinition.workflow_type == 'capex_approval',
            text(f"definition->>'category' = '{workflow_category}'"),
            WorkflowDefinition.is_active == True,
            WorkflowDefinition.deleted_at.is_(None)
        )
        
        result = await self.session.execute(stmt)
        workflow_def = result.scalar_one_or_none()
        
        if not workflow_def:
            logger.info(f"  No existing workflow definition found. Creating new one...")
            
            # Get the default CapEx workflow schema
            from flow.flows.finance.capex.capex_default_builder import get_default_capex_workflow
            workflow_schema = get_default_capex_workflow(account_id=account_id)
            logger.info(f"  Generated default workflow schema with {len(workflow_schema.get('steps', []))} steps")
            
            # Create workflow definition
            workflow_def = WorkflowDefinition(
                id=uuid4(),
                workspace_id=workspace_id,
                account_id=account_id,
                name="CapEx Approval Workflow",
                description="Standard CapEx proposal approval workflow",
                workflow_type="capex_approval",
                definition=workflow_schema,
                settings={
                    "auto_approve_threshold": 50000,
                    "require_cfo_above": 1000000,
                    "sla_days": 10
                },
                created_by=current_user_id,
                is_active=True
            )
            self.session.add(workflow_def)
            await self.session.flush()
            logger.info(f"✓ Created workflow definition: {workflow_def.id}")
        else:
            logger.info(f"✓ Found existing workflow definition: {workflow_def.id}")
        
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
        
        # If no pre-defined steps, generate from approval matrix
        if not workflow_steps:
            logger.info(f"  Generating steps from approval matrix...")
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
                    'level': level['level'],
                    'timeout_hours': level.get('timeout_hours', 48),
                    'required': True,
                    'sequence': idx + 1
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
                    'original_type': original_type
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