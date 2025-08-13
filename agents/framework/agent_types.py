"""
Agent Types - Core agent type categorization
"""

from enum import Enum


class AgentType(Enum):
    """Core agent types for the system"""
    
    INGEST = "INGEST"           # Data ingestion and extraction agents
    NLP = "NLP"                 # Natural language processing agents
    ANALYTICS = "ANALYTICS"     # Data analysis and insights agents
    TOOL = "TOOL"               # Tool-calling and integration agents
    VALIDATOR = "VALIDATOR"     # Data validation and verification agents
    UTILITY = "UTILITY"         # General utility and helper agents
    
    @classmethod
    def from_string(cls, value: str) -> "AgentType":
        """Create AgentType from string value (case-insensitive)"""
        value_upper = value.upper()
        for agent_type in cls:
            if agent_type.value == value_upper:
                return agent_type
        raise ValueError(f"Unknown agent type: {value}")
    
    def __str__(self) -> str:
        return self.value
