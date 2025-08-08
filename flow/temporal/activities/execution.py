"""
Step execution activities.

Clean, focused activities for executing workflow steps using agents.
"""
from typing import Dict, Any, Optional
import logging
import json
from datetime import datetime

from temporalio import activity

logger = logging.getLogger(__name__)


@activity.defn
async def run_step_activity(
    step_dict: Dict[str, Any],
    context_dict: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Execute a single step using the appropriate agent.
    
    This is the core activity that executes workflow steps by:
    1. Looking up the agent from registry
    2. Calling agent.run() with the step configuration
    3. Wrapping the result in a serialized format
    
    Args:
        step_dict: Step configuration containing:
            - id: Step identifier
            - name: Step name
            - type: Step type (task, approval, notification)
            - uses: Agent type to use from registry
            - inputs: Step-specific inputs
        context_dict: Execution context with workflow data
        
    Returns:
        Serialized StepResult as dictionary:
            - step_id: Step identifier
            - status: success/failed/error
            - outputs: Step outputs
            - error: Error message if failed
            - duration_ms: Execution duration
    """
    start_time = datetime.utcnow()
    step_id = step_dict.get("id", "unknown")
    step_name = step_dict.get("name", step_id)
    agent_type = step_dict.get("uses") or step_dict.get("type", "default")
    
    logger.info(f"[Execution] Starting step '{step_name}' (ID: {step_id}) using agent '{agent_type}'")
    
    try:
        # Import here to avoid circular dependencies
        from flow.core.registry import agent_registry
        from flow.agents.base import StepConfig, ExecutionContext
        
        # Get agent from registry
        agent = agent_registry.get(agent_type)
        
        if not agent:
            logger.error(f"[Execution] No agent found for type '{agent_type}'")
            return {
                "step_id": step_id,
                "status": "error",
                "error": f"Agent type '{agent_type}' not found in registry",
                "outputs": {},
                "duration_ms": 0
            }
        
        # Prepare step configuration
        step_config = StepConfig(
            id=step_id,
            name=step_name,
            type=step_dict.get("type", "task"),
            inputs=step_dict.get("inputs", {})
        )
        
        # Prepare execution context
        exec_context = ExecutionContext(
            workflow_run_id=context_dict.get("workflow_run_id", ""),
            account_id=context_dict.get("account_id", ""),
            user_id=context_dict.get("user_id", ""),
            inputs={**context_dict, **step_dict.get("inputs", {})}
        )
        
        # Execute step using agent
        logger.debug(f"[Execution] Calling agent.execute() for step '{step_id}'")
        result = await agent.execute(step_config, exec_context)
        
        # Calculate duration
        duration_ms = int((datetime.utcnow() - start_time).total_seconds() * 1000)
        
        # Serialize result
        step_result = {
            "step_id": step_id,
            "status": result.status.value if hasattr(result.status, 'value') else str(result.status),
            "outputs": result.outputs if result.outputs else {},
            "error": result.error,
            "duration_ms": duration_ms
        }
        
        logger.info(
            f"[Execution] Step '{step_name}' completed with status '{step_result['status']}' "
            f"in {duration_ms}ms"
        )
        
        return step_result
        
    except ImportError as e:
        logger.error(f"[Execution] Import error: {str(e)}")
        return {
            "step_id": step_id,
            "status": "error",
            "error": f"Import error: {str(e)}",
            "outputs": {},
            "duration_ms": int((datetime.utcnow() - start_time).total_seconds() * 1000)
        }
        
    except Exception as e:
        logger.error(f"[Execution] Step '{step_name}' failed with error: {str(e)}")
        return {
            "step_id": step_id,
            "status": "error",
            "error": str(e),
            "outputs": {},
            "duration_ms": int((datetime.utcnow() - start_time).total_seconds() * 1000)
        }


@activity.defn
async def validate_step_activity(
    step_dict: Dict[str, Any],
    context_dict: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Validate a step before execution.
    
    Quick validation to check if a step can be executed.
    
    Args:
        step_dict: Step configuration
        context_dict: Execution context
        
    Returns:
        Validation result:
            - valid: Boolean indicating if step is valid
            - errors: List of validation errors
            - warnings: List of warnings
    """
    logger.info(f"[Execution] Validating step '{step_dict.get('id', 'unknown')}'")
    
    errors = []
    warnings = []
    
    # Check required fields
    if not step_dict.get("id"):
        errors.append("Step ID is required")
    
    if not step_dict.get("type"):
        warnings.append("Step type not specified, defaulting to 'task'")
    
    # Check for agent availability
    agent_type = step_dict.get("uses") or step_dict.get("type", "default")
    
    try:
        from flow.core.registry import agent_registry
        
        if not agent_registry.get(agent_type):
            errors.append(f"Agent type '{agent_type}' not found in registry")
    except:
        warnings.append("Could not verify agent availability")
    
    # Check required inputs
    required_inputs = step_dict.get("required_inputs", [])
    for input_key in required_inputs:
        if input_key not in context_dict and input_key not in step_dict.get("inputs", {}):
            errors.append(f"Required input '{input_key}' not found")
    
    is_valid = len(errors) == 0
    
    logger.info(
        f"[Execution] Validation result for step '{step_dict.get('id')}': "
        f"valid={is_valid}, errors={len(errors)}, warnings={len(warnings)}"
    )
    
    return {
        "valid": is_valid,
        "errors": errors,
        "warnings": warnings
    }


@activity.defn
async def get_agent_info_activity(agent_type: str) -> Dict[str, Any]:
    """
    Get information about an agent from the registry.
    
    Args:
        agent_type: Type of agent to look up
        
    Returns:
        Agent information or error
    """
    logger.info(f"[Execution] Getting info for agent type '{agent_type}'")
    
    try:
        from flow.core.registry import agent_registry
        
        agent = agent_registry.get(agent_type)
        
        if not agent:
            return {
                "found": False,
                "error": f"Agent type '{agent_type}' not found"
            }
        
        return {
            "found": True,
            "agent_type": agent_type,
            "agent_class": agent.__class__.__name__,
            "agent_module": agent.__class__.__module__
        }
        
    except Exception as e:
        logger.error(f"[Execution] Error getting agent info: {str(e)}")
        return {
            "found": False,
            "error": str(e)
        }