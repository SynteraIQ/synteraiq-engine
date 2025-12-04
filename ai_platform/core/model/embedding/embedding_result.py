"""
Embedding Result Model - Data model for embedding operation results.
"""

from dataclasses import dataclass
from typing import List, Dict, Any, Optional


@dataclass
class EmbeddingResult:
    """Result of embedding generation."""
    success: bool
    embeddings: Optional[List[List[float]]] = None
    error: Optional[str] = None
    model_name: Optional[str] = None
    dimensions: Optional[int] = None
    usage: Optional[Dict[str, Any]] = None
