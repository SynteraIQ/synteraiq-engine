"""
COMPOSE Layer - Assistant Creation & Workflow Templates

Provides tools for building assistants from agents and creating reusable workflow templates.
"""

from .builder import AssistantBuilder, AssistantSpec
from .templates import WorkflowTemplateEngine, WorkflowTemplate
from .orchestration import RuleBasedOrchestrator, OrchestrationRule
from .multi_agent import MultiAgentComposer, CompositionSpec

__all__ = [
    "AssistantBuilder",
    "AssistantSpec",
    "WorkflowTemplateEngine", 
    "WorkflowTemplate",
    "RuleBasedOrchestrator",
    "OrchestrationRule",
    "MultiAgentComposer",
    "CompositionSpec",
] 