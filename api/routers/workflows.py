# api/routers/workflows.py
"""
API routes for workflow management and step decisions.
"""

import logging
from typing import Optional, List
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from api.schemas.capex_schemas import (
    StepDecisionRequest,
    WorkflowRunResponse,
    StepInfo,
    ProposalSummary
)
from api_gateway.dependencies import get_current_user, CurrentUser
from core_platform.database import get_async_session
from core_platform.entities.capex_proposal import ProposalStatus
from core_platform.entities.core.workflow_types import StepRunStatus, WorkflowRunStatus
from core_platform.repositories.capex_repository import CapexRepository
from core_platform.repositories.workflow_repository import WorkflowRepository
from flow.temporal.client_worker.client import get_temporal_client

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


@router.post("/steps/{step_run_id}/decision")
async def make_step_decision(
    step_run_id: UUID,
    request: StepDecisionRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    temporal_client: Optional[TemporalClient] = Depends(get_temporal_client)
) -> WorkflowRunResponse:
    """
    Make a decision on a workflow step (approve/reject/hold).
    
    This endpoint:
    1. Validates the user is authorized
    2. Updates the step based on action
    3. Potentially completes the workflow
    4. Signals Temporal to resume
    """
    workflow_repo = WorkflowRepository(session)
    capex_repo = CapexRepository(session)
    
    try:
        # Get the step run
        step_run = await workflow_repo.get_step_by_id(step_run_id)
        if not step_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Step run not found"
            )
        
        # Check authorization (MVP: user email in assigned_to)
        user_email = current_user.email or str(current_user.id)
        if user_email not in step_run.assigned_to:
            # Also check if user is delegated
            if request.delegate_to and request.delegate_to not in step_run.assigned_to:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Not authorized to make decisions on this step"
                )
        
        # Get the workflow run
        workflow_run = await workflow_repo.get_run_with_steps(step_run.workflow_run_id)
        if not workflow_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workflow run not found"
            )
        
        # Handle the decision
        if request.action == "approve":
            # Add approval
            await workflow_repo.append_approval(step_run_id, user_email)
            
            # Check if minimum approvals reached
            step_def = _get_step_definition(workflow_run.definition_snapshot, step_run.step_id)
            min_approvals = step_def.get('inputs', {}).get('min_approvals', 1)
            
            if len(step_run.approvals_received) >= min_approvals:
                # Mark step as completed
                await workflow_repo.mark_step_completed(
                    run_id=workflow_run.id,
                    step_id=step_run.step_id,
                    status="approved",
                    outputs={
                        "approved": True,
                        "approvers": step_run.approvals_received,
                        "comment": request.comment
                    },
                    completed_at=datetime.utcnow()
                )
                
                # Check if this completes the workflow
                if await _check_workflow_complete(workflow_run, workflow_repo):
                    await _complete_workflow(workflow_run, workflow_repo, capex_repo, "approved")
            
        elif request.action == "reject":
            # Mark step as rejected
            await workflow_repo.mark_step_completed(
                run_id=workflow_run.id,
                step_id=step_run.step_id,
                status="rejected",
                outputs={
                    "approved": False,
                    "rejected_by": user_email,
                    "reason": request.comment
                },
                completed_at=datetime.utcnow()
            )
            
            # Workflow is rejected
            await _complete_workflow(workflow_run, workflow_repo, capex_repo, "rejected", request.comment)
        
        elif request.action == "hold":
            # Put on hold
            step_run.meta_data = step_run.meta_data or {}
            step_run.meta_data["on_hold"] = True
            step_run.meta_data["hold_reason"] = request.comment
            step_run.meta_data["held_by"] = user_email
            await session.flush()
        
        elif request.action == "request_info":
            # Request more information
            step_run.meta_data = step_run.meta_data or {}
            step_run.meta_data["info_requested"] = True
            step_run.meta_data["info_request"] = request.comment
            step_run.meta_data["requested_by"] = user_email
            await session.flush()
        
        # Signal Temporal to check step resolution
        if temporal_client and request.action in ["approve", "reject"]:
            try:
                workflow_handle = temporal_client.get_workflow_handle(
                    workflow_id=f"capex-{workflow_run.target_entity_id}"
                )
                await workflow_handle.signal("step_decision", {
                    "step_id": step_run.step_id,
                    "action": request.action,
                    "user": user_email
                })
            except Exception as e:
                logger.warning(f"Failed to signal Temporal: {e}")
        
        await session.commit()
        
        # Return updated workflow run
        return await _build_workflow_response(workflow_run, capex_repo)
        
    except HTTPException:
        raise
    except Exception as e:
        await session.rollback()
        logger.error(f"Error processing step decision: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/{workflow_run_id}", response_model=WorkflowRunResponse)
async def get_workflow_run(
    workflow_run_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> WorkflowRunResponse:
    """
    Get workflow run status and details.
    """
    workflow_repo = WorkflowRepository(session)
    capex_repo = CapexRepository(session)
    
    # Get workflow run with steps
    workflow_run = await workflow_repo.get_run_with_steps(workflow_run_id)
    if not workflow_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow run not found"
        )
    
    return await _build_workflow_response(workflow_run, capex_repo)


# Helper functions

def _get_step_definition(definition_snapshot: dict, step_id: str) -> dict:
    """Extract step definition from snapshot."""
    for group in definition_snapshot.get('step_groups', []):
        for step in group.get('steps', []):
            if step['id'] == step_id:
                return step
    
    for step in definition_snapshot.get('steps', []):
        if step['id'] == step_id:
            return step
    
    return {}


async def _check_workflow_complete(workflow_run, workflow_repo) -> bool:
    """Check if all required steps are complete."""
    # For MVP, check if all steps in first group are complete
    definition = workflow_run.definition_snapshot
    
    if 'step_groups' in definition and definition['step_groups']:
        first_group = definition['step_groups'][0]
        for step_def in first_group.get('steps', []):
            step_run = await workflow_repo.get_step(workflow_run.id, step_def['id'])
            if not step_run or step_run.status not in [
                StepRunStatus.COMPLETED, 
                StepRunStatus.SKIPPED
            ]:
                return False
    
    return True


async def _complete_workflow(
    workflow_run,
    workflow_repo,
    capex_repo,
    status: str,
    reason: Optional[str] = None
):
    """Complete the workflow and update proposal."""
    # Mark workflow complete
    await workflow_repo.mark_run_completed(
        run_id=workflow_run.id,
        status=status,
        outputs={
            "final_status": status,
            "reason": reason
        },
        completed_at=datetime.utcnow()
    )
    
    # Update proposal status
    proposal = await capex_repo.get_by_workflow_run(workflow_run.id)
    if proposal:
        if status == "approved":
            await capex_repo.update_status(
                proposal_id=proposal.id,
                status=ProposalStatus.APPROVED,
                approved_by=UUID(workflow_run.context.get('user_id'))
            )
        elif status == "rejected":
            await capex_repo.update_status(
                proposal_id=proposal.id,
                status=ProposalStatus.REJECTED,
                rejection_reason=reason
            )


async def _build_workflow_response(workflow_run, capex_repo) -> WorkflowRunResponse:
    """Build workflow run response with all details."""
    # Get proposal
    proposal = None
    if workflow_run.target_entity_type == "CapexProposal":
        proposal_entity = await capex_repo.get(UUID(workflow_run.target_entity_id))
        if proposal_entity:
            proposal = ProposalSummary(
                proposal_id=proposal_entity.id,
                title=proposal_entity.title,
                amount=proposal_entity.amount,
                currency=proposal_entity.currency,
                department=proposal_entity.department,
                status=proposal_entity.status.value,
                requested_by=proposal_entity.requested_by,
                created_at=proposal_entity.created_at
            )
    
    # Build step info
    steps = []
    for step_run in workflow_run.step_runs:
        # Get step definition for name
        step_def = _get_step_definition(workflow_run.definition_snapshot, step_run.step_id)
        
        steps.append(StepInfo(
            step_run_id=step_run.id,
            step_id=step_run.step_id,
            name=step_def.get('name', step_run.step_id),
            status=step_run.status.value,
            assigned_to=step_run.assigned_to,
            approvals_received=step_run.approvals_received,
            started_at=step_run.started_at,
            completed_at=step_run.completed_at,
            outputs=step_run.output,
            error_message=step_run.error_message
        ))
    
    return WorkflowRunResponse(
        workflow_run_id=workflow_run.id,
        status=workflow_run.status.value,
        target_entity_type=workflow_run.target_entity_type,
        target_entity_id=workflow_run.target_entity_id,
        started_at=workflow_run.started_at,
        completed_at=workflow_run.completed_at,
        steps=steps,
        proposal=proposal,
        context=workflow_run.context
    )