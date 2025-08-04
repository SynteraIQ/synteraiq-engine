"""
Agent Orchestration Service - Main service for agent operations
"""

from typing import Dict, List, Any, Optional
from datetime import datetime
import logging
from sqlalchemy.orm import Session

from agents import (
    get_orchestrator,
    register_all_agents,
    initialize_agents,
    AgentRequest,
    AgentType
)
from api.entities.core import User
from api.entities.integrations import Assistant

logger = logging.getLogger(__name__)


class AgentOrchestrationService:
    """Service for orchestrating agent operations"""
    
    def __init__(self):
        self._initialized = False
        
    async def initialize(self):
        """Initialize the agent system"""
        if self._initialized:
            return
            
        logger.info("Initializing agent orchestration service")
        
        # Register all agents
        register_all_agents()
        
        # Initialize the orchestrator
        await initialize_agents()
        
        self._initialized = True
        logger.info("Agent orchestration service initialized")
    
    async def list_agents(
        self,
        agent_type: Optional[AgentType] = None,
        include_capabilities: bool = False
    ) -> Dict[str, Any]:
        """List all available agents"""
        orchestrator = get_orchestrator()
        agents = []
        
        for agent_name, agent in orchestrator._agents.items():
            agent_info = {
                "name": agent_name,
                "type": agent.agent_type.value if hasattr(agent.agent_type, 'value') else str(agent.agent_type),
                "description": agent.description,
                "class": agent.__class__.__name__
            }
            
            if include_capabilities:
                agent_info["capabilities"] = [
                    {
                        "name": cap.name,
                        "description": cap.description
                    }
                    for cap in agent.capabilities
                ]
            
            if not agent_type or agent.agent_type == agent_type:
                agents.append(agent_info)
        
        return {
            "agents": agents,
            "total": len(agents),
            "initialized": self._initialized
        }
    
    async def execute_agent(
        self,
        agent_name: str,
        task_type: str,
        parameters: Dict[str, Any],
        context: str,
        user: User,
        db: Session
    ) -> Dict[str, Any]:
        """Execute a specific agent"""
        if not self._initialized:
            await self.initialize()
        
        orchestrator = get_orchestrator()
        
        # Create agent request
        agent_request = AgentRequest(
            context=context,
            task_type=task_type,
            parameters=parameters,
            metadata={
                "user_id": str(user.id),
                "account_id": str(user.account_id),
                "timestamp": datetime.now().isoformat()
            }
        )
        
        # Execute agent
        logger.info(f"Executing agent {agent_name} for user {user.id}")
        response = await orchestrator.process_request(agent_name, agent_request)
        
        # Log execution to database
        await self._log_execution(
            db=db,
            user=user,
            agent_name=agent_name,
            task_type=task_type,
            response=response
        )
        
        return {
            "success": response.error is None,
            "result": response.result,
            "confidence": response.confidence,
            "reasoning": response.reasoning,
            "processing_time": response.processing_time,
            "error": response.error,
            "metadata": response.metadata
        }
    
    async def execute_workflow(
        self,
        workflow_steps: List[Dict[str, Any]],
        initial_context: Dict[str, Any],
        user: User,
        db: Session
    ) -> Dict[str, Any]:
        """Execute a multi-agent workflow"""
        if not self._initialized:
            await self.initialize()
        
        orchestrator = get_orchestrator()
        
        # Add user context
        context = initial_context.copy()
        context["user_id"] = str(user.id)
        context["account_id"] = str(user.account_id)
        
        # Execute workflow
        logger.info(f"Executing workflow with {len(workflow_steps)} steps for user {user.id}")
        result = await orchestrator.orchestrate_workflow(workflow_steps, context)
        
        # Log workflow execution
        await self._log_workflow(
            db=db,
            user=user,
            workflow_steps=workflow_steps,
            result=result
        )
        
        return result
    
    async def get_agent_types(self) -> List[Dict[str, str]]:
        """Get all available agent types"""
        return [
            {
                "type": agent_type.value,
                "name": agent_type.name,
                "description": f"{agent_type.name.replace('_', ' ').title()} Agent"
            }
            for agent_type in AgentType
        ]
    
    async def get_agent_capabilities(self, agent_name: str) -> Dict[str, Any]:
        """Get capabilities of a specific agent"""
        orchestrator = get_orchestrator()
        agent = orchestrator.get_agent(agent_name)
        
        if not agent:
            return {
                "error": f"Agent {agent_name} not found",
                "capabilities": []
            }
        
        return {
            "agent_name": agent_name,
            "agent_type": agent.agent_type.value,
            "description": agent.description,
            "capabilities": [
                {
                    "name": cap.name,
                    "description": cap.description,
                    "input_schema": cap.input_schema,
                    "output_schema": cap.output_schema
                }
                for cap in agent.capabilities
            ]
        }
    
    async def _log_execution(
        self,
        db: Session,
        user: User,
        agent_name: str,
        task_type: str,
        response: Any
    ):
        """Log agent execution to database"""
        # In a real implementation, this would save to a database table
        logger.info(
            f"Agent execution logged: {agent_name} - {task_type} - "
            f"Success: {response.error is None} - User: {user.id}"
        )
    
    async def _log_workflow(
        self,
        db: Session,
        user: User,
        workflow_steps: List[Dict[str, Any]],
        result: Dict[str, Any]
    ):
        """Log workflow execution to database"""
        # In a real implementation, this would save to a database table
        logger.info(
            f"Workflow execution logged: {len(workflow_steps)} steps - "
            f"Success: {result.get('success', False)} - User: {user.id}"
        )