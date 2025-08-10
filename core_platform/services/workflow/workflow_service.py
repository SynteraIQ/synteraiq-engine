"""
Service layer for workflow business logic and orchestration.
"""
from typing import Optional, List, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories import (
    WorkflowDefinitionRepository, WorkflowTemplateRepository,
    WorkflowRunRepository
)
from core_platform.entities.core.workflow import (
    WorkflowDefinition, WorkflowTemplate, WorkflowRun
)
from core_platform.entities.core.workflow.workflow_run import StepRun
from api_gateway.schemas.workflow_run_schemas import WorkflowRunStatus
from flow.core.models import StepRule

logger = logging.getLogger(__name__)


class WorkflowService:
    """Service for managing workflow definitions."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = WorkflowDefinitionRepository(session)
        self.template_repository = WorkflowTemplateRepository(session)
    
    async def create_workflow(
        self,
        template_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        name: str,
        slug: str,
        description: str,
        domain: str,
        schema_json: Dict[str, Any],
        config: Dict[str, Any] = None,
        created_by: UUID = None,
        version: str = "1.0.0"
    ) -> WorkflowDefinition:
        """Create a new workflow definition from a template."""
        workflow = WorkflowDefinition(
            id=uuid4(),
            template_id=template_id,
            account_id=account_id,
            workspace_id=workspace_id,
            name=name,
            slug=slug,
            description=description,
            domain=domain,
            version=version,
            schema_json=schema_json,
            config=config or {},
            created_by=created_by,
            is_active=True
        )
        return await self.repository.create(workflow)
    
    async def get_workflow(self, workflow_id: UUID) -> Optional[WorkflowDefinition]:
        """Get workflow by ID."""
        return await self.repository.get_by_id(workflow_id)
    
    async def get_active_workflow(self, slug: str, account_id: UUID, workspace_id: UUID) -> Optional[WorkflowDefinition]:
        """Get active workflow by slug for a workspace."""
        return await self.repository.get_active_by_slug(slug, account_id, workspace_id)
    
    async def create_template(
        self,
        account_id: UUID,
        slug: str,
        name: str,
        description: str,
        domain: str,
        template_schema: Dict[str, Any],
        created_by: UUID,
        category: str = None,
        version: str = "1.0.0"
    ) -> WorkflowTemplate:
        """Create a workflow template."""
        template = WorkflowTemplate(
            id=uuid4(),
            account_id=account_id,
            slug=slug,
            name=name,
            description=description,
            domain=domain,
            category=category,
            template_schema=template_schema,
            version=version,
            created_by=created_by,
            is_active=True,
            is_published=False
        )
        return await self.template_repository.create(template)
    
    async def get_template(self, slug: str, account_id: UUID) -> Optional[WorkflowTemplate]:
        """Get template by slug."""
        return await self.template_repository.get_by_slug(slug, account_id)


class WorkflowExecutionService:
    """Service for managing workflow executions."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.run_repository = WorkflowRunRepository(session)
        self.step_repository = StepRunRepository(session)
        self.rule_repository = StepRuleRepository(session)
        self.workflow_repository = WorkflowRepository(session)
    
    async def start_workflow(
        self,
        workflow_id: UUID,
        target_entity_type: str,
        target_entity_id: UUID,
        context: Dict[str, Any],
        template_id: Optional[UUID] = None
    ) -> WorkflowRun:
        """Start a new workflow execution."""
        # Check for existing active runs
        active_runs = await self.run_repository.get_active_runs_for_target(
            target_entity_type, target_entity_id
        )
        if active_runs:
            logger.warning(f"Active workflow already exists for {target_entity_type}:{target_entity_id}")
            raise ValueError("An active workflow already exists for this entity")
        
        # Create workflow run
        workflow_run = WorkflowRun(
            id=uuid4(),
            workflow_id=workflow_id,
            template_id=template_id,
            target_entity_type=target_entity_type,
            target_entity_id=target_entity_id,
            status=WorkflowRunStatus.PENDING,
            context=context,
            created_at=datetime.utcnow()
        )
        workflow_run = await self.run_repository.create(workflow_run)
        
        # Get workflow definition
        workflow = await self.workflow_repository.get_by_id(workflow_id)
        if not workflow:
            raise ValueError(f"Workflow {workflow_id} not found")
        
        # Create step runs for all steps
        for step in workflow.steps:
            step_run = StepRun(
                id=uuid4(),
                workflow_run_id=workflow_run.id,
                step_id=step.get("id"),
                status=StepRunStatus.PENDING,
                assigned_to=step.get("assigned_to", [])
            )
            await self.step_repository.create(step_run)
        
        # Update workflow status to running
        workflow_run.status = WorkflowRunStatus.RUNNING
        await self.session.commit()
        
        return workflow_run
    
    async def get_workflow_run(self, run_id: UUID) -> Optional[WorkflowRun]:
        """Get workflow run with all steps."""
        return await self.run_repository.get_with_steps(run_id)
    
    async def get_current_step(self, workflow_run_id: UUID) -> Optional[StepRun]:
        """Get the current pending step in a workflow."""
        pending_steps = await self.step_repository.get_pending_steps(workflow_run_id)
        return pending_steps[0] if pending_steps else None
    
    async def approve_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        approver_id: str,
        comments: Optional[str] = None
    ) -> StepRun:
        """Approve a workflow step."""
        step_run = await self.step_repository.get_by_workflow_and_step(workflow_run_id, step_id)
        if not step_run:
            raise ValueError(f"Step {step_id} not found in workflow run {workflow_run_id}")
        
        if step_run.status != StepRunStatus.PENDING:
            raise ValueError(f"Step {step_id} is not in pending status")
        
        # Add approval
        step_run = await self.step_repository.add_approval(step_run.id, approver_id)
        
        # Check if all required approvals are received
        # This logic can be customized based on requirements
        if approver_id in step_run.assigned_to:
            # Mark step as approved
            step_run = await self.step_repository.update_status(
                step_run.id, StepRunStatus.APPROVED
            )
            
            # Check if this was the last step
            await self._check_workflow_completion(workflow_run_id)
        
        return step_run
    
    async def reject_step(
        self,
        workflow_run_id: UUID,
        step_id: str,
        rejector_id: str,
        reason: str
    ) -> StepRun:
        """Reject a workflow step."""
        step_run = await self.step_repository.get_by_workflow_and_step(workflow_run_id, step_id)
        if not step_run:
            raise ValueError(f"Step {step_id} not found in workflow run {workflow_run_id}")
        
        if step_run.status != StepRunStatus.PENDING:
            raise ValueError(f"Step {step_id} is not in pending status")
        
        # Mark step as rejected
        step_run = await self.step_repository.update_status(
            step_run.id, StepRunStatus.REJECTED, error_message=reason
        )
        
        # Mark workflow as rejected
        await self.run_repository.update_status(
            workflow_run_id, WorkflowRunStatus.REJECTED, completed_at=datetime.utcnow()
        )
        
        return step_run
    
    async def resubmit_workflow(
        self,
        original_run_id: UUID,
        revision_comment: str,
        updated_context: Dict[str, Any],
        user_id: Optional[UUID] = None,
        temporal_client = None
    ) -> WorkflowRun:
        """
        Resubmit a workflow with updated context and revision tracking.
        
        This enhanced version:
        - Links resubmissions to original runs
        - Tracks revision comments and numbers
        - Integrates with Temporal for workflow execution
        - Allows resubmission of any status (not just rejected)
        
        Args:
            original_run_id: ID of the original workflow run
            revision_comment: Comment explaining the resubmission
            updated_context: Updated context for the new run
            user_id: Optional user ID initiating resubmission
            temporal_client: Optional Temporal client for launching workflows
            
        Returns:
            New workflow run linked to the original
        """
        original_run = await self.run_repository.get_by_id(original_run_id)
        if not original_run:
            raise ValueError(f"Original workflow run {original_run_id} not found")
        
        # Get revision number (count existing resubmissions)
        revision_number = await self._get_revision_number(original_run_id)
        
        # Create new workflow run with enhanced metadata
        new_run = WorkflowRun(
            id=uuid4(),
            workflow_id=original_run.workflow_id,
            template_id=original_run.template_id,
            target_entity_type=original_run.target_entity_type,
            target_entity_id=original_run.target_entity_id,
            status=WorkflowRunStatus.PENDING,
            context=updated_context,
            created_at=datetime.utcnow(),
            # Link to original
            resubmitted_from=original_run_id,
            revision_comment=revision_comment,
            # Store revision metadata in context
            metadata={
                "revision_number": revision_number,
                "original_run_id": str(original_run_id),
                "resubmitted_by": str(user_id) if user_id else None,
                "resubmission_reason": revision_comment
            }
        )
        new_run = await self.run_repository.create(new_run)
        
        # Get workflow definition for Temporal
        workflow = await self.workflow_repository.get_by_id(original_run.workflow_id)
        if not workflow:
            raise ValueError(f"Workflow {original_run.workflow_id} not found")
        
        # Create step runs for the new workflow
        for step in workflow.steps:
            step_run = StepRun(
                id=uuid4(),
                workflow_run_id=new_run.id,
                step_id=step.get("id"),
                status=StepRunStatus.PENDING,
                assigned_to=step.get("assigned_to", [])
            )
            await self.step_repository.create(step_run)
        
        # Launch Temporal workflow if client provided
        if temporal_client:
            await self._launch_temporal_workflow(
                temporal_client,
                new_run,
                workflow,
                updated_context
            )
            new_run.status = WorkflowRunStatus.RUNNING
        else:
            new_run.status = WorkflowRunStatus.PENDING
        
        # Update original run to mark it as resubmitted
        original_run.status = WorkflowRunStatus.RESUBMITTED
        original_run.metadata = original_run.metadata or {}
        original_run.metadata["latest_resubmission_id"] = str(new_run.id)
        original_run.metadata["resubmission_count"] = revision_number
        
        await self.session.commit()
        
        logger.info(f"Created resubmission {new_run.id} (revision {revision_number}) of {original_run_id}")
        return new_run
    
    async def _get_revision_number(self, original_run_id: UUID) -> int:
        """Get the next revision number for a workflow run."""
        # Count existing resubmissions
        count = await self.run_repository.count_resubmissions(original_run_id)
        return count + 1
    
    async def _launch_temporal_workflow(
        self,
        temporal_client,
        workflow_run: WorkflowRun,
        workflow_def: WorkflowDefinition,
        context: Dict[str, Any]
    ):
        """Launch a Temporal workflow for the resubmitted run."""
        from flow.temporal.agent_workflow_runner_with_persistence import AgentWorkflowRunnerWithPersistence
        
        # Prepare workflow data
        workflow_data = {
            "name": workflow_def.name,
            "workflow_id": str(workflow_def.id),
            "steps": workflow_def.steps,
            "groups": workflow_def.groups,
            "flow": workflow_def.flow
        }
        
        # Add resubmission metadata to context
        context["_workflow_metadata"] = {
            "workflow_run_id": str(workflow_run.id),
            "is_resubmission": True,
            "original_run_id": str(workflow_run.resubmitted_from) if workflow_run.resubmitted_from else None,
            "revision_comment": workflow_run.revision_comment
        }
        
        # Launch Temporal workflow
        handle = await temporal_client.start_workflow(
            AgentWorkflowRunnerWithPersistence.run,
            workflow_data,
            context,
            id=f"workflow-run-{workflow_run.id}",
            task_queue="agent-workflows"
        )
        
        # Store Temporal workflow ID
        workflow_run.metadata = workflow_run.metadata or {}
        workflow_run.metadata["temporal_workflow_id"] = handle.id
        
        logger.info(f"Launched Temporal workflow {handle.id} for resubmission {workflow_run.id}")
    
    async def _check_workflow_completion(self, workflow_run_id: UUID):
        """Check if all steps are completed and update workflow status."""
        workflow_run = await self.run_repository.get_with_steps(workflow_run_id)
        if not workflow_run:
            return
        
        all_completed = all(
            step.status in [StepRunStatus.APPROVED, StepRunStatus.SKIPPED]
            for step in workflow_run.step_runs
        )
        
        if all_completed:
            await self.run_repository.update_status(
                workflow_run_id, WorkflowRunStatus.APPROVED, completed_at=datetime.utcnow()
            )
    
    async def add_step_rule(
        self,
        step_run_id: UUID,
        min_amount: Optional[float] = None,
        max_amount: Optional[float] = None,
        currency: str = "INR"
    ) -> StepRule:
        """Add a rule to a step run."""
        rule = StepRule(
            id=uuid4(),
            step_run_id=step_run_id,
            min_amount=min_amount,
            max_amount=max_amount,
            currency=currency
        )
        return await self.rule_repository.create(rule)
    
    async def check_step_rules(self, step_run_id: UUID, context: Dict[str, Any]) -> bool:
        """Check if step rules are satisfied."""
        # Get amount from context (customize based on your needs)
        amount = context.get("amount", 0)
        currency = context.get("currency", "INR")
        
        return await self.rule_repository.check_amount_rule(step_run_id, amount, currency)