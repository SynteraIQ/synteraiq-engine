"""
Workflow Executor

Executes workflows via Temporal orchestration.
Handles workflow runs created from React Flow visual builder or programmatic definitions.
"""

from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from core_platform.entities.workflow import WorkflowDefinition, WorkflowRun
from core_platform.repositories import WorkflowDefinitionRepository, WorkflowRunRepository
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger
from core_platform.constants import RUN_STATUS_RUNNING

# Temporal imports
from flow.temporal.workflows.conductor_workflow import ConductorWorkflow, ConductorInput

logger = get_logger(__name__)

# POC Constants
TEMPORAL_TASK_QUEUE = "workflow-execution-queue"
DEFAULT_WORKFLOW_TIMEOUT_DAYS = 7


class WorkflowExecutor:
    """
    Executor for workflows via Temporal.
    
    Responsibilities:
    1. Creates WorkflowRun entity
    2. Prepares workflow definition for Temporal
    3. Starts ConductorWorkflow
    4. Returns execution details
    5. Tracks workflow progress
    """
    
    def __init__(
        self,
        session: AsyncSession,
        temporal_client: Optional[TemporalClient] = None
    ):
        self.session = session
        self._temporal_client = temporal_client
        self.definition_repo = WorkflowDefinitionRepository(session)
        self.run_repo = WorkflowRunRepository(session)
    
    async def _ensure_temporal_client(self) -> Optional[TemporalClient]:
        """Ensure Temporal client is available."""
        if not self._temporal_client:
            try:
                from flow.temporal.client import get_temporal_client
                self._temporal_client = await get_temporal_client()
                logger.info("Temporal client initialized")
            except Exception as e:
                logger.warning(f"Could not initialize Temporal client: {e}")
        return self._temporal_client
    
    async def execute_workflow(
        self,
        workflow_id: UUID,
        entity_type: str,
        entity_id: UUID,
        inputs: Dict[str, Any],
        account_id: UUID,
        workspace_id: UUID,
        started_by: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Execute a workflow.
        
        Args:
            workflow_id: ID of the visual workflow definition
            entity_type: Type of entity being processed
            entity_id: ID of the entity
            inputs: Input data for the workflow
            account_id: Account ID
            workspace_id: Workspace ID
            started_by: User who started the workflow
            
        Returns:
            ServiceResult with execution details
        """
        try:
            logger.info(
                f"Starting workflow execution",
                extra={
                    "workflow_id": str(workflow_id),
                    "entity_type": entity_type,
                    "entity_id": str(entity_id)
                }
            )
            
            # Step 1: Load workflow definition
            workflow_def = await self.definition_repo.get_by_id(workflow_id)
            if not workflow_def:
                return ServiceResult.error_result(
                    message=f"Workflow not found: {workflow_id}",
                    errors=["Workflow definition does not exist"]
                )
            
            # Note: Can execute any workflow flavor (visual, programmatic, etc.)
            # The workflow_flavor field is informational only
            
            # Validate workflow is active
            if not workflow_def.is_active:
                return ServiceResult.error_result(
                    message="Workflow is not active",
                    errors=["Cannot execute inactive workflow"]
                )
            
            # Step 2: Determine initial step from workflow definition
            initial_step_id = None
            if workflow_def.definition and isinstance(workflow_def.definition, dict):
                step_groups = workflow_def.definition.get('step_groups', [])
                if step_groups and len(step_groups) > 0:
                    first_group = step_groups[0]
                    steps = first_group.get('steps', [])
                    if steps and len(steps) > 0:
                        initial_step_id = steps[0].get('id')
            
            # Step 3: Create WorkflowRun entity
            workflow_run = WorkflowRun(
                workflow_definition_id=workflow_id,
                entity_type=entity_type,
                entity_id=entity_id,
                run_number=await self._generate_run_number(workspace_id),
                status=RUN_STATUS_RUNNING,  # Start as 'running' (pending not in constraint)
                current_step=initial_step_id,  # Set initial step
                context={
                    "inputs": inputs,
                    "entity": {
                        "type": entity_type,
                        "id": str(entity_id)
                    },
                    "workflow": {
                        "id": str(workflow_id),
                        "name": workflow_def.name,
                        "flavor": "visual"
                    }
                },
                started_by=started_by,
                started_at=datetime.utcnow(),
                account_id=account_id,
                workspace_id=workspace_id
                # Note: account_id from TenantScopedMixin, workspace_id from WorkspaceScopedMixin
            )
            
            # Save workflow run to database
            created_run = await self.run_repo.create_entity(workflow_run)
            
            logger.info(
                f"Created workflow run",
                extra={
                    "workflow_run_id": str(created_run.id),
                    "initial_step": initial_step_id
                }
            )
            
            # Step 4: Prepare Temporal input
            temporal_input = self._prepare_temporal_input(
                workflow_def=workflow_def,
                workflow_run=created_run,
                inputs=inputs
            )
            
            # Step 5: Start Temporal workflow (if client available)
            temporal_client = await self._ensure_temporal_client()
            
            if temporal_client:
                try:
                    # Generate workflow ID for Temporal
                    temporal_workflow_id = f"workflow-run-{created_run.id}"
                    
                    # Start ConductorWorkflow
                    handle = await temporal_client.start_workflow(
                        ConductorWorkflow.run,
                        temporal_input,
                        id=temporal_workflow_id,
                        task_queue=TEMPORAL_TASK_QUEUE
                    )
                    
                    logger.info(
                        f"Started Temporal workflow",
                        extra={
                            "workflow_run_id": str(created_run.id),
                            "temporal_workflow_id": temporal_workflow_id
                        }
                    )
                    
                    # Update run status to RUNNING (already set on creation, just flush)
                    await self.session.flush()
                    
                    return ServiceResult.success_result(
                        message="Workflow execution started successfully",
                        data={
                            "workflow_run_id": str(created_run.id),
                            "workflow_id": str(workflow_id),
                            "temporal_workflow_id": temporal_workflow_id,
                            "status": created_run.status,
                            "started_at": created_run.started_at.isoformat() if created_run.started_at else None,
                            "entity_type": entity_type,
                            "entity_id": str(entity_id)
                        }
                    )
                    
                except Exception as e:
                    logger.error(f"Failed to start Temporal workflow: {str(e)}", exc_info=True)
                    return ServiceResult.error_result(
                        message="Failed to start workflow execution",
                        errors=[f"Temporal error: {str(e)}"]
                    )
            else:
                # No Temporal client - return POC response
                logger.warning("Temporal client not available - POC mode")
                return ServiceResult.success_result(
                    message="Workflow run created (Temporal unavailable - POC mode)",
                    data={
                        "workflow_run_id": str(created_run.id),
                        "workflow_id": str(workflow_id),
                        "status": created_run.status,
                        "started_at": created_run.started_at.isoformat() if created_run.started_at else None,
                        "entity_type": entity_type,
                        "entity_id": str(entity_id),
                        "note": "Temporal client not available - workflow run created but not executed"
                    }
                )
            
        except Exception as e:
            logger.error(f"Error executing workflow: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to execute workflow",
                errors=[str(e)]
            )
    
    def _prepare_temporal_input(
        self,
        workflow_def: WorkflowDefinition,
        workflow_run: WorkflowRun,
        inputs: Dict[str, Any]
    ) -> ConductorInput:
        """
        Prepare input for Temporal ConductorWorkflow.
        
        Converts visual workflow definition to format expected by ConductorWorkflow.
        """
        # The definition is already in the correct format from our transformer
        # (created by ReactFlowTransformer in Step 2)
        # Add the workflow definition ID and metadata to the definition
        workflow_definition = {
            **workflow_def.definition,
            "id": str(workflow_def.id),
            "name": workflow_def.name,
            "description": workflow_def.description or workflow_def.definition.get("description", ""),
            "version": workflow_def.version,
        }
        
        # Build execution context
        context = {
            "workflow": {
                "run_id": str(workflow_run.id),
                "definition_id": str(workflow_def.id),
                "name": workflow_def.name,
                "type": workflow_def.workflow_type,
                "flavor": "visual"
            },
            "inputs": inputs,
            "entity": workflow_run.context.get("entity", {}),
            "user": {
                "id": str(workflow_run.started_by) if workflow_run.started_by else None
            },
            "account_id": str(workflow_run.account_id) if workflow_run.account_id else None,
            "workspace_id": str(workflow_run.workspace_id) if workflow_run.workspace_id else None,
            "user_id": str(workflow_run.started_by) if workflow_run.started_by else None,
            "steps": {}  # Will be populated during execution
        }
        
        return ConductorInput(
            workflow_definition=workflow_definition,
            context=context,
            workflow_run_id=str(workflow_run.id),
            account_id=str(workflow_run.account_id) if workflow_run.account_id else None,
            workspace_id=str(workflow_run.workspace_id) if workflow_run.workspace_id else None,
            user_id=str(workflow_run.started_by) if workflow_run.started_by else None
        )
    
    async def _generate_run_number(self, workspace_id: UUID) -> str:
        """
        Generate a unique run number for the workspace.
        
        For POC: simple timestamp-based number.
        """
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        return f"VWF-{timestamp}"
    
    async def get_workflow_run_status(
        self,
        workflow_run_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get status of a workflow run.
        
        Args:
            workflow_run_id: ID of the workflow run
            
        Returns:
            ServiceResult with run status details
        """
        try:
            workflow_run = await self.run_repo.get_by_id(workflow_run_id)
            
            if not workflow_run:
                return ServiceResult.error_result(
                    message=f"Workflow run not found: {workflow_run_id}",
                    errors=["Workflow run does not exist"]
                )
            
            return ServiceResult.success_result(
                message="Workflow run status retrieved",
                data={
                    "workflow_run_id": str(workflow_run.id),
                    "workflow_definition_id": str(workflow_run.workflow_definition_id),
                    "status": workflow_run.status,
                    "current_step": workflow_run.current_step,
                    "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                    "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                    "entity_type": workflow_run.entity_type,
                    "entity_id": str(workflow_run.entity_id),
                    "context": workflow_run.context
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting workflow run status: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get workflow run status",
                errors=[str(e)]
            )

