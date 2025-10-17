"""
Workflow resumption handler for resuming paused workflows after approval completion.
"""
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import logging
import json

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow.approval_request import ApprovalRequest
from core_platform.entities.workflow.workflow_run import WorkflowRun as WorkflowExecution
from core_platform.constants import APPROVAL_ACTION_APPROVE, APPROVAL_ACTION_REJECT
from flow.core.models import WorkflowDefinition, Step, StepGroup
from flow.core.executor import execute_workflow_with_pause

logger = logging.getLogger(__name__)


async def resume_workflow_with_approvals(
    workflow_id: str,
    completed_approvals: List[ApprovalRequest],
    session: AsyncSession
) -> bool:
    """
    Resume a workflow after approvals are completed.
    
    Args:
        workflow_id: The workflow run ID to resume
        completed_approvals: List of completed approval requests
        session: Database session
        
    Returns:
        True if successfully resumed, False otherwise
    """
    try:
        execution_repo = WorkflowExecutionRepository(session)
        
        # Get workflow execution state
        execution = await execution_repo.get_execution_by_id(workflow_id)
        if not execution:
            logger.error(f"Workflow execution {workflow_id} not found")
            return False
        
        if execution.state != "paused":
            logger.info(f"Workflow {workflow_id} is not paused (state: {execution.state})")
            return True  # Already running or completed
        
        # Check if all pending approvals are completed
        has_pending = False
        for approval_id in execution.pending_approval_ids:
            approval = next((a for a in completed_approvals if str(a.id) == approval_id), None)
            if not approval:
                # Need to check if this approval is still pending
                has_pending = True
                break
            
            if approval.status == ApprovalStatus.PENDING:
                has_pending = True
                break
        
        if has_pending:
            logger.info(f"Workflow {workflow_id} still has pending approvals")
            return False
        
        # All approvals completed, resume workflow
        logger.info(f"All approvals completed for workflow {workflow_id}, resuming execution")
        
        # Update workflow context with approval decisions
        context = execution.context or {}
        for approval in completed_approvals:
            context[f"approval_{approval.step_id}"] = {
                "approved": approval.decision,
                "decided_by": approval.decision_by,
                "decision_at": approval.decision_at.isoformat() if approval.decision_at else None,
                "comment": approval.decision_comment
            }
        
        # Reconstruct workflow definition
        workflow_def = _reconstruct_workflow_definition(execution.workflow_definition)
        
        if not workflow_def:
            logger.error(f"Failed to reconstruct workflow definition for {workflow_id}")
            return False
        
        # Resume workflow execution
        workflow_run, final_context, state = await execute_workflow_with_pause(
            workflow=workflow_def,
            context=context,
            resume_from=workflow_id
        )
        
        # Update execution state based on result
        new_state = "completed" if state.value == "completed" else state.value
        await execution_repo.update_execution_state(
            workflow_run_id=workflow_id,
            state=new_state,
            context=final_context
        )
        
        logger.info(f"Workflow {workflow_id} resumed and reached state: {new_state}")
        return True
        
    except Exception as e:
        logger.error(f"Error resuming workflow {workflow_id}: {str(e)}")
        return False


async def resume_paused_workflow(
    execution: WorkflowExecution,
    session: AsyncSession
) -> bool:
    """
    Resume a paused workflow execution.
    
    Args:
        execution: The workflow execution to resume
        session: Database session
        
    Returns:
        True if successfully resumed, False otherwise
    """
    try:
        if execution.state != "paused":
            logger.info(f"Workflow {execution.id} is not paused (state: {execution.state})")
            return True
        
        logger.info(f"Resuming paused workflow {execution.id}")
        
        # Reconstruct workflow definition
        workflow_def = _reconstruct_workflow_definition(execution.workflow_definition)
        
        if not workflow_def:
            logger.error(f"Failed to reconstruct workflow definition for {execution.id}")
            return False
        
        # Resume workflow execution
        workflow_run, final_context, state = await execute_workflow_with_pause(
            workflow=workflow_def,
            context=execution.context,
            resume_from=execution.id
        )
        
        # Update execution state
        execution_repo = WorkflowExecutionRepository(session)
        new_state = "completed" if state.value == "completed" else state.value
        
        await execution_repo.update_execution_state(
            workflow_run_id=execution.id,
            state=new_state,
            context=final_context
        )
        
        logger.info(f"Workflow {execution.id} resumed and reached state: {new_state}")
        return True
        
    except Exception as e:
        logger.error(f"Error resuming workflow {execution.id}: {str(e)}")
        return False


def _reconstruct_workflow_definition(workflow_dict: Optional[Dict[str, Any]]) -> Optional[WorkflowDefinition]:
    """
    Reconstruct a WorkflowDefinition from stored dictionary.
    
    Args:
        workflow_dict: Dictionary representation of workflow
        
    Returns:
        WorkflowDefinition or None if reconstruction fails
    """
    if not workflow_dict:
        return None
    
    try:
        # Reconstruct steps
        steps = []
        for step_data in workflow_dict.get("steps", []):
            step = Step(
                id=step_data["id"],
                name=step_data.get("name"),
                uses=step_data["uses"],
                type=step_data.get("type", "task"),
                inputs=step_data.get("inputs", {}),
                rules=step_data.get("rules", [])
            )
            steps.append(step)
        
        # Reconstruct step groups
        groups = []
        for group_data in workflow_dict.get("groups", []):
            # Find steps for this group
            group_step_ids = group_data.get("steps", [])
            group_steps = [s for s in steps if s.id in group_step_ids]
            
            group = StepGroup(
                name=group_data["name"],
                steps=group_steps,
                execution_type=group_data.get("execution_type", "sequential"),
                stop_on_failure=group_data.get("stop_on_failure", True)
            )
            groups.append(group)
        
        # Create workflow definition
        workflow = WorkflowDefinition(
            name=workflow_dict.get("name", "Resumed Workflow"),
            steps=steps,
            step_groups=groups
        )
        
        return workflow
        
    except Exception as e:
        logger.error(f"Error reconstructing workflow definition: {str(e)}")
        return None


async def check_and_resume_ready_workflows(session: AsyncSession) -> int:
    """
    Check for workflows ready to resume and resume them.
    
    Args:
        session: Database session
        
    Returns:
        Number of workflows resumed
    """
    execution_repo = WorkflowExecutionRepository(session)
    
    # Get paused executions with completed approvals
    ready_executions = await execution_repo.get_paused_executions_with_completed_approvals()
    
    resumed_count = 0
    for execution in ready_executions:
        success = await resume_paused_workflow(execution, session)
        if success:
            resumed_count += 1
    
    if resumed_count > 0:
        logger.info(f"Resumed {resumed_count} workflows")
    
    return resumed_count