"""
SynteraIQ AI Platform - Unified AI/Agent Architecture

This module consolidates all AI capabilities into a single, modular platform.

Main Components:
- orchestration: Agent selection and execution management
- context: Context building and memory management  
- gateway: LLM routing, caching, and cost management
- tools: Universal tool registry (agents + workflows)
- agents: Agent framework and specialized agents
- core: Core AI capabilities (embeddings, vectors, chunking, prompts)
- observability: Tracing, metrics, audit, cost tracking
- config: Configuration management and hot reload

Usage:
    from ai_platform import process_message
    from ai_platform.tools import tool_registry
    from ai_platform.agents import agent_registry
"""

__version__ = "0.1.0"
__author__ = "SynteraIQ AI Platform Team"

# Public API exports will be added as modules are implemented
__all__ = []

