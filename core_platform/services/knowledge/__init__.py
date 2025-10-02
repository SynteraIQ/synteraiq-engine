"""
KnowledgeIQ Services

Single composed service for all knowledge management workflows.
Uses IQ Framework composition pattern for modularity and scalability.
"""

from .knowledge_iq import KnowledgeIQ

__all__ = [
    "KnowledgeIQ",
]
