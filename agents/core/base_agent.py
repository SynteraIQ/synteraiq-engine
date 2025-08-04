"""
Base Agent Class - Foundation for all AI agents
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from datetime import datetime
import logging

from .agent_types import AgentType


@dataclass
class AgentRequest:
    """Request structure for agent processing"""
    context: str
    task_type: str
    parameters: Dict[str, Any]
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class AgentResponse:
    """Response structure from agent processing"""
    result: Any
    confidence: float
    reasoning: str
    metadata: Optional[Dict[str, Any]] = None
    processing_time: Optional[float] = None
    error: Optional[str] = None


@dataclass
class AgentCapability:
    """Describes what an agent can do"""
    name: str
    description: str
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]


class BaseAgent(ABC):
    """
    Abstract base class for all agents in the system
    """
    
    def __init__(self, name: str, agent_type: AgentType, description: str):
        self.name = name
        self.agent_type = agent_type
        self.description = description
        self.capabilities: List[AgentCapability] = []
        self.logger = logging.getLogger(f"agent.{name}")
        self._initialized = False
    
    async def initialize(self):
        """Initialize the agent with any required resources"""
        if not self._initialized:
            await self._setup()
            self._initialized = True
            self.logger.info(f"Agent {self.name} initialized")
    
    @abstractmethod
    async def _setup(self):
        """Setup agent-specific resources"""
        pass
    
    @abstractmethod
    async def process(self, request: AgentRequest) -> AgentResponse:
        """
        Process a request and return a response
        
        Args:
            request: The agent request containing context and parameters
            
        Returns:
            AgentResponse with results and metadata
        """
        pass
    
    def can_handle(self, task_type: str) -> bool:
        """Check if this agent can handle a specific task type"""
        return any(cap.name == task_type for cap in self.capabilities)
    
    def add_capability(self, capability: AgentCapability):
        """Add a capability to this agent"""
        self.capabilities.append(capability)
    
    async def validate_request(self, request: AgentRequest) -> bool:
        """Validate that the request can be processed"""
        if not self.can_handle(request.task_type):
            return False
        
        # Additional validation logic can be added here
        return True
    
    def log_processing(self, message: str, level: str = "info"):
        """Log processing information"""
        log_method = getattr(self.logger, level)
        log_method(f"[{self.name}] {message}")