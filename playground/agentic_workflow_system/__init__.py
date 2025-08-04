"""
Agentic Workflow System - Complete AI Ops Platform

A comprehensive system for building, composing, deploying, experimenting,
evolving, and trusting AI-powered applications at enterprise scale.
"""

__version__ = "1.0.0"
__author__ = "SynteraIQ Team"

from .build import AgentDevelopmentFramework, AgentCompositionEngine
from .compose import AssistantBuilder, WorkflowTemplateEngine
from .deploy import AIDeploymentPipeline, EnvironmentManager
from .experiment import ABTestingFramework, PerformanceMonitor
from .evolution import ContinuousLearningEngine, AutoEvolutionEngine
from .trust import SecurityManager, ExplainabilityEngine

__all__ = [
    # Build Layer
    "AgentDevelopmentFramework",
    "AgentCompositionEngine",
    
    # Compose Layer
    "AssistantBuilder", 
    "WorkflowTemplateEngine",
    
    # Deploy Layer
    "AIDeploymentPipeline",
    "EnvironmentManager",
    
    # Experiment Layer
    "ABTestingFramework",
    "PerformanceMonitor",
    
    # Evolution Layer
    "ContinuousLearningEngine",
    "AutoEvolutionEngine",
    
    # Trust Layer
    "SecurityManager",
    "ExplainabilityEngine",
] 