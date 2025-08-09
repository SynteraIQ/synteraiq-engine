"""
Service layer for workflow execution.

Handles starting workflow runs with proper definition resolution,
snapshot creation, and Temporal integration.
"""

from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID, uuid4
from datetime import datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from core_platform.entities.core.workflow_types import (
    WorkflowDefinition,
    WorkflowStatus as WorkflowDefinitionStatus,
    WorkflowRun,
    StepRun,
    Workflow
)
from core_platform.data_layer.workflow_definition_repository import (
    WorkflowDefinitionRepository
)
from core_platform.data_layer.workflow_run_repository import (
    WorkflowRunRepository
)
from core_platform.data_layer.workflow_repository import WorkflowRepository
from flow.core.models import WorkflowDefinition as WorkflowModel
from flow.core.validator import validate_and_normalize, ValidationError
from flow.temporal.workflows.conductor_workflow import ConductorWorkflow


class WorkflowExecutionService:
    """Service for executing workflow runs."""
    
    def __init__(
        self,
        session: AsyncSession,
        temporal_client: Optional[TemporalClient] = None
    ):
        self.session = session
        self.temporal_client = temporal_client
        self.definition_repo = WorkflowDefinitionRepository(session)
        self.run_repo = WorkflowRunRepository(session)
        self.workflow_repo = WorkflowRepository(session)
    
    async def start_workflow_run(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        definition_id: Optional[UUID] = None,
        slug: Optional[str] = None,
        version: Optional[str] = None,
        target_entity_type: str = "CapExProposal",
        target_entity_id: UUID = None,
        context: Dict[str, Any] = None
    ) -> Tuple[WorkflowRun, str]:
        """
        Start a new workflow run with proper snapshot and Temporal execution.
        
        Args:
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID (optional)
            definition_id: Direct definition ID (takes precedence)
            slug: Definition slug (used if definition_id not provided)
            version: Specific version (None for latest published)
            target_entity_type: Type of entity being processed
            target_entity_id: ID of the target entity
            context: Runtime context including:
                - proposal_id: CapEx proposal ID
                - amount: Proposal amount
                - currency: Currency code
                - department: Department code
                - user_id: Initiating user
                - Additional dynamic data
        
        Returns:
            Tuple of (WorkflowRun, temporal_workflow_id)
        
        Raises:
            ValueError: If definition not found or not published
        """
        # Resolve the canonical definition
        definition = await self._resolve_definition(
            account_id=account_id,
            workspace_id=workspace_id,
            definition_id=definition_id,
            slug=slug,
            version=version
        )
        
        if not definition:
            raise ValueError(f"Workflow definition not found")
        
        if definition.status != WorkflowDefinitionStatus.PUBLISHED:
            raise ValueError(f"Workflow definition is not published (status: {definition.status})")
        
        # Apply dynamic tweaks based on context
        snapshot = await self._compute_dynamic_snapshot(
            definition=definition,
            context=context
        )
        
        # Get or create legacy Workflow entity (for backward compatibility)
        workflow = await self._get_or_create_workflow_entity(
            definition=definition,
            account_id=account_id
        )
        
        # Create the workflow run with snapshot
        workflow_run = await self.run_repo.create_run_with_snapshot(
            workflow_id=workflow.id,
            definition_id=definition.id,
            definition_version=definition.version,
            definition_snapshot=snapshot,
            target_entity_type=target_entity_type,
            target_entity_id=target_entity_id,
            context=context,
            timeout_minutes=definition.sla_days * 24 * 60 if definition.sla_days else 1440
        )
        
        # Seed initial step runs
        first_steps = await self._get_first_executable_steps(snapshot)
        await self.run_repo.seed_initial_step_runs(
            workflow_run_id=workflow_run.id,
            first_group_steps=first_steps
        )
        
        # Start Temporal workflow
        temporal_workflow_id = await self._start_temporal_workflow(
            workflow_run_id=workflow_run.id,
            workflow_definition=snapshot,
            context=context
        )
        
        await self.session.commit()
        
        return workflow_run, temporal_workflow_id
    
    async def resubmit_workflow(
        self,
        original_run_id: UUID,
        revision_comment: str,
        updated_context: Dict[str, Any]
    ) -> Tuple[WorkflowRun, str]:
        """
        Resubmit a workflow with updated context.
        
        Args:
            original_run_id: ID of the original run
            revision_comment: Comment explaining changes
            updated_context: Updated context data
        
        Returns:
            Tuple of (new WorkflowRun, temporal_workflow_id)
        
        Raises:
            ValueError: If original run not found
        """
        # Create resubmission
        new_run = await self.run_repo.create_resubmission(
            original_run_id=original_run_id,
            revision_comment=revision_comment,
            updated_context=updated_context
        )
        
        # Seed initial step runs
        first_steps = await self._get_first_executable_steps(new_run.definition_snapshot)
        await self.run_repo.seed_initial_step_runs(
            workflow_run_id=new_run.id,
            first_group_steps=first_steps
        )
        
        # Start Temporal workflow
        temporal_workflow_id = await self._start_temporal_workflow(
            workflow_run_id=new_run.id,
            workflow_definition=new_run.definition_snapshot,
            context=updated_context
        )
        
        await self.session.commit()
        
        return new_run, temporal_workflow_id
    
    async def _resolve_definition(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        definition_id: Optional[UUID],
        slug: Optional[str],
        version: Optional[str]
    ) -> Optional[WorkflowDefinition]:
        """Resolve the workflow definition from various inputs."""
        if definition_id:
            # Direct ID lookup
            definition = await self.definition_repo.get(definition_id)
            # Verify account access
            if definition and definition.account_id != account_id:
                return None
            return definition
        
        elif slug:
            # Lookup by slug and version
            return await self.definition_repo.get_by_slug_and_version(
                account_id=account_id,
                slug=slug,
                version=version,
                workspace_id=workspace_id
            )
        
        return None
    
    async def _compute_dynamic_snapshot(
        self,
        definition: WorkflowDefinition,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Compute dynamic snapshot with context-based tweaks.
        
        Args:
            definition: Base workflow definition
            context: Runtime context
        
        Returns:
            Modified workflow snapshot with dynamic adjustments
        """
        # Start with base schema
        snapshot = definition.schema_json.copy()
        
        # Add metadata
        snapshot['_metadata'] = {
            'definition_id': str(definition.id),
            'definition_version': definition.version,
            'snapshot_created_at': datetime.utcnow().isoformat(),
            'account_id': str(definition.account_id),
            'workspace_id': str(definition.workspace_id) if definition.workspace_id else None
        }
        
        # Apply CapEx-specific dynamic rules
        if context:
            amount = context.get('amount', 0)
            department = context.get('department')
            currency = context.get('currency', 'USD')
            
            # Dynamic threshold adjustments
            if definition.approval_matrix:
                snapshot['_dynamic'] = {
                    'approval_matrix': self._apply_approval_matrix(
                        matrix=definition.approval_matrix,
                        amount=amount,
                        department=department,
                        currency=currency
                    )
                }
            
            # Add DoP requirements
            if definition.requires_dop:
                snapshot['_dynamic'] = snapshot.get('_dynamic', {})
                snapshot['_dynamic']['requires_dop'] = definition.requires_dop
                snapshot['_dynamic']['dop_threshold'] = self._get_dop_threshold(
                    dop_level=definition.requires_dop,
                    amount=amount
                )
            
            # Add SLA/TAT info
            if definition.sla_days or definition.tat_hours:
                snapshot['_sla'] = {
                    'sla_days': definition.sla_days,
                    'tat_hours': definition.tat_hours,
                    'alert_threshold_hours': (definition.tat_hours or 24) * 0.8  # 80% threshold
                }
        
        return snapshot
    
    async def _get_first_executable_steps(
        self,
        workflow_snapshot: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Extract the first group of executable steps from the snapshot."""
        # Parse the snapshot to get workflow model
        try:
            workflow_model = WorkflowModel.from_dict(workflow_snapshot)
            
            # Get first step group or direct steps
            if workflow_model.step_groups:
                first_group = workflow_model.step_groups[0]
                return [step.to_dict() for step in first_group.steps]
            elif workflow_model.steps:
                # Return first batch of parallel steps or single step
                first_steps = []
                for step in workflow_model.steps:
                    if not hasattr(step, 'depends_on') or not step.depends_on:
                        first_steps.append(step.to_dict())
                return first_steps[:1] if not first_steps else first_steps
            
        except Exception:
            # Fallback to direct dictionary parsing
            if 'step_groups' in workflow_snapshot and workflow_snapshot['step_groups']:
                first_group = workflow_snapshot['step_groups'][0]
                return first_group.get('steps', [])
            elif 'steps' in workflow_snapshot:
                return workflow_snapshot['steps'][:1]
        
        return []
    
    async def _get_or_create_workflow_entity(
        self,
        definition: WorkflowDefinition,
        account_id: UUID
    ) -> Workflow:
        """Get or create legacy Workflow entity for backward compatibility."""
        # Try to find existing workflow entity
        existing = await self.workflow_repo.get_by_name(
            name=definition.name,
            tenant_id=account_id
        )
        
        if existing:
            return existing
        
        # Create new workflow entity
        workflow = Workflow(
            id=uuid4(),
            name=definition.name,
            description=definition.description,
            version=definition.version,
            steps=definition.schema_json.get('steps', []),
            groups=definition.schema_json.get('step_groups', []),
            flow=[g['id'] for g in definition.schema_json.get('step_groups', [])],
            created_by=definition.created_by,
            tenant_id=account_id,
            is_active=True
        )
        
        self.session.add(workflow)
        await self.session.flush()
        
        return workflow
    
    async def _start_temporal_workflow(
        self,
        workflow_run_id: UUID,
        workflow_definition: Dict[str, Any],
        context: Dict[str, Any]
    ) -> str:
        """
        Start Temporal workflow execution.
        
        Args:
            workflow_run_id: ID of the workflow run
            workflow_definition: Complete workflow definition snapshot
            context: Runtime context
        
        Returns:
            Temporal workflow ID
        """
        temporal_workflow_id = f"workflow-run-{workflow_run_id}"
        
        if self.temporal_client:
            # Start actual Temporal workflow
            handle = await self.temporal_client.start_workflow(
                ConductorWorkflow.run,
                args=[
                    workflow_definition,  # Complete definition snapshot
                    {
                        **context,
                        'workflow_run_id': str(workflow_run_id)
                    }
                ],
                id=temporal_workflow_id,
                task_queue="synteraiq-workflows"
            )
            return handle.id
        else:
            # For testing without Temporal
            return temporal_workflow_id
    
    def _apply_approval_matrix(
        self,
        matrix: Dict[str, Any],
        amount: float,
        department: str,
        currency: str
    ) -> Dict[str, Any]:
        """Apply approval matrix rules based on context."""
        applied_matrix = matrix.copy()
        
        # Example dynamic rules
        if amount > 1000000:
            applied_matrix['required_levels'] = ['L1', 'L2', 'L3', 'Board']
        elif amount > 100000:
            applied_matrix['required_levels'] = ['L1', 'L2', 'L3']
        elif amount > 10000:
            applied_matrix['required_levels'] = ['L1', 'L2']
        else:
            applied_matrix['required_levels'] = ['L1']
        
        # Department-specific rules
        if department in ['IT', 'Technology']:
            applied_matrix['cto_approval_required'] = amount > 50000
        
        # Currency adjustments
        if currency != 'USD':
            applied_matrix['forex_review_required'] = True
        
        return applied_matrix
    
    def _get_dop_threshold(self, dop_level: str, amount: float) -> float:
        """Get Delegation of Power threshold for a level."""
        dop_thresholds = {
            'L1': 10000,
            'L2': 50000,
            'L3': 100000,
            'L4': 500000,
            'L5': 1000000,
            'Board': float('inf')
        }
        return dop_thresholds.get(dop_level, 0)