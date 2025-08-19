"""
Workflow Execution Engine for the Flow System.

This is the RUNTIME EXECUTION engine that handles:
- Starting and orchestrating workflow runs
- Managing step executions and approvals
- Tracking real-time workflow status
- Integrating with Temporal, agents, notifications, and rules

NOTE: This is different from core_platform/services/workflow/workflow_service.py
which handles database CRUD operations. This engine handles the actual
workflow EXECUTION and orchestration.

Renamed from workflow_service.py to workflow_execution_engine.py to avoid confusion.
"""
from typing import Dict, Any, Optional, List, Union
from datetime import datetime, timezone, timedelta
from uuid import UUID, uuid4
from enum import Enum
import asyncio
import logging
import json

from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from flow.core.models import (
    WorkflowDefinition,
    Step,
    StepGroup,
    ExecutionType
)
# Import database entities for persistence
from core_platform.entities.core.workflow import WorkflowRun as WorkflowRunEntity, StepRun as StepRunEntity
from core_platform.repositories.workflow import WorkflowRunRepository
# Keep in-memory models for compatibility
from flow.core.models import WorkflowRun, StepRun
# Removed approval agent - approvals are handled through workflow steps
# from flow.agents.approval import (
#     ApprovalAgent,
#     approval_state_manager,
#     ApprovalStatus
# )
from flow.temporal.client import get_temporal_client
from flow.temporal.workflows import ConductorWorkflow
from flow.utils.monitoring import WorkflowMonitor, log_step_result
from flow.utils.serialization import to_dict, from_dict
from flow.temporal.activities.notifications import NotificationChannel

logger = logging.getLogger(__name__)


class WorkflowStatus(Enum):
    """Workflow execution status."""
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class WorkflowService:
    """
    Main workflow service that orchestrates the entire workflow system.
    
    This service:
    - Accepts dynamic workflow definitions
    - Launches Temporal workflows
    - Manages approvals
    - Tracks execution status
    - Handles notifications
    """
    
    def __init__(self, session: Optional[AsyncSession] = None):
        self.session = session
        self.temporal_client: Optional[TemporalClient] = None
        self._active_runs: Dict[str, WorkflowRun] = {}
        self._step_runs: Dict[str, Dict[str, StepRun]] = {}  # run_id -> {step_id -> StepRun}
        self._temporal_handles: Dict[str, Any] = {}  # run_id -> TemporalHandle
    
    async def initialize(self):
        """Initialize the workflow service."""
        try:
            self.temporal_client = await get_temporal_client()
            logger.info("Workflow service initialized with Temporal client")
        except Exception as e:
            logger.warning(f"Running without Temporal: {e}")
            self.temporal_client = None
    
    async def start_workflow_run(
        self,
        workflow_input: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Start a new workflow run from dynamic input.
        
        Args:
            workflow_input: Dynamic workflow definition including:
                - name: Workflow name
                - steps: List of step definitions
                - groups: Optional step groups
                - metadata: Optional metadata
            context: Execution context including:
                - account_id: Account identifier
                - user_id: User initiating the workflow
                - proposal_id: Optional proposal ID (for CapEx)
                - Any other domain-specific data
        
        Returns:
            Dictionary containing:
                - run_id: Unique workflow run identifier
                - status: Current workflow status
                - temporal_id: Temporal workflow ID (if using Temporal)
                - message: Status message
        """
        try:
            # Create workflow definition from input
            workflow_def = self._create_workflow_definition(workflow_input)
            
            # Generate run ID
            run_id = str(uuid4())
            
            # Initialize workflow_run_entity
            workflow_run_entity = None
            
            # Persist to database if session is available
            if self.session:
                # Get account_id and workspace_id from context
                account_id = context.get('account_id')
                workspace_id = context.get('workspace_id')
                
                # Import SQLAlchemy functions
                from sqlalchemy import select, and_
                
                # If workspace_id not provided, get from proposal or use default
                if not workspace_id and context.get('proposal_id'):
                    # Get workspace from proposal
                    from core_platform.entities.finance import CapExProposal
                    stmt = select(CapExProposal.workspace_id).where(
                        CapExProposal.id == UUID(context['proposal_id'])
                    )
                    result = await self.session.execute(stmt)
                    workspace_id = result.scalar_one_or_none()
                
                # If still no workspace, get default
                if not workspace_id and account_id:
                    from core_platform.entities.core import Workspace
                    stmt = select(Workspace.id).where(
                        and_(
                            Workspace.account_id == UUID(account_id),
                            Workspace.deleted_at.is_(None)
                        )
                    ).order_by(Workspace.created_at).limit(1)
                    result = await self.session.execute(stmt)
                    workspace_id = result.scalar_one_or_none()
                
                # Create a WorkflowDefinition record if it doesn't exist
                from core_platform.entities.core.workflow import WorkflowDefinition as WorkflowDefinitionEntity
                from core_platform.entities.core.workflow import WorkflowTemplate as WorkflowTemplateEntity
                definition_id = uuid4()
                
                # Check if a definition with this name and version already exists
                stmt = select(WorkflowDefinitionEntity.id).where(
                    and_(
                        WorkflowDefinitionEntity.name == workflow_def.name,
                        WorkflowDefinitionEntity.version == workflow_def.version,
                        WorkflowDefinitionEntity.account_id == UUID(account_id) if account_id else None
                    )
                ).limit(1)
                result = await self.session.execute(stmt)
                existing_def_id = result.scalar_one_or_none()
                
                if existing_def_id:
                    definition_id = existing_def_id
                    logger.info(f"Using existing workflow definition {definition_id}")
                else:
                    # For MVP, skip template creation - just create the definition
                    # Templates are for reusable patterns, definitions are actual workflows
                    template_id = None  # No template for MVP
                    
                    # Create new definition
                    slug = f"{workflow_def.name.lower().replace(' ', '-')}-{workspace_id or 'default'}"[:255]
                    
                    workflow_def_entity = WorkflowDefinitionEntity(
                        id=definition_id,
                        account_id=UUID(account_id) if account_id else None,
                        workspace_id=workspace_id,
                        name=workflow_def.name,
                        description=workflow_def.description or f"Auto-created definition for {workflow_def.name}",
                        domain="finance" if context.get('proposal_id') else "general",
                        version=workflow_def.version,
                        status="draft",  # Start in DRAFT status - only activate when workflow starts successfully
                        definition={
                            "name": workflow_def.name,
                            "description": workflow_def.description,
                            "version": workflow_def.version,
                            "step_groups": [
                                {
                                    "id": group.id,
                                    "name": group.name,
                                    "execution_type": group.execution_type,
                                    "steps": [
                                        {
                                            "id": step.id,
                                            "name": step.name,
                                            "type": step.type,
                                            "agent_type": step.agent_type,
                                            "inputs": step.inputs
                                        } for step in group.steps
                                    ]
                                } for group in workflow_def.step_groups
                            ] if workflow_def.step_groups else [],
                            "metadata": workflow_def.metadata
                        },
                        created_by=UUID(context['user_id']) if context.get('user_id') else None,
                        updated_by=UUID(context['user_id']) if context.get('user_id') else None
                    )
                    self.session.add(workflow_def_entity)
                    await self.session.flush()
                    logger.info(f"Created new workflow definition {definition_id}")
                
                # Create workflow run entity
                workflow_run_entity = WorkflowRunEntity(
                    id=UUID(run_id),
                    account_id=UUID(account_id) if account_id else None,
                    workspace_id=workspace_id,
                    workflow_definition_id=definition_id,  # Reference to simplified definition
                    definition_version=workflow_def.version,
                    initiated_by=UUID(context['user_id']) if context.get('user_id') else None,
                    definition_snapshot={
                        "name": workflow_def.name,
                        "description": workflow_def.description,
                        "version": workflow_def.version,
                        "step_groups": [
                            {
                                "id": group.id,
                                "name": group.name,
                                "execution_type": group.execution_type,
                                "steps": [
                                    {
                                        "id": step.id,
                                        "name": step.name,
                                        "type": step.type,
                                        "agent_type": step.agent_type,
                                        "inputs": step.inputs
                                    } for step in group.steps
                                ]
                            } for group in workflow_def.step_groups
                        ] if workflow_def.step_groups else [],
                        "metadata": workflow_def.metadata
                    },
                    target_type="CapExProposal" if context.get('proposal_id') else "Generic",
                    target_id=UUID(context['proposal_id']) if context.get('proposal_id') else UUID(run_id),
                    domain="finance" if context.get('proposal_id') else "general",
                    context=context,
                    status="PENDING",
                    started_at=datetime.utcnow(),  # Use timezone-naive datetime
                    created_by=UUID(context['user_id']) if context.get('user_id') else None,
                    updated_by=UUID(context['user_id']) if context.get('user_id') else None
                )
                
                self.session.add(workflow_run_entity)
                await self.session.flush()
                logger.info(f"Persisted workflow run {run_id} to database")
            
            # Create in-memory workflow run for compatibility
            workflow_run = WorkflowRun(
                id=run_id,
                workflow_name=workflow_def.name,
                started_at=datetime.now(timezone.utc),
                status="pending",
                context=context
            )
            
            # Create step runs
            step_runs = self._create_step_runs(workflow_def, run_id)
            self._step_runs[run_id] = {sr.step_id: sr for sr in step_runs}
            
            # Persist step runs to database if session is available
            if self.session and workflow_run_entity:
                all_steps = workflow_def.get_all_steps()
                logger.info(f"Found {len(all_steps)} steps in workflow definition")
                for idx, step in enumerate(all_steps):
                    logger.debug(f"Creating step run for step {step.id}: {step.name}")
                    step_run_entity = StepRunEntity(
                        id=uuid4(),
                        account_id=UUID(account_id) if account_id else None,
                        workspace_id=workspace_id,
                        workflow_run_id=UUID(run_id),
                        group_id="default",  # Default group for MVP
                        step_id=step.id,
                        step_name=step.name,
                        step_type=step.type,
                        agent_type=step.agent_type if hasattr(step, 'agent_type') else "system",
                        agent_engine="local",  # Local execution for MVP
                        agent_config={},
                        status="PENDING",
                        inputs=step.inputs,
                        created_by=UUID(context['user_id']) if context.get('user_id') else None,
                        updated_by=UUID(context['user_id']) if context.get('user_id') else None
                    )
                    self.session.add(step_run_entity)
                await self.session.flush()
                logger.info(f"Persisted {len(workflow_def.get_all_steps())} step runs to database")
                
                # Step 2: Activate the workflow definition and run now that all components are successfully created
                if workflow_run_entity:
                    try:
                        # Update workflow definition to published/active status
                        from sqlalchemy import update
                        
                        update_stmt = update(WorkflowDefinitionEntity).where(
                            WorkflowDefinitionEntity.id == definition_id
                        ).values(
                            status="published",
                            updated_by=UUID(context['user_id']) if context.get('user_id') else None
                        )
                        await self.session.execute(update_stmt)
                        
                        # Update workflow run to running status
                        update_stmt = update(WorkflowRunEntity).where(
                            WorkflowRunEntity.id == UUID(run_id)
                        ).values(
                            status="RUNNING",
                            started_at=datetime.utcnow()
                        )
                        await self.session.execute(update_stmt)
                        
                        await self.session.flush()
                        logger.info(f"✅ Activated workflow definition {definition_id} and workflow run {run_id}")
                        
                    except Exception as e:
                        logger.error(f"❌ Failed to activate workflow components: {e}")
                        # Don't raise here - the entities are created, just not activated
                        # This allows for manual activation later if needed
            
            # Store active run
            self._active_runs[run_id] = workflow_run
            
            # Create monitor for this workflow
            monitor = WorkflowMonitor(workflow_def.name, run_id)
            
            # Log workflow start
            await monitor.trace_workflow_start(
                workflow_id=run_id,
                workflow_name=workflow_def.name,
                context=context
            )
            
            # Launch Temporal workflow if available
            temporal_id = None
            if self.temporal_client:
                temporal_id = await self._launch_temporal_workflow(
                    run_id,
                    workflow_def,
                    context
                )
                workflow_run.metadata = {"temporal_id": temporal_id}
            else:
                # Execute locally for MVP
                asyncio.create_task(
                    self._execute_local_workflow(run_id, workflow_def, context)
                )
            
            # Update status to running
            workflow_run.mark_started()
            
            # Update database status
            if self.session and workflow_run_entity:
                workflow_run_entity.status = "RUNNING"
                await self.session.flush()
            
            logger.info(
                f"Started workflow run {run_id}",
                extra={
                    "run_id": run_id,
                    "workflow_name": workflow_def.name,
                    "temporal_id": temporal_id,
                    "context": context
                }
            )
            
            # Send notification
            await self._send_notification(
                channel="in-app",
                recipient=context.get("user_id", "system"),
                subject="Workflow Started",
                message=f"Workflow '{workflow_def.name}' has been started",
                metadata={"run_id": run_id}
            )
            
            return {
                "run_id": run_id,
                "definition_id": str(definition_id) if workflow_run_entity else None,
                "status": "running",
                "temporal_id": temporal_id,
                "message": f"Workflow '{workflow_def.name}' started successfully",
                "total_steps": len(workflow_def.get_all_steps()),
                "context": context
            }
            
        except Exception as e:
            logger.error(f"Failed to start workflow: {e}", exc_info=True)
            return {
                "run_id": None,
                "status": "failed",
                "error": str(e),
                "message": f"Failed to start workflow: {e}"
            }
    
    async def approve_step(
        self,
        step_id: str,
        user_id: str,
        decision: bool = True,
        comment: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Approve or reject a workflow step.
        
        Args:
            step_id: Step identifier (either the step_run.id or step_run.step_id)
            user_id: User making the approval decision
            decision: True for approve, False for reject
            comment: Optional comment for the decision
        
        Returns:
            Dictionary containing:
                - success: Whether the approval was processed
                - step_id: The step that was approved/rejected
                - decision: The decision made
                - message: Status message
        """
        try:
            # Try to find the step run in the database
            if self.session:
                from sqlalchemy import select, update, or_
                
                # Find step run by ID or step_id
                stmt = select(StepRunEntity).where(
                    or_(
                        StepRunEntity.id == UUID(step_id) if len(step_id) == 36 else False,
                        StepRunEntity.step_id == step_id
                    )
                )
                result = await self.session.execute(stmt)
                step_run_entity = result.scalar_one_or_none()
                
                if step_run_entity and step_run_entity.status in ["PENDING", "PENDING_APPROVAL"]:
                    # Update the step run
                    update_stmt = update(StepRunEntity).where(
                        StepRunEntity.id == step_run_entity.id
                    ).values(
                        status="APPROVED" if decision else "REJECTED",
                        end_time=datetime.utcnow(),
                        outputs={
                            "approved": decision,
                            "approved_by": user_id,
                            "comment": comment,
                            "approved_at": datetime.utcnow().isoformat()
                        },
                        updated_by=UUID(user_id) if user_id else None
                    )
                    await self.session.execute(update_stmt)
                    await self.session.flush()
                    
                    logger.info(f"Step {step_run_entity.step_id} {'approved' if decision else 'rejected'} by {user_id}")
                    
                    # If rejected, we may want to stop the workflow immediately
                    if not decision:
                        # Mark workflow as failed immediately on rejection
                        update_stmt = update(WorkflowRunEntity).where(
                            WorkflowRunEntity.id == step_run_entity.workflow_run_id
                        ).values(
                            status="FAILED",
                            completed_at=datetime.utcnow(),
                            error_message=f"Rejected at {step_run_entity.step_name} step"
                        )
                        await self.session.execute(update_stmt)
                        await self.session.flush()
                        
                        # Also mark any pending steps as skipped
                        update_stmt = update(StepRunEntity).where(
                            StepRunEntity.workflow_run_id == step_run_entity.workflow_run_id,
                            StepRunEntity.status.in_(["PENDING", "PENDING_APPROVAL"])
                        ).values(
                            status="SKIPPED",
                            error_message="Workflow stopped due to rejection"
                        )
                        await self.session.execute(update_stmt)
                        await self.session.flush()
                    
                    # If this was an approval in a CapEx proposal, update the proposal status
                    if step_run_entity.workflow_run_id:
                        # Check if all approvals are complete
                        stmt = select(StepRunEntity).where(
                            StepRunEntity.workflow_run_id == step_run_entity.workflow_run_id,
                            StepRunEntity.step_type == "approval"
                        )
                        result = await self.session.execute(stmt)
                        all_approval_steps = result.scalars().all()
                        
                        all_approved = all(
                            s.status == "APPROVED" for s in all_approval_steps
                        )
                        any_rejected = any(
                            s.status == "REJECTED" for s in all_approval_steps
                        )
                        
                        if all_approved or any_rejected:
                            # Update workflow run status
                            update_stmt = update(WorkflowRunEntity).where(
                                WorkflowRunEntity.id == step_run_entity.workflow_run_id
                            ).values(
                                status="COMPLETED" if all_approved else "FAILED",
                                completed_at=datetime.utcnow() if all_approved or any_rejected else None
                            )
                            await self.session.execute(update_stmt)
                            await self.session.flush()
                            
                            # Update CapEx proposal status if this is a CapEx workflow
                            # Get the workflow run to check if it's linked to a proposal
                            stmt = select(WorkflowRunEntity).where(
                                WorkflowRunEntity.id == step_run_entity.workflow_run_id
                            )
                            result = await self.session.execute(stmt)
                            workflow_run = result.scalar_one_or_none()
                            
                            if workflow_run and workflow_run.target_type == "CapExProposal":
                                from core_platform.entities.finance import CapExProposal, ProposalStatus
                                
                                # Build rejection reason if rejected
                                rejection_reason = None
                                if any_rejected:
                                    # Find which step was rejected
                                    rejected_step = next((s for s in all_approval_steps if s.status == "REJECTED"), None)
                                    if rejected_step:
                                        rejection_details = rejected_step.outputs or {}
                                        rejection_reason = f"Rejected at {rejected_step.step_name} step"
                                        if rejection_details.get('comment'):
                                            rejection_reason += f": {rejection_details['comment']}"
                                
                                # Update the proposal status
                                update_stmt = update(CapExProposal).where(
                                    CapExProposal.id == workflow_run.target_id
                                ).values(
                                    status=ProposalStatus.APPROVED if all_approved else ProposalStatus.REJECTED,
                                    approved_by=UUID(user_id) if all_approved else None,
                                    approved_at=datetime.utcnow() if all_approved else None,
                                    rejection_reason=rejection_reason,
                                    updated_by=UUID(user_id),
                                    updated_at=datetime.utcnow()
                                )
                                await self.session.execute(update_stmt)
                                await self.session.flush()
                                
                                logger.info(f"Updated CapEx proposal {workflow_run.target_id} status to {'APPROVED' if all_approved else 'REJECTED'}")
                    
                    return {
                        "success": True,
                        "step_id": str(step_run_entity.id),
                        "step_name": step_run_entity.step_name,
                        "decision": decision,
                        "message": f"Step '{step_run_entity.step_name}' {'approved' if decision else 'rejected'} successfully",
                        "decided_by": user_id,
                        "comment": comment
                    }
                else:
                    return {
                        "success": False,
                        "step_id": step_id,
                        "message": "Step not found or not pending approval",
                        "error": "Invalid step ID or step is not awaiting approval"
                    }
            
            # Fall back to in-memory tracking (keeping for compatibility)
            approval_request = None
            
            if approval_request:
                # This path won't execute since approval_request is None
                run_id = approval_request.workflow_run_id
                step_id_actual = approval_request.step_id
                
                if run_id in self._step_runs and step_id_actual in self._step_runs[run_id]:
                    step_run = self._step_runs[run_id][step_id_actual]
                    step_run.status = "approved" if decision else "rejected"
                    step_run.completed_at = datetime.now(timezone.utc)
                    step_run.outputs = {
                        "approved": decision,
                        "approved_by": user_id,
                        "comment": comment,
                        "approved_at": datetime.now(timezone.utc).isoformat()
                    }
                    
                    # Log the result
                    log_step_result({
                        "step_id": step_id_actual,
                        "status": step_run.status,
                        "outputs": step_run.outputs
                    })
                    
                    # Resume workflow if using Temporal
                    if run_id in self._temporal_handles:
                        # Signal Temporal workflow to continue
                        handle = self._temporal_handles[run_id]
                        await handle.signal(
                            "approval_decision",
                            {
                                "step_id": step_id_actual,
                                "approved": decision,
                                "user_id": user_id
                            }
                        )
                
                # Send notification
                await self._send_notification(
                    channel="in-app",
                    recipient=approval_request.context.get("user_id", "system"),
                    subject=f"Step {'Approved' if decision else 'Rejected'}",
                    message=f"Step {step_id_actual} has been {'approved' if decision else 'rejected'} by {user_id}",
                    metadata={
                        "run_id": run_id,
                        "step_id": step_id_actual,
                        "decision": decision
                    }
                )
                
                return {
                    "success": True,
                    "step_id": step_id_actual,
                    "decision": decision,
                    "message": f"Step {'approved' if decision else 'rejected'} successfully",
                    "decided_by": user_id,
                    "comment": comment
                }
            else:
                return {
                    "success": False,
                    "step_id": step_id,
                    "message": "Failed to update approval decision",
                    "error": "Approval may have already been decided"
                }
            
            # If not an approval request, try to find step directly
            for run_id, steps in self._step_runs.items():
                if step_id in steps:
                    step_run = steps[step_id]
                    if step_run.status == "pending_approval":
                        step_run.status = "approved" if decision else "rejected"
                        step_run.completed_at = datetime.now(timezone.utc)
                        step_run.outputs = {
                            "approved": decision,
                            "approved_by": user_id,
                            "comment": comment
                        }
                        
                        return {
                            "success": True,
                            "step_id": step_id,
                            "decision": decision,
                            "message": f"Step {'approved' if decision else 'rejected'} successfully"
                        }
            
            return {
                "success": False,
                "step_id": step_id,
                "message": "Step not found or not pending approval",
                "error": "Invalid step ID or step is not awaiting approval"
            }
            
        except Exception as e:
            logger.error(f"Failed to process approval: {e}", exc_info=True)
            return {
                "success": False,
                "step_id": step_id,
                "error": str(e),
                "message": f"Failed to process approval: {e}"
            }
    
    async def get_workflow_status(
        self,
        run_id: str
    ) -> Dict[str, Any]:
        """
        Get the current status of a workflow run.
        
        Args:
            run_id: Workflow run identifier
        
        Returns:
            Dictionary containing:
                - run_id: Workflow run ID
                - status: Current workflow status
                - started_at: When the workflow started
                - completed_at: When completed (if applicable)
                - current_step: Currently executing step
                - steps: Status of all steps
                - context: Workflow context
        """
        try:
            # First try to load from database if session is available
            if self.session:
                from sqlalchemy import select
                
                # Get workflow run from database
                stmt = select(WorkflowRunEntity).where(WorkflowRunEntity.id == UUID(run_id))
                result = await self.session.execute(stmt)
                workflow_run_entity = result.scalar_one_or_none()
                
                if workflow_run_entity:
                    # Get step runs from database
                    stmt = select(StepRunEntity).where(
                        StepRunEntity.workflow_run_id == UUID(run_id)
                    ).order_by(StepRunEntity.created_at)  # Order by creation time instead
                    result = await self.session.execute(stmt)
                    step_run_entities = result.scalars().all()
                    
                    # Build response from database data
                    steps_detail = []
                    current_step = None
                    pending_approvals = []
                    failed_steps = []
                    completed_count = 0
                    
                    for step_entity in step_run_entities:
                        step_dict = {
                            "step_id": step_entity.step_id,  # Use step_id directly
                            "name": step_entity.step_name,
                            "status": step_entity.status.lower(),
                            "started_at": step_entity.start_time.isoformat() if step_entity.start_time else None,
                            "completed_at": step_entity.end_time.isoformat() if step_entity.end_time else None,
                            "outputs": step_entity.outputs
                        }
                        steps_detail.append(step_dict)
                        
                        # Track current step
                        if step_entity.status in ["RUNNING", "PENDING_APPROVAL"]:
                            current_step = step_entity.step_id
                            if step_entity.status == "PENDING_APPROVAL":
                                pending_approvals.append({
                                    "step_id": str(step_entity.id),
                                    "step_name": step_entity.step_name,
                                    "type": step_entity.step_type
                                })
                        elif step_entity.status in ["COMPLETED", "APPROVED"]:
                            completed_count += 1
                        elif step_entity.status in ["FAILED", "REJECTED"]:
                            failed_steps.append(step_entity.step_id)
                    
                    total_steps = len(step_run_entities)
                    progress_percentage = (completed_count / total_steps * 100) if total_steps > 0 else 0
                    
                    return {
                        "run_id": run_id,
                        "status": workflow_run_entity.status.lower(),
                        "workflow_name": workflow_run_entity.definition_snapshot.get("name", "Unknown"),
                        "started_at": workflow_run_entity.started_at.isoformat() if workflow_run_entity.started_at else None,
                        "completed_at": workflow_run_entity.completed_at.isoformat() if workflow_run_entity.completed_at else None,
                        "current_step": current_step,
                        "progress": {
                            "completed": completed_count,
                            "total": total_steps,
                            "percentage": round(progress_percentage, 2)
                        },
                        "steps": steps_detail,
                        "pending_approvals": pending_approvals,
                        "failed_steps": failed_steps,
                        "context": workflow_run_entity.context if workflow_run_entity.context else {},
                        "metadata": workflow_run_entity.metadata if isinstance(workflow_run_entity.metadata, dict) else {},
                        "message": self._get_status_message(workflow_run_entity.status.lower(), current_step)
                    }
            
            # Fall back to in-memory check
            if run_id not in self._active_runs:
                return {
                    "run_id": run_id,
                    "status": "not_found",
                    "message": f"Workflow run {run_id} not found",
                    "error": "Invalid run ID"
                }
            
            workflow_run = self._active_runs[run_id]
            step_runs = self._step_runs.get(run_id, {})
            
            # Determine current step
            current_step = None
            pending_approvals = []
            completed_steps = []
            failed_steps = []
            
            for step_id, step_run in step_runs.items():
                if step_run.status in ["running", "pending_approval"]:
                    current_step = step_id
                    if step_run.status == "pending_approval":
                        # Get approval details
                        approval_info = await self._get_approval_info(run_id, step_id)
                        if approval_info:
                            pending_approvals.append(approval_info)
                elif step_run.status in ["completed", "approved"]:
                    completed_steps.append(step_id)
                elif step_run.status in ["failed", "rejected"]:
                    failed_steps.append(step_id)
            
            # Calculate progress
            total_steps = len(step_runs)
            completed_count = len(completed_steps)
            progress_percentage = (completed_count / total_steps * 100) if total_steps > 0 else 0
            
            # Build step details
            steps_detail = []
            for step_id, step_run in step_runs.items():
                steps_detail.append({
                    "step_id": step_id,
                    "name": step_run.name,
                    "status": step_run.status,
                    "started_at": step_run.started_at.isoformat() if step_run.started_at else None,
                    "completed_at": step_run.completed_at.isoformat() if step_run.completed_at else None,
                    "outputs": step_run.outputs
                })
            
            # Check if workflow is complete
            if failed_steps:
                workflow_run.status = "failed"
                workflow_run.completed_at = datetime.now(timezone.utc)
            elif completed_count == total_steps:
                workflow_run.status = "completed"
                workflow_run.completed_at = datetime.now(timezone.utc)
                # Create monitor for completion logging
                monitor = WorkflowMonitor(workflow_run.workflow_name, run_id)
                await monitor.trace_workflow_end(
                    workflow_id=run_id,
                    status="success"
                )
            
            return {
                "run_id": run_id,
                "status": workflow_run.status,
                "workflow_name": workflow_run.workflow_name,
                "started_at": workflow_run.started_at.isoformat(),
                "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                "current_step": current_step,
                "progress": {
                    "completed": completed_count,
                    "total": total_steps,
                    "percentage": round(progress_percentage, 2)
                },
                "steps": steps_detail,
                "pending_approvals": pending_approvals,
                "failed_steps": failed_steps,
                "context": workflow_run.context,
                "metadata": workflow_run.metadata,
                "message": self._get_status_message(workflow_run.status, current_step)
            }
            
        except Exception as e:
            logger.error(f"Failed to get workflow status: {e}", exc_info=True)
            return {
                "run_id": run_id,
                "status": "error",
                "error": str(e),
                "message": f"Failed to retrieve workflow status: {e}"
            }
    
    # ========================================================================
    # Helper Methods
    # ========================================================================
    
    def _create_workflow_definition(self, workflow_input: Dict[str, Any]) -> WorkflowDefinition:
        """Create workflow definition from dynamic input."""
        # Extract required fields
        name = workflow_input.get("name", "Dynamic Workflow")
        description = workflow_input.get("description", "Dynamically created workflow")
        version = workflow_input.get("version", "1.0.0")
        steps = workflow_input.get("steps", [])
        groups = workflow_input.get("step_groups", [])  # Use step_groups consistently
        metadata = workflow_input.get("metadata", {})
        
        # Convert steps to Step objects if needed
        step_objects = []
        for step_data in steps:
            if isinstance(step_data, dict):
                # Map common step types to valid StepType enum values
                step_type = step_data.get("type", "validation")
                if step_type == "task":
                    step_type = "validation"  # Default mapping for generic tasks
                elif step_type not in ["approval", "validation", "notification", "computation", "decision", "data_fetch", "integration", "human_task", "ai_task"]:
                    step_type = "validation"  # Fallback to validation
                
                step = Step(
                    id=step_data.get("id", str(uuid4())),
                    name=step_data.get("name", "Step"),
                    type=step_type,
                    agent_type=step_data.get("uses", "validation"),  # uses -> agent_type
                    inputs=step_data.get("inputs", {}),
                    metadata=step_data.get("metadata", {})
                )
                step_objects.append(step)
            else:
                step_objects.append(step_data)
        
        # Convert groups to StepGroup objects if needed
        step_groups = []
        for group_data in groups:
            if isinstance(group_data, dict):
                # Convert execution_type string to enum
                execution_type = group_data.get("execution_type", "sequential")
                if execution_type == "sequential":
                    execution_type = ExecutionType.SEQUENTIAL
                elif execution_type == "parallel":
                    execution_type = ExecutionType.PARALLEL
                
                # Convert steps in the group to Step objects
                group_steps = []
                for step_data in group_data.get("steps", []):
                    if isinstance(step_data, dict):
                        step = Step(
                            id=step_data.get("id", str(uuid4())),
                            name=step_data.get("name", "Step"),
                            type=step_data.get("type", "validation"),
                            agent_type=step_data.get("agent_type", "system"),
                            inputs=step_data.get("inputs", {}),
                            metadata=step_data.get("metadata", {})
                        )
                        group_steps.append(step)
                    else:
                        group_steps.append(step_data)
                
                group = StepGroup(
                    id=group_data.get("id", str(uuid4())),
                    name=group_data.get("name", "Group"),
                    steps=group_steps,
                    execution_type=execution_type,
                    stop_on_failure=group_data.get("stop_on_failure", True)
                )
                step_groups.append(group)
            else:
                step_groups.append(group_data)
        
        return WorkflowDefinition(
            name=name,
            description=description,
            version=version,
            steps=step_objects,  # Direct steps for simple workflows
            step_groups=step_groups,  # Groups for complex workflows  
            metadata=metadata
        )
    
    def _create_step_runs(self, workflow_def: WorkflowDefinition, run_id: str) -> List[StepRun]:
        """Create step run objects for all workflow steps."""
        step_runs = []
        # Use get_all_steps() to get both direct steps and steps from groups
        for step in workflow_def.get_all_steps():
            step_run = StepRun(
                step_id=step.id,
                name=step.name,
                started_at=None,
                status="pending",
                inputs=step.inputs
            )
            step_runs.append(step_run)
        return step_runs
    
    async def _launch_temporal_workflow(
        self,
        run_id: str,
        workflow_def: WorkflowDefinition,
        context: Dict[str, Any]
    ) -> str:
        """Launch workflow using Temporal."""
        workflow_input = {
            "workflow_run_id": run_id,
            "workflow_definition": workflow_def.to_dict(),
            "context": context
        }
        
        handle = await self.temporal_client.start_workflow(
            ConductorWorkflow.run,
            workflow_input,
            id=f"workflow-{run_id}",
            task_queue="flow-workflows"
        )
        
        # Store handle for later use
        self._temporal_handles[run_id] = handle
        
        return handle.id
    
    async def _execute_local_workflow(
        self,
        run_id: str,
        workflow_def: WorkflowDefinition,
        context: Dict[str, Any]
    ):
        """Execute workflow locally (MVP fallback when Temporal not available)."""
        try:
            workflow_run = self._active_runs[run_id]
            step_runs = self._step_runs[run_id]
            
            # Execute all steps sequentially
            for step in workflow_def.get_all_steps():
                step_run = step_runs[step.id]
                step_run.started_at = datetime.now(timezone.utc)
                step_run.status = "running"
                
                # Check if this is an approval step
                if step.type == "approval":
                    step_run.status = "pending_approval"
                    # Approval will be handled externally
                    logger.info(f"Step {step.id} requires approval")
                    
                    # Wait for approval (simplified - in production use proper async waiting)
                    max_wait = 60  # seconds
                    for _ in range(max_wait):
                        await asyncio.sleep(1)
                        if step_run.status != "pending_approval":
                            break
                    
                    if step_run.status == "rejected":
                        workflow_run.status = "failed"
                        break
                else:
                    # Simulate step execution
                    await asyncio.sleep(1)  # Simulate work
                    step_run.status = "completed"
                    step_run.completed_at = datetime.now(timezone.utc)
                    step_run.outputs = {"result": "success"}
            
            # Mark workflow as completed
            if workflow_run.status != "failed":
                workflow_run.status = "completed"
                workflow_run.completed_at = datetime.now(timezone.utc)
            
        except Exception as e:
            logger.error(f"Local workflow execution failed: {e}", exc_info=True)
            workflow_run = self._active_runs.get(run_id)
            if workflow_run:
                workflow_run.status = "failed"
                workflow_run.error = str(e)
    
    async def _get_approval_info(self, run_id: str, step_id: str) -> Optional[Dict[str, Any]]:
        """Get approval information for a step."""
        # Check approval state manager
        # TODO: Refactor to get approvals from workflow steps
        approvals = []  # await approval_state_manager.get_workflow_approvals(run_id)
        for approval in approvals:
            if approval.step_id == step_id:
                return {
                    "approval_request_id": approval.request_id,
                    "approver": approval.approver,
                    "amount": approval.amount,
                    "currency": approval.currency,
                    "timeout_at": approval.timeout_at.isoformat(),
                    "status": approval.status.value
                }
        return None
    
    async def _send_notification(
        self,
        channel: str,
        recipient: str,
        subject: str,
        message: str,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """Send notification through specified channel."""
        try:
            # For MVP, just log the notification
            logger.info(
                f"Notification sent",
                extra={
                    "channel": channel,
                    "recipient": recipient,
                    "subject": subject,
                    "message": message,
                    "metadata": metadata
                }
            )
            
            # In production, integrate with notification service
            # await notification_service.send(...)
            
        except Exception as e:
            logger.error(f"Failed to send notification: {e}")
    
    def _get_status_message(self, status: str, current_step: Optional[str]) -> str:
        """Generate human-readable status message."""
        if status == "pending":
            return "Workflow is pending execution"
        elif status == "running":
            if current_step:
                return f"Workflow is running - currently at step: {current_step}"
            return "Workflow is running"
        elif status == "paused":
            return "Workflow is paused awaiting approval"
        elif status == "completed":
            return "Workflow completed successfully"
        elif status == "failed":
            return "Workflow failed during execution"
        elif status == "cancelled":
            return "Workflow was cancelled"
        else:
            return f"Workflow status: {status}"


# ============================================================================
# Global Service Instance
# ============================================================================

_workflow_service: Optional[WorkflowService] = None


async def get_workflow_service() -> WorkflowService:
    """Get or create the global workflow service instance."""
    global _workflow_service
    if _workflow_service is None:
        _workflow_service = WorkflowService()
        await _workflow_service.initialize()
    return _workflow_service


# ============================================================================
# Convenience Functions
# ============================================================================

async def start_workflow(
    workflow_input: Dict[str, Any],
    context: Dict[str, Any]
) -> Dict[str, Any]:
    """Convenience function to start a workflow."""
    service = await get_workflow_service()
    return await service.start_workflow_run(workflow_input, context)


async def approve_workflow_step(
    step_id: str,
    user_id: str,
    decision: bool = True,
    comment: Optional[str] = None
) -> Dict[str, Any]:
    """Convenience function to approve a workflow step."""
    service = await get_workflow_service()
    return await service.approve_step(step_id, user_id, decision, comment)


async def get_workflow_run_status(run_id: str) -> Dict[str, Any]:
    """Convenience function to get workflow status."""
    service = await get_workflow_service()
    return await service.get_workflow_status(run_id)
