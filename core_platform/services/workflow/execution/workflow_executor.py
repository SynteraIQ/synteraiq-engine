"""
Workflow Executor

Executes workflows via Temporal orchestration.
Handles workflow runs created from React Flow visual builder or programmatic definitions.

Phase 2 Update:
- Integrated UniversalWorkflowService for domain-agnostic workflow creation
- Integrated WorkflowTrackingRepository for comprehensive event tracking
- Integrated EntityValidationService for type-safe execution
- Added entity validation before workflow start
- Added tracking events for workflow lifecycle
- Added entity snapshots for audit trail
"""

from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from core_platform.entities.workflow import WorkflowDefinition, WorkflowRun
from core_platform.entities.workflow.workflow_tracking_event import TrackingEventType
from core_platform.repositories import WorkflowDefinitionRepository, WorkflowRunRepository, WorkflowTrackingRepository
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.services.workflow.common.universal_workflow_service import UniversalWorkflowService
from core_platform.services.workflow.registry.entity_validation_service import EntityValidationService
from core_platform.utils.logging import get_logger
from core_platform.constants import RUN_STATUS_RUNNING

# Temporal imports
from flow.temporal.workflows import UniversalWorkflow
from flow.temporal.models import WorkflowInput
from flow.core.models import WorkflowDefinition as FlowWorkflowDefinition

logger = get_logger(__name__)

# POC Constants
TEMPORAL_TASK_QUEUE = "workflow-execution-queue"
DEFAULT_WORKFLOW_TIMEOUT_DAYS = 7


class WorkflowExecutor:
    """
    Executor for workflows via Temporal.
    
    Responsibilities:
    1. Validates entities against JSON schemas (type-safe)
    2. Creates workflow runs with entity snapshots (audit trail)
    3. Tracks all workflow events (observability)
    4. Prepares workflow definition for Temporal
    5. Starts UniversalWorkflow
    6. Returns execution details with tracking
    
    New Features (Phase 2):
    - Domain-agnostic execution (works for ANY entity type)
    - Entity validation before start
    - Entity snapshots for immutable audit trail
    - SLA deadline tracking
    - Progress tracking
    - Complete event tracking
    """
    
    def __init__(
        self,
        session: AsyncSession,
        temporal_client: Optional[TemporalClient] = None
    ):
        self.session = session
        self._temporal_client = temporal_client
        
        # Repositories
        self.definition_repo = WorkflowDefinitionRepository(session)
        self.run_repo = WorkflowRunRepository(session)
        self.tracking_repo = WorkflowTrackingRepository(session)  # NEW: Phase 2
        
        # Services
        self.universal_service = UniversalWorkflowService(session)  # NEW: Phase 2
        self.validation_service = EntityValidationService(session)  # NEW: Phase 2
    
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
        workspace_id: Optional[UUID],
        started_by: UUID,
        sla_hours: Optional[int] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Execute a workflow (Phase 2 - Enterprise Architecture).
        
        New in Phase 2:
        - Validates entity data against workflow's JSON schema
        - Creates entity snapshot for audit trail
        - Tracks workflow_started event
        - Calculates SLA deadline
        - Uses UniversalWorkflowService for workflow run creation
        
        Args:
            workflow_id: ID of the visual workflow definition
            entity_type: Type of entity being processed
            entity_id: ID of the entity
            inputs: Input data for the workflow (includes entity data)
            account_id: Account ID
            workspace_id: Workspace ID
            started_by: User who started the workflow
            sla_hours: Optional SLA deadline in hours
            
        Returns:
            ServiceResult with execution details
        """
        try:
            logger.info(
                f"Starting workflow execution (Phase 2)",
                extra={
                    "workflow_id": str(workflow_id),
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "workspace_id": str(workspace_id)
                }
            )
            
            # Step 1: Load workflow definition
            workflow_def = await self.definition_repo.get_by_id(workflow_id)
            if not workflow_def:
                return ServiceResult.error_result(
                    message=f"Workflow not found: {workflow_id}",
                    errors=["Workflow definition does not exist"]
                )
            
            # Validate workflow is active
            if not workflow_def.is_active:
                return ServiceResult.error_result(
                    message="Workflow is not active",
                    errors=["Cannot execute inactive workflow"]
                )
            
            logger.info(f"Loaded workflow definition: {workflow_def.name}")
            
            # Step 2: NEW - Validate entity data (Phase 2)
            entity_data = inputs.get('entity', inputs)  # Support both formats
            
            validation_result = await self.validation_service.validate_for_workflow(
                workflow_id=workflow_id,
                entity_data=entity_data
            )
            
            if not validation_result.valid:
                logger.warning(
                    f"Entity validation failed: {validation_result.error_summary}",
                    extra={
                        "workflow_id": str(workflow_id),
                        "errors": validation_result.errors
                    }
                )
                return ServiceResult.error_result(
                    message=f"Entity validation failed: {validation_result.error_summary}",
                    errors=[e.message for e in validation_result.errors]
                )
            
            logger.info("Entity validation passed ✓")
            
            # Step 3: NEW - Create workflow run with UniversalWorkflowService (Phase 2)
            run_result = await self.universal_service.start_workflow_run(
                definition_id=workflow_id,
                entity_type=entity_type,
                entity_id=entity_id,
                entity_data=entity_data,
                started_by=started_by,
                workspace_id=workspace_id,
                account_id=account_id,
                context=inputs,
                sla_hours=sla_hours
            )
            
            if not run_result.success:
                return ServiceResult.error_result(
                    message=f"Failed to create workflow run: {run_result.errors}",
                    errors=run_result.errors if isinstance(run_result.errors, list) else [str(run_result.errors)]
                )
            
            created_run = run_result.data
            
            logger.info(
                f"Created workflow run with entity snapshot ✓",
                extra={
                    "workflow_run_id": str(created_run.id),
                    "run_number": created_run.run_number,
                    "sla_deadline": created_run.sla_deadline.isoformat() if created_run.sla_deadline else None
                }
            )
            
            # Step 4: NEW - Track workflow_started event (Phase 2)
            # Use the validated workspace_id from created_run (could be None if workspace doesn't exist)
            await self.tracking_repo.create_event(
                workflow_run_id=created_run.id,
                event_type=TrackingEventType.WORKFLOW_STARTED,
                workspace_id=created_run.workspace_id,  # Use validated workspace_id from created_run
                account_id=account_id,
                actor_id=started_by,
                actor_type='user',
                metadata={
                    'workflow_name': workflow_def.name,
                    'workflow_type': workflow_def.workflow_type,
                    'entity_type': entity_type,
                    'entity_id': str(entity_id),
                    'domain': workflow_def.domain,
                    'sla_deadline': created_run.sla_deadline.isoformat() if created_run.sla_deadline else None
                }
            )
            
            logger.info("Tracked workflow_started event ✓")
            
            # Step 5: Determine initial step from workflow definition
            initial_step_id = None
            if workflow_def.definition and isinstance(workflow_def.definition, dict):
                step_groups = workflow_def.definition.get('step_groups', [])
                if step_groups and len(step_groups) > 0:
                    first_group = step_groups[0]
                    steps = first_group.get('steps', [])
                    if steps and len(steps) > 0:
                        initial_step_id = steps[0].get('id')
            
            # Update current_step
            if initial_step_id:
                created_run.current_step = initial_step_id
                await self.session.flush()
            
            # CRITICAL: Commit the transaction BEFORE starting Temporal workflow
            # The Temporal activity will run in a separate DB session and needs to see the workflow_run record
            await self.session.commit()
            logger.debug(f"Committed workflow_run {created_run.id} to database before starting Temporal workflow")
            
            # Step 6: Prepare Temporal input
            temporal_input = self._prepare_temporal_input(
                workflow_def=workflow_def,
                workflow_run=created_run,
                inputs=inputs
            )
            
            # Step 7: Start Temporal workflow (if client available)
            temporal_client = await self._ensure_temporal_client()
            
            if temporal_client:
                try:
                    # Generate workflow ID for Temporal
                    temporal_workflow_id = f"workflow-run-{created_run.id}"
                    
                    # Start UniversalWorkflow
                    handle = await temporal_client.start_workflow(
                        UniversalWorkflow.run,
                        temporal_input,
                        id=temporal_workflow_id,
                        task_queue=TEMPORAL_TASK_QUEUE
                    )
                    
                    logger.info(
                        f"Started Temporal workflow ✓",
                        extra={
                            "workflow_run_id": str(created_run.id),
                            "temporal_workflow_id": temporal_workflow_id
                        }
                    )
                    
                    # Update run status to RUNNING (already set, just flush)
                    await self.session.flush()
                    
                    return ServiceResult.success_result(
                        message=f"Workflow {created_run.run_number} started successfully",
                        data={
                            # Core IDs
                            "workflow_run_id": str(created_run.id),
                            "workflow_id": str(workflow_id),
                            "temporal_workflow_id": temporal_workflow_id,
                            
                            # Status & Progress (Phase 2)
                            "status": created_run.status,
                            "run_number": created_run.run_number,
                            "progress_percentage": created_run.progress_percentage,
                            
                            # Timing
                            "started_at": created_run.started_at.isoformat() if created_run.started_at else None,
                            
                            # SLA (Phase 2)
                            "sla_deadline": created_run.sla_deadline.isoformat() if created_run.sla_deadline else None,
                            "sla_status": created_run.sla_status,
                            
                            # Entity
                            "entity_type": entity_type,
                            "entity_id": str(entity_id),
                            
                            # Phase 2 Features
                            "features": {
                                "entity_validation": "passed",
                                "entity_snapshot": "created",
                                "event_tracking": "enabled",
                                "sla_tracking": "enabled" if created_run.sla_deadline else "disabled"
                            }
                        }
                    )
                    
                except Exception as e:
                    logger.error(f"Failed to start Temporal workflow: {str(e)}", exc_info=True)
                    
                    # Track failure event
                    await self.tracking_repo.create_event(
                        workflow_run_id=created_run.id,
                        event_type=TrackingEventType.WORKFLOW_FAILED,
                        workspace_id=workspace_id,
                        account_id=account_id,
                        actor_type='system',
                        metadata={'error': str(e), 'phase': 'temporal_start'}
                    )
                    
                    return ServiceResult.error_result(
                        message="Failed to start workflow execution",
                        errors=[f"Temporal error: {str(e)}"]
                    )
            else:
                # No Temporal client - return POC response
                logger.warning("Temporal client not available - POC mode")
                return ServiceResult.success_result(
                    message=f"Workflow {created_run.run_number} created (Temporal unavailable - POC mode)",
                    data={
                        # Core IDs
                        "workflow_run_id": str(created_run.id),
                        "workflow_id": str(workflow_id),
                        "run_number": created_run.run_number,
                        
                        # Status & Progress (Phase 2)
                        "status": created_run.status,
                        "progress_percentage": created_run.progress_percentage,
                        
                        # Timing
                        "started_at": created_run.started_at.isoformat() if created_run.started_at else None,
                        
                        # SLA (Phase 2)
                        "sla_deadline": created_run.sla_deadline.isoformat() if created_run.sla_deadline else None,
                        "sla_status": created_run.sla_status,
                        
                        # Entity
                        "entity_type": entity_type,
                        "entity_id": str(entity_id),
                        
                        # Note
                        "note": "Temporal client not available - workflow run created but not executed",
                        
                        # Phase 2 Features (still work!)
                        "features": {
                            "entity_validation": "passed",
                            "entity_snapshot": "created",
                            "event_tracking": "enabled",
                            "sla_tracking": "enabled" if created_run.sla_deadline else "disabled"
                        }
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
    ) -> WorkflowInput:
        """
        Prepare input for Temporal UniversalWorkflow.
        
        Converts workflow definition to format expected by UniversalWorkflow.
        """
        # Merge the workflow definition with name and description from the entity
        workflow_def_dict = {
            "name": workflow_def.name,
            "description": workflow_def.description or "",
            **workflow_def.definition
        }
        
        # Convert the workflow definition to FlowWorkflowDefinition
        flow_workflow_def = FlowWorkflowDefinition.from_dict(workflow_def_dict)
        
        # Extract entity info from context, fallback to entity_snapshot if available
        entity_data = workflow_run.context.get("entity")
        if not entity_data:
            # Try entity_snapshot if entity is not in context
            entity_data = workflow_run.entity_snapshot if hasattr(workflow_run, 'entity_snapshot') and workflow_run.entity_snapshot else {}
        
        # Ensure entity_data has at least basic info for validation
        if not entity_data or entity_data == {}:
            entity_data = {
                "id": str(workflow_run.entity_id),
                "type": workflow_run.entity_type,
                "_fallback": True
            }
        
        entity_type = workflow_run.entity_type or workflow_run.context.get("entity_type", "capex_proposal")
        entity_id_raw = workflow_run.entity_id or workflow_run.context.get("entity_id")
        
        # Ensure entity_id is a UUID
        from uuid import UUID as PyUUID
        if isinstance(entity_id_raw, str):
            entity_id = PyUUID(entity_id_raw)
        elif isinstance(entity_id_raw, PyUUID):
            entity_id = entity_id_raw
        else:
            # Fallback to workflow_run.id if no entity_id
            entity_id = workflow_run.id
        
        # Build additional context
        context = {
            "workflow": {
                "run_id": str(workflow_run.id),
                "definition_id": str(workflow_def.id),
                "name": workflow_def.name,
                "type": workflow_def.workflow_type,
                "flavor": workflow_def.workflow_flavor or "visual"
            },
            "inputs": inputs
        }
        
        return WorkflowInput(
            workflow_run_id=workflow_run.id,
            workflow_definition=flow_workflow_def,
            entity_type=entity_type,
            entity_id=entity_id,
            entity_data=entity_data,
            workspace_id=workflow_run.workspace_id,
            account_id=workflow_run.account_id,
            started_by=workflow_run.started_by,
            sla_deadline=workflow_run.sla_deadline if workflow_run.sla_deadline is not None else None,
            context=context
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
        workflow_run_id: UUID,
        include_timeline: bool = False
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get status of a workflow run (Phase 2 Enhanced).
        
        New in Phase 2:
        - Includes SLA status and deadline
        - Includes progress percentage
        - Includes run number
        - Optional timeline of tracking events
        
        Args:
            workflow_run_id: ID of the workflow run
            include_timeline: Whether to include event timeline
            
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
            
            response_data = {
                # Core IDs
                "workflow_run_id": str(workflow_run.id),
                "workflow_definition_id": str(workflow_run.workflow_definition_id),
                "run_number": workflow_run.run_number,
                
                # Status & Progress (Phase 2)
                "status": workflow_run.status,
                "current_step": workflow_run.current_step,
                "progress_percentage": workflow_run.progress_percentage,
                
                # Timing
                "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                
                # SLA (Phase 2)
                "sla_deadline": workflow_run.sla_deadline.isoformat() if workflow_run.sla_deadline else None,
                "sla_status": workflow_run.sla_status,
                
                # Entity
                "entity_type": workflow_run.entity_type,
                "entity_id": str(workflow_run.entity_id),
                
                # Context
                "context": workflow_run.context
            }
            
            # Include timeline if requested (Phase 2)
            if include_timeline:
                timeline_events = await self.tracking_repo.get_workflow_timeline(
                    workflow_run_id=workflow_run_id,
                    include_actor=True
                )
                
                response_data["timeline"] = [
                    {
                        "timestamp": event.timestamp.isoformat(),
                        "event_type": event.event_type.value,
                        "step_id": event.step_id,
                        "step_name": event.step_name,
                        "actor_type": event.actor_type,
                        "actor_name": event.actor.full_name if event.actor else None,
                        "metadata": event.event_metadata
                    }
                    for event in timeline_events
                ]
            
            return ServiceResult.success_result(
                message="Workflow run status retrieved",
                data=response_data
            )
            
        except Exception as e:
            logger.error(f"Error getting workflow run status: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get workflow run status",
                errors=[str(e)]
            )

