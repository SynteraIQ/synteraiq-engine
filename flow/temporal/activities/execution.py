"""
Step execution activities.

Type-safe activities for executing workflow steps using the agent registry.
"""
from typing import Dict, Any, Optional
import logging
from datetime import datetime
from uuid import UUID

from temporalio import activity

from flow.temporal.models import StepExecutionInput, StepExecutionResult, AgentExecutionInput, AgentExecutionResult

logger = logging.getLogger(__name__)


@activity.defn(name="execute_step_activity")
async def execute_step_activity(input: StepExecutionInput) -> Dict[str, Any]:
    """
    Execute a workflow step using the agent registry.
    
    This is the core activity that:
    1. Resolves the agent from the registry based on step.agent_type
    2. Calls agent.execute() with type-safe inputs
    3. Returns the execution result
    
    Args:
        input: Type-safe step execution input
        
    Returns:
        StepExecutionResult as dictionary
    """
    start_time = datetime.utcnow()
    step = input.step
    step_id = step.id
    step_name = step.name
    agent_type = step.agent_type
    
    logger.info(
        f"Executing step '{step_name}' (ID: {step_id}) using agent '{agent_type}'",
        extra={
            "step_id": step_id,
            "step_name": step_name,
            "agent_type": agent_type,
            "workflow_run_id": str(input.workflow_run_id)
        }
    )
    
    try:
        # Import agent registry (lazy to avoid circular deps)
        from flow.agents import agent_registry
        
        # Resolve agent from registry
        try:
            agent = await agent_registry.resolve(
                agent_type=agent_type,
                workspace_id=input.workspace_id
            )
        except Exception as e:
            logger.error(
                f"Failed to resolve agent '{agent_type}': {e}",
                extra={"step_id": step_id, "agent_type": agent_type},
                exc_info=True
            )
            duration_ms = int((datetime.utcnow() - start_time).total_seconds() * 1000)
            return {
                "step_id": step_id,
                "status": "failed",
                "outputs": {},
                "error": f"Agent '{agent_type}' not found: {str(e)}",
                "duration_ms": duration_ms
            }
        
        # Prepare agent execution input
        agent_input = AgentExecutionInput(
            step_type=step.type,
            agent_type=agent_type,
            step_id=step_id,
            inputs=step.inputs,
            context=input.context,
            entity_type=input.entity_type,
            entity_id=input.entity_id,
            workspace_id=input.workspace_id,
            account_id=input.account_id
        )
        
        # Log detailed input for debugging
        logger.info(f"Agent execution input for step '{step_id}':")
        logger.info(f"  agent_type: {agent_type}")
        logger.info(f"  step.inputs: {step.inputs}")
        logger.info(f"  context: {input.context}")
        logger.info(f"  entity_type: {input.entity_type}")
        logger.info(f"  entity_id: {input.entity_id}")
        logger.info(f"  workspace_id: {input.workspace_id}")
        logger.info(f"  account_id: {input.account_id}")
        
        # Execute agent
        logger.info(f"Calling agent.execute() for step '{step_id}'")
        agent_result: AgentExecutionResult = await agent.execute(agent_input)
        
        # Log the result
        logger.info(f"Agent execution result for step '{step_id}':")
        logger.info(f"  success: {agent_result.success}")
        logger.info(f"  outputs: {agent_result.outputs}")
        logger.info(f"  error: {agent_result.error}")
        
        # Calculate duration
        duration_ms = int((datetime.utcnow() - start_time).total_seconds() * 1000)
        
        # Build result
        result = {
            "step_id": step_id,
            "status": "completed" if agent_result.success else "failed",
            "outputs": agent_result.outputs or {},
            "error": agent_result.error,
            "duration_ms": duration_ms
        }
        
        logger.info(
            f"Step '{step_name}' completed with status '{result['status']}' in {duration_ms}ms",
            extra={
                "step_id": step_id,
                "status": result['status'],
                "duration_ms": duration_ms,
                "has_error": bool(agent_result.error)
            }
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Step '{step_name}' failed with exception: {e}",
            extra={"step_id": step_id, "step_name": step_name},
            exc_info=True
        )
        
        duration_ms = int((datetime.utcnow() - start_time).total_seconds() * 1000)
        
        return {
            "step_id": step_id,
            "status": "failed",
            "outputs": {},
            "error": str(e),
            "duration_ms": duration_ms
        }


@activity.defn(name="validate_step_activity")
async def validate_step_activity(step_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate a step configuration before execution.
    
    Args:
        step_dict: Step configuration
        
    Returns:
        Validation result with errors and warnings
    """
    step_id = step_dict.get("id", "unknown")
    logger.info(f"Validating step '{step_id}'")
    
    errors = []
    warnings = []
    
    # Check required fields
    if not step_dict.get("id"):
        errors.append("Step ID is required")
    
    if not step_dict.get("name"):
        warnings.append("Step name not specified")
    
    if not step_dict.get("agent_type"):
        errors.append("agent_type is required")
    
    # Check agent availability
    agent_type = step_dict.get("agent_type")
    if agent_type:
        try:
            from flow.agents import agent_registry
            
            # Try to resolve the agent
            agent = await agent_registry.resolve(
                agent_type=agent_type,
                workspace_id=None  # Validation doesn't need workspace context
            )
            
            # Validate agent has required properties
            if not hasattr(agent, 'agent_id'):
                errors.append(f"Agent '{agent_type}' missing agent_id property")
            
            if not hasattr(agent, 'execute'):
                errors.append(f"Agent '{agent_type}' missing execute method")
                
        except Exception as e:
            errors.append(f"Agent '{agent_type}' validation failed: {str(e)}")
    
    is_valid = len(errors) == 0
    
    logger.info(
        f"Validation for step '{step_id}': valid={is_valid}, errors={len(errors)}, warnings={len(warnings)}"
    )
    
    return {
        "valid": is_valid,
        "errors": errors,
        "warnings": warnings
    }


@activity.defn(name="get_agent_info_activity")
async def get_agent_info_activity(agent_type: str) -> Dict[str, Any]:
    """
    Get information about an agent from the registry.
    
    Args:
        agent_type: Type of agent to look up
        
    Returns:
        Agent information
    """
    logger.info(f"Getting info for agent type '{agent_type}'")
    
    try:
        from flow.agents import agent_registry
        
        agent = await agent_registry.resolve(agent_type=agent_type)
        
        return {
            "found": True,
            "agent_type": agent_type,
            "agent_id": agent.agent_id,
            "name": agent.name,
            "description": agent.description,
            "agent_class": agent.__class__.__name__,
            "agent_module": agent.__class__.__module__,
            "input_schema": agent.input_schema,
            "output_schema": agent.output_schema
        }
        
    except Exception as e:
        logger.error(f"Error getting agent info for '{agent_type}': {e}")
        return {
            "found": False,
            "agent_type": agent_type,
            "error": str(e)
        }


# Legacy alias for backward compatibility
@activity.defn(name="run_step_activity")
async def run_step_activity(input: StepExecutionInput) -> Dict[str, Any]:
    """
    Legacy alias for execute_step_activity.
    """
    return await execute_step_activity(input)
