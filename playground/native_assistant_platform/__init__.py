"""
Native Assistant Platform

A no-code/low-code platform for non-technical enterprise companies to build,
deploy, and manage their own native AI assistants.
"""

__version__ = "1.0.0"
__author__ = "SynteraIQ Team"

from .builder import VisualAssistantBuilder, AssistantTemplate
from .agents import AgentLibrary, PreBuiltAgent
from .deployment import OneClickDeployment, DeploymentResult
from .dashboard import EnterpriseDashboard, DashboardData

__all__ = [
    # Visual Builder
    "VisualAssistantBuilder",
    "AssistantTemplate",
    
    # Agent Library
    "AgentLibrary", 
    "PreBuiltAgent",
    
    # Deployment
    "OneClickDeployment",
    "DeploymentResult",
    
    # Dashboard
    "EnterpriseDashboard",
    "DashboardData",
] 