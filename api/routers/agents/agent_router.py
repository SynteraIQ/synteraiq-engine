"""
Agent Router - Unified endpoints for agent operations
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from api.core.middleware.auth import get_current_user
from api.db.database import get_db
from api.entities.core import User
from api.services.agents import AgentOrchestrationService, AgentExecutionService
from agents import AgentType

import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/agents", tags=["Agents"])

# Service instances
orchestration_service = AgentOrchestrationService()
execution_service = AgentExecutionService()


@router.on_event("startup")
async def startup_event():
    """Initialize agent system on startup"""
    await orchestration_service.initialize()
    logger.info("Agent system initialized")


@router.get("/", summary="List available agents")
async def list_agents(
    agent_type: Optional[str] = Query(None, description="Filter by agent type"),
    include_capabilities: bool = Query(False, description="Include agent capabilities"),
    current_user: User = Depends(get_current_user)
):
    """List all available agents with optional filtering"""
    # Convert string to AgentType if provided
    type_filter = None
    if agent_type:
        try:
            type_filter = AgentType(agent_type)
        except ValueError:
            raise HTTPException(400, f"Invalid agent type: {agent_type}")
    
    result = await orchestration_service.list_agents(
        agent_type=type_filter,
        include_capabilities=include_capabilities
    )
    
    return result


@router.get("/types", summary="Get agent types")
async def get_agent_types(
    current_user: User = Depends(get_current_user)
):
    """Get all available agent types"""
    types = await orchestration_service.get_agent_types()
    return {"agent_types": types}


@router.get("/{agent_name}/capabilities", summary="Get agent capabilities")
async def get_agent_capabilities(
    agent_name: str,
    current_user: User = Depends(get_current_user)
):
    """Get capabilities of a specific agent"""
    result = await orchestration_service.get_agent_capabilities(agent_name)
    
    if "error" in result:
        raise HTTPException(404, result["error"])
    
    return result


@router.post("/execute", summary="Execute an agent")
async def execute_agent(
    agent_name: str,
    task_type: str,
    parameters: Dict[str, Any] = {},
    context: str = "",
    timeout: int = Query(300, description="Timeout in seconds"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Execute a specific agent with given parameters"""
    try:
        # Use orchestration service for execution
        result = await orchestration_service.execute_agent(
            agent_name=agent_name,
            task_type=task_type,
            parameters=parameters,
            context=context,
            user=current_user,
            db=db
        )
        
        return result
        
    except Exception as e:
        logger.error(f"Agent execution failed: {str(e)}")
        raise HTTPException(500, f"Agent execution failed: {str(e)}")


@router.post("/execute/monitored", summary="Execute agent with monitoring")
async def execute_agent_monitored(
    agent_name: str,
    task_type: str,
    parameters: Dict[str, Any] = {},
    context: str = "",
    timeout: int = Query(300, description="Timeout in seconds"),
    current_user: User = Depends(get_current_user)
):
    """Execute agent with detailed monitoring and metrics"""
    from agents import AgentRequest
    
    request = AgentRequest(
        context=context,
        task_type=task_type,
        parameters=parameters
    )
    
    result = await execution_service.execute_with_monitoring(
        agent_name=agent_name,
        request=request,
        user=current_user,
        timeout_seconds=timeout
    )
    
    return result


@router.post("/execute/batch", summary="Execute multiple agents")
async def execute_batch(
    executions: List[Dict[str, Any]],
    max_concurrent: int = Query(5, description="Maximum concurrent executions"),
    current_user: User = Depends(get_current_user)
):
    """Execute multiple agents concurrently"""
    results = await execution_service.execute_batch(
        executions=executions,
        user=current_user,
        max_concurrent=max_concurrent
    )
    
    return {
        "total": len(results),
        "successful": sum(1 for r in results if r.get("success", False)),
        "results": results
    }


@router.post("/workflow", summary="Execute agent workflow")
async def execute_workflow(
    workflow_steps: List[Dict[str, Any]],
    initial_context: Dict[str, Any] = {},
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Execute a multi-agent workflow"""
    result = await orchestration_service.execute_workflow(
        workflow_steps=workflow_steps,
        initial_context=initial_context,
        user=current_user,
        db=db
    )
    
    return result


@router.get("/executions/history", summary="Get execution history")
async def get_execution_history(
    agent_name: Optional[str] = Query(None, description="Filter by agent name"),
    limit: int = Query(100, description="Maximum results"),
    current_user: User = Depends(get_current_user)
):
    """Get agent execution history"""
    history = execution_service.get_execution_history(
        user_id=str(current_user.id),
        agent_name=agent_name,
        limit=limit
    )
    
    return {
        "total": len(history),
        "history": history
    }


@router.get("/executions/active", summary="Get active executions")
async def get_active_executions(
    current_user: User = Depends(get_current_user)
):
    """Get currently active agent executions"""
    return execution_service.get_active_executions()


@router.get("/stats", summary="Get execution statistics")
async def get_execution_stats(
    current_user: User = Depends(get_current_user)
):
    """Get agent execution statistics"""
    return execution_service.get_execution_stats()


# CapEx-specific convenience endpoints
@router.post("/capex/autofill", summary="Autofill CapEx form")
async def autofill_capex_form(
    document_content: str,
    user_context: str = "",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Convenience endpoint for CapEx form autofilling"""
    # Use the autofill agent
    result = await orchestration_service.execute_agent(
        agent_name="autofill_orchestrator",
        task_type="autofill_capex_form",
        parameters={
            "document_content": document_content,
            "user_context": user_context
        },
        context=f"{document_content}\n{user_context}",
        user=current_user,
        db=db
    )
    
    return result