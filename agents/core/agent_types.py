"""
Agent Types - Enumeration of available agent types
"""

from enum import Enum


class AgentType(Enum):
    """Types of agents available in the system"""
    
    # Document Processing Agents
    COST_EXTRACTOR = "cost_extractor"
    ROI_ESTIMATOR = "roi_estimator"
    DESCRIPTION_GENERATOR = "description_generator"
    JUSTIFICATION_WRITER = "justification_writer"
    PROPOSAL_NUMBER_GENERATOR = "proposal_number_generator"
    
    # Data Processing Agents
    DATA_VALIDATOR = "data_validator"
    DATA_ENRICHER = "data_enricher"
    DATA_TRANSFORMER = "data_transformer"
    
    # Analysis Agents
    SENTIMENT_ANALYZER = "sentiment_analyzer"
    RISK_ASSESSOR = "risk_assessor"
    COMPLIANCE_CHECKER = "compliance_checker"
    
    # Utility Agents
    SUMMARIZER = "summarizer"
    TRANSLATOR = "translator"
    FORMATTER = "formatter"
    
    @classmethod
    def from_string(cls, value: str) -> 'AgentType':
        """Create AgentType from string value"""
        for agent_type in cls:
            if agent_type.value == value:
                return agent_type
        raise ValueError(f"Unknown agent type: {value}")
    
    def __str__(self):
        return self.value