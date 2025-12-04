"""
Chat message processing pipeline.

This module contains components for processing chat messages in a clean,
testable pipeline architecture.
"""

from __future__ import annotations

from .entity_extractor import EntityExtractor
from .intent_classifier import IntentClassifier
from .context_builder import ContextBuilder

__all__ = [
    "EntityExtractor",
    "IntentClassifier",
    "ContextBuilder",
]
