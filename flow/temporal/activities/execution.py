"""
Step execution activities.

Clean, focused activities for executing workflow steps using agents.
"""
from typing import Dict, Any, Optional
import logging
import json
from datetime import datetime
from uuid import UUID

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
    2. Calling agent.execute() with the step configuration
    3. Creating approval requests for PENDING steps
    4. Wrapping the result in a serialized format
    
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
            - status: success/failed/error/pending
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
        from flow.agents import AgentRegistry, get_agent
        from flow.agents.base import StepConfig, ExecutionContext, StepStatus
        
        # Get agent from registry
        try:
            agent = get_agent(agent_type)
        except ValueError as e:
            logger.error(f"[Execution] No agent found for type '{agent_type}': {e}")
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
        
        # Handle PENDING status (create approval request)
        if result.status == StepStatus.PENDING:
            logger.info(f"[Execution] Step '{step_id}' returned PENDING, creating approval request")
            
            # Get approval request data from outputs
            approval_data = result.outputs.get("approval_request_data", {})
            
            if approval_data:
                # Create approval request in database
                try:
                    from core_platform.db.async_session import AsyncSessionLocal
                    from core_platform.repositories.workflow import ApprovalRequestRepository
                    from datetime import datetime as dt
                    
                    async with AsyncSessionLocal() as session:
                        approval_repo = ApprovalRequestRepository(session)
                        
                        # Parse timeout_at if string
                        timeout_at = approval_data.get("timeout_at")
                        if timeout_at and isinstance(timeout_at, str):
                            timeout_at = dt.fromisoformat(timeout_at)
                        
                        # Parse entity_id if stringz
                        entity_id = approval_data.get("entity_id")
                        if entity_id and isinstance(entity_id, str):
                            try:
                                entity_id = UUID(entity_id)
                            except:
                                entity_id = None
                        
                        approval_request = await approval_repo.create_approval_request(
                            workflow_run_id=UUID(approval_data["workflow_run_id"]),
                            step_id=approval_data["step_id"],
                            title=approval_data["title"],
                            assigned_to=approval_data["assigned_to"],
                            account_id=approval_data["account_id"],
                            workspace_id=approval_data["workspace_id"],
                            description=approval_data.get("description"),
                            priority=approval_data.get("priority", "normal"),
                            timeout_at=timeout_at,
                            entity_type=approval_data.get("entity_type"),
                            entity_id=entity_id,
                            metadata=approval_data.get("metadata", {})
                        )
                        
                        await session.commit()
                        
                        logger.info(
                            f"[Execution] Created approval request {approval_request.id} for step '{step_id}'"
                        )
                        
                        # Add approval request ID to outputs
                        result.outputs["approval_request_id"] = str(approval_request.id)
                        
                except Exception as e:
                    logger.error(f"[Execution] Failed to create approval request: {e}", exc_info=True)
                    # Don't fail the step, just log the error
                    result.outputs["approval_creation_error"] = str(e)
        
        # Calculate duration
        duration_ms = int((datetime.utcnow() - start_time).total_seconds() * 1000)
        
        # Sanitize outputs to ensure JSON serialization
        def sanitize_for_json(obj):
            """Recursively sanitize object for JSON serialization."""
            if obj is None:
                return None
            elif isinstance(obj, (str, int, float, bool)):
                return obj
            elif isinstance(obj, (list, tuple)):
                return [sanitize_for_json(item) for item in obj]
            elif isinstance(obj, dict):
                return {str(k): sanitize_for_json(v) for k, v in obj.items()}
            elif hasattr(obj, '__dict__'):
                # Convert objects to dict, excluding methods
                return {
                    k: sanitize_for_json(v) 
                    for k, v in obj.__dict__.items() 
                    if not callable(v)
                }
            else:
                # Convert everything else to string
                return str(obj)
        
        # Serialize result with sanitization
        step_result = {
            "step_id": step_id,
            "status": result.status.value if hasattr(result.status, 'value') else str(result.status),
            "outputs": sanitize_for_json(result.outputs) if result.outputs else {},
            "error": str(result.error) if result.error else None,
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
        from flow.agents import AgentRegistry
        
        if not AgentRegistry.is_registered(agent_type):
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
        from flow.agents import AgentRegistry, get_agent
        
        if not AgentRegistry.is_registered(agent_type):
            return {
                "found": False,
                "error": f"Agent type '{agent_type}' not found"
            }
        
        agent = get_agent(agent_type)
        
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


# Alias for backward compatibility - StepWorkflow calls "execute_step_activity"
@activity.defn(name="execute_step_activity")
async def execute_step_activity(
    step_dict: Dict[str, Any],
    context_dict: Dict[str, Any],
    options: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Alias for run_step_activity to support different calling conventions.
    
    This allows workflows to call either "run_step_activity" or "execute_step_activity".
    The actual implementation is in run_step_activity().
    """
    return await run_step_activity(step_dict, context_dict)