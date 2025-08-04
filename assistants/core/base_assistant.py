"""
Base Assistant Framework for SynteraIQ Engine

Extensible framework for creating domain-specific assistants like CapEx, OpEx, HR, etc.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, Union
from pydantic import BaseModel
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class AssistantType(Enum):
    """Types of assistants supported"""
    CAPEX = "capex"
    OPEX = "opex"
    HR = "hr"
    PROCUREMENT = "procurement"
    BUDGET = "budget"
    TRAVEL = "travel"


class FieldType(Enum):
    """Data types for assistant fields"""
    TEXT = "text"
    NUMBER = "number"
    CURRENCY = "currency"
    DATE = "date"
    ENUM = "enum"
    BOOLEAN = "boolean"


class AssistantField(BaseModel):
    """Definition of a field that an assistant can process"""
    name: str
    field_type: FieldType
    required: bool = False
    description: str = ""
    enum_values: Optional[List[str]] = None
    validation_rules: Dict[str, Any] = {}


class AssistantRequest(BaseModel):
    """Base request for any assistant"""
    assistant_type: AssistantType
    user_input: str
    user_id: str
    context: Dict[str, Any] = {}
    files: List[str] = []  # File paths or IDs


class AssistantSuggestion(BaseModel):
    """A single field suggestion from an assistant"""
    field_name: str
    suggested_value: Any
    confidence: float  # 0.0 to 1.0
    reasoning: str
    alternatives: List[Any] = []


class AssistantResponse(BaseModel):
    """Response from any assistant"""
    assistant_type: AssistantType
    suggestions: Dict[str, AssistantSuggestion]
    overall_confidence: float
    processing_time_ms: float
    success: bool
    error_message: Optional[str] = None


class BaseAssistant(ABC):
    """
    Base class for all domain-specific assistants
    
    Each assistant (CapEx, OpEx, etc.) inherits from this and implements
    the required methods for their specific domain logic.
    """
    
    def __init__(self, assistant_type: AssistantType):
        self.assistant_type = assistant_type
        self.fields = self.define_fields()
        self.system_prompt = self.get_system_prompt()
    
    @abstractmethod
    def define_fields(self) -> List[AssistantField]:
        """Define the fields this assistant can help with"""
        pass
    
    @abstractmethod
    def get_system_prompt(self) -> str:
        """Get the AI system prompt for this assistant"""
        pass
    
    @abstractmethod
    async def process_request(self, request: AssistantRequest) -> AssistantResponse:
        """Process a request and return suggestions"""
        pass
    
    @abstractmethod
    def validate_suggestion(self, field_name: str, value: Any, context: Dict[str, Any]) -> bool:
        """Validate a suggestion against domain-specific rules"""
        pass
    
    def get_field(self, name: str) -> Optional[AssistantField]:
        """Get field definition by name"""
        return next((f for f in self.fields if f.name == name), None)
    
    def get_field_names(self) -> List[str]:
        """Get list of all field names this assistant handles"""
        return [f.name for f in self.fields]


class AssistantEngine:
    """
    Main engine that manages and routes requests to different assistants
    """
    
    def __init__(self):
        self._assistants: Dict[AssistantType, BaseAssistant] = {}
        self._registry: Dict[str, AssistantType] = {}
    
    def register_assistant(self, assistant: BaseAssistant):
        """Register a new assistant with the engine"""
        self._assistants[assistant.assistant_type] = assistant
        self._registry[assistant.assistant_type.value] = assistant.assistant_type
        logger.info(f"Registered assistant: {assistant.assistant_type.value}")
    
    def get_assistant(self, assistant_type: Union[AssistantType, str]) -> Optional[BaseAssistant]:
        """Get an assistant by type"""
        if isinstance(assistant_type, str):
            assistant_type = self._registry.get(assistant_type)
        
        return self._assistants.get(assistant_type)
    
    def list_assistants(self) -> List[Dict[str, Any]]:
        """List all registered assistants and their capabilities"""
        return [
            {
                "type": assistant.assistant_type.value,
                "fields": [f.name for f in assistant.fields],
                "description": f"{assistant.assistant_type.value.title()} Assistant"
            }
            for assistant in self._assistants.values()
        ]
    
    async def process_request(self, request: AssistantRequest) -> AssistantResponse:
        """Route request to appropriate assistant"""
        assistant = self.get_assistant(request.assistant_type)
        
        if not assistant:
            return AssistantResponse(
                assistant_type=request.assistant_type,
                suggestions={},
                overall_confidence=0.0,
                processing_time_ms=0.0,
                success=False,
                error_message=f"Assistant type '{request.assistant_type.value}' not found"
            )
        
        return await assistant.process_request(request)


# Global engine instance
_engine: Optional[AssistantEngine] = None


def get_engine() -> AssistantEngine:
    """Get the global assistant engine instance"""
    global _engine
    if _engine is None:
        _engine = AssistantEngine()
    return _engine