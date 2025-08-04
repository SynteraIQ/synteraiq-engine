"""
Agent Orchestrator - Manages and coordinates multiple agents
"""

from typing import Dict, List, Optional, Any
import asyncio
import logging
from datetime import datetime

from .base_agent import BaseAgent, AgentRequest, AgentResponse
from .agent_types import AgentType

logger = logging.getLogger(__name__)


class AgentOrchestrator:
    """
    Orchestrates multiple agents to accomplish complex tasks
    """
    
    def __init__(self):
        self._agents: Dict[str, BaseAgent] = {}
        self._initialized = False
        self.logger = logger
    
    def register_agent(self, agent: BaseAgent):
        """Register an agent with the orchestrator"""
        self._agents[agent.name] = agent
        self.logger.info(f"Registered agent: {agent.name} ({agent.agent_type})")
    
    async def initialize(self):
        """Initialize all registered agents"""
        if self._initialized:
            return
        
        self.logger.info("Initializing agent orchestrator...")
        
        # Initialize all agents in parallel
        init_tasks = [agent.initialize() for agent in self._agents.values()]
        await asyncio.gather(*init_tasks)
        
        self._initialized = True
        self.logger.info(f"Initialized {len(self._agents)} agents")
    
    def get_agent(self, name: str) -> Optional[BaseAgent]:
        """Get a specific agent by name"""
        return self._agents.get(name)
    
    def get_agents_by_type(self, agent_type: AgentType) -> List[BaseAgent]:
        """Get all agents of a specific type"""
        return [
            agent for agent in self._agents.values()
            if agent.agent_type == agent_type
        ]
    
    def get_agents_for_task(self, task_type: str) -> List[BaseAgent]:
        """Get all agents that can handle a specific task type"""
        return [
            agent for agent in self._agents.values()
            if agent.can_handle(task_type)
        ]
    
    async def process_request(
        self,
        agent_name: str,
        request: AgentRequest
    ) -> AgentResponse:
        """Process a request with a specific agent"""
        agent = self.get_agent(agent_name)
        if not agent:
            return AgentResponse(
                result=None,
                confidence=0.0,
                reasoning="Agent not found",
                error=f"No agent found with name: {agent_name}"
            )
        
        if not await agent.validate_request(request):
            return AgentResponse(
                result=None,
                confidence=0.0,
                reasoning="Invalid request",
                error=f"Agent {agent_name} cannot handle task type: {request.task_type}"
            )
        
        try:
            start_time = datetime.now()
            response = await agent.process(request)
            response.processing_time = (datetime.now() - start_time).total_seconds()
            return response
        except Exception as e:
            self.logger.error(f"Error processing request with agent {agent_name}: {str(e)}")
            return AgentResponse(
                result=None,
                confidence=0.0,
                reasoning="Processing error",
                error=str(e)
            )
    
    async def orchestrate_workflow(
        self,
        workflow: List[Dict[str, Any]],
        initial_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute a workflow across multiple agents
        
        Args:
            workflow: List of workflow steps, each containing:
                - agent_name: Name of the agent to use
                - task_type: Type of task to perform
                - parameters: Task parameters
            initial_context: Initial context for the workflow
            
        Returns:
            Final workflow results
        """
        context = initial_context.copy()
        results = []
        
        for step in workflow:
            agent_name = step["agent_name"]
            task_type = step["task_type"]
            parameters = step.get("parameters", {})
            
            # Merge context into parameters
            parameters.update(context)
            
            request = AgentRequest(
                context=str(context),
                task_type=task_type,
                parameters=parameters
            )
            
            response = await self.process_request(agent_name, request)
            
            if response.error:
                self.logger.error(f"Workflow step failed: {response.error}")
                return {
                    "success": False,
                    "error": response.error,
                    "completed_steps": results
                }
            
            results.append({
                "agent": agent_name,
                "task": task_type,
                "result": response.result,
                "confidence": response.confidence
            })
            
            # Update context with results
            if isinstance(response.result, dict):
                context.update(response.result)
            else:
                context[f"{agent_name}_result"] = response.result
        
        return {
            "success": True,
            "results": results,
            "final_context": context
        }


# Global orchestrator instance
_orchestrator: Optional[AgentOrchestrator] = None


def get_orchestrator() -> AgentOrchestrator:
    """Get the global orchestrator instance"""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = AgentOrchestrator()
    return _orchestrator


async def initialize_agents():
    """Initialize the global orchestrator and all agents"""
    orchestrator = get_orchestrator()
    await orchestrator.initialize()