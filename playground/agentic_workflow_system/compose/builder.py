"""
Assistant Builder

Provides tools for building domain-specific assistants from agents.
"""

import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from enum import Enum

logger = logging.getLogger(__name__)


class AssistantType(Enum):
    """Types of assistants"""
    CAPEX = "capex"
    OPEX = "opex"
    HR = "hr"
    PROCUREMENT = "procurement"
    BUDGET = "budget"
    TRAVEL = "travel"
    CUSTOM = "custom"


class AssistantSpec(BaseModel):
    """Specification for building an assistant"""
    name: str = Field(..., description="Name of the assistant")
    description: str = Field(..., description="Description of the assistant")
    assistant_type: AssistantType = Field(..., description="Type of assistant")
    agents: List[str] = Field(..., description="List of agent names to include")
    configuration: Dict[str, Any] = Field(default_factory=dict, description="Assistant configuration")
    ui_config: Dict[str, Any] = Field(default_factory=dict, description="UI configuration")
    api_config: Dict[str, Any] = Field(default_factory=dict, description="API configuration")


class BaseAssistant:
    """Base class for all assistants"""
    
    def __init__(self, name: str, description: str, assistant_type: AssistantType):
        self.name = name
        self.description = description
        self.assistant_type = assistant_type
        self.agents = []
        self.configuration = {}
        self.ui_config = {}
        self.api_config = {}
        self.execution_history = []
    
    def add_agent(self, agent: 'BaseAgent') -> bool:
        """Add agent to assistant"""
        try:
            self.agents.append(agent)
            logger.info(f"Added agent {agent.name} to assistant {self.name}")
            return True
        except Exception as e:
            logger.error(f"Failed to add agent to assistant: {e}")
            return False
    
    def remove_agent(self, agent_name: str) -> bool:
        """Remove agent from assistant"""
        try:
            self.agents = [agent for agent in self.agents if agent.name != agent_name]
            logger.info(f"Removed agent {agent_name} from assistant {self.name}")
            return True
        except Exception as e:
            logger.error(f"Failed to remove agent from assistant: {e}")
            return False
    
    async def process_request(self, request: Dict[str, Any], context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Process request with assistant"""
        try:
            logger.info(f"Processing request with assistant: {self.name}")
            
            # Route request to appropriate agents
            routed_agents = self._route_request(request)
            
            # Execute agents
            results = []
            for agent in routed_agents:
                try:
                    result = await agent.process(request, context)
                    results.append({
                        "agent": agent.name,
                        "result": result,
                        "status": "success"
                    })
                except Exception as e:
                    results.append({
                        "agent": agent.name,
                        "error": str(e),
                        "status": "failed"
                    })
            
            # Combine results
            combined_result = self._combine_results(results)
            
            # Add to execution history
            self.execution_history.append({
                "timestamp": time.time(),
                "request": request,
                "results": results,
                "combined_result": combined_result
            })
            
            return combined_result
            
        except Exception as e:
            logger.error(f"Assistant processing failed: {e}")
            raise
    
    def _route_request(self, request: Dict[str, Any]) -> List['BaseAgent']:
        """Route request to appropriate agents"""
        # Simple routing based on request type
        # Can be enhanced with more sophisticated routing logic
        return self.agents
    
    def _combine_results(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Combine results from multiple agents"""
        combined = {
            "assistant_name": self.name,
            "assistant_type": self.assistant_type.value,
            "agent_results": results,
            "combined_output": {}
        }
        
        # Combine outputs from successful agents
        for result in results:
            if result["status"] == "success":
                if isinstance(result["result"], dict):
                    combined["combined_output"].update(result["result"])
        
        return combined
    
    def get_metadata(self) -> Dict[str, Any]:
        """Get assistant metadata"""
        return {
            "name": self.name,
            "description": self.description,
            "type": self.assistant_type.value,
            "agent_count": len(self.agents),
            "agents": [agent.name for agent in self.agents],
            "configuration": self.configuration
        }


class AssistantBuilder:
    """Builder for creating assistants"""
    
    def __init__(self):
        self.assistants = {}
        self.templates = {}
    
    def create_assistant(self, spec: AssistantSpec, agents: List['BaseAgent']) -> BaseAssistant:
        """Create assistant from specification"""
        try:
            logger.info(f"Creating assistant: {spec.name}")
            
            # Validate specification
            self._validate_assistant_spec(spec, agents)
            
            # Create assistant
            assistant = BaseAssistant(
                name=spec.name,
                description=spec.description,
                assistant_type=spec.assistant_type
            )
            
            # Add agents to assistant
            for agent_name in spec.agents:
                agent = next((a for a in agents if a.name == agent_name), None)
                if agent:
                    assistant.add_agent(agent)
                else:
                    raise ValueError(f"Agent not found: {agent_name}")
            
            # Configure assistant
            assistant.configuration = spec.configuration
            assistant.ui_config = spec.ui_config
            assistant.api_config = spec.api_config
            
            # Register assistant
            self.assistants[spec.name] = assistant
            
            logger.info(f"Successfully created assistant: {spec.name}")
            return assistant
            
        except Exception as e:
            logger.error(f"Failed to create assistant: {e}")
            raise
    
    def add_agent_to_assistant(self, assistant: BaseAssistant, agent: 'BaseAgent') -> BaseAssistant:
        """Add agent to assistant"""
        try:
            assistant.add_agent(agent)
            return assistant
        except Exception as e:
            logger.error(f"Failed to add agent to assistant: {e}")
            raise
    
    def configure_assistant(self, assistant: BaseAssistant, config: Dict[str, Any]) -> BaseAssistant:
        """Configure assistant settings"""
        try:
            assistant.configuration.update(config)
            logger.info(f"Updated configuration for assistant: {assistant.name}")
            return assistant
        except Exception as e:
            logger.error(f"Failed to configure assistant: {e}")
            raise
    
    def validate_assistant(self, assistant: BaseAssistant) -> Dict[str, Any]:
        """Validate assistant configuration"""
        validation_result = {
            "valid": True,
            "errors": [],
            "warnings": [],
            "suggestions": []
        }
        
        try:
            # Check if assistant has agents
            if not assistant.agents:
                validation_result["valid"] = False
                validation_result["errors"].append("Assistant has no agents")
            
            # Check agent compatibility
            for agent in assistant.agents:
                if not hasattr(agent, 'process'):
                    validation_result["errors"].append(f"Agent {agent.name} missing process method")
                
                if not hasattr(agent, 'validate_input'):
                    validation_result["warnings"].append(f"Agent {agent.name} missing validate_input method")
            
            # Check configuration
            if not assistant.configuration:
                validation_result["warnings"].append("Assistant has no configuration")
            
            # Performance suggestions
            if len(assistant.agents) > 5:
                validation_result["suggestions"].append("Consider splitting large assistant into smaller components")
            
            if not assistant.ui_config:
                validation_result["suggestions"].append("Consider adding UI configuration for better user experience")
            
        except Exception as e:
            validation_result["valid"] = False
            validation_result["errors"].append(f"Validation error: {str(e)}")
        
        return validation_result
    
    def _validate_assistant_spec(self, spec: AssistantSpec, agents: List['BaseAgent']) -> bool:
        """Validate assistant specification"""
        if not spec.name:
            raise ValueError("Assistant name is required")
        
        if not spec.description:
            raise ValueError("Assistant description is required")
        
        if not spec.agents:
            raise ValueError("Assistant must have at least one agent")
        
        # Check if all specified agents exist
        available_agent_names = [agent.name for agent in agents]
        for agent_name in spec.agents:
            if agent_name not in available_agent_names:
                raise ValueError(f"Agent not found: {agent_name}")
        
        return True


# Import time for execution history
import time 