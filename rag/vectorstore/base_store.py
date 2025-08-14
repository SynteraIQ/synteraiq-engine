# rag/vectorstore/base_store.py
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Protocol, Tuple
import numpy as np
import logging

logger = logging.getLogger(__name__)

@dataclass
class RAGConfig:
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    batch_size: int = 64
    chunk_size: int = 1000
    chunk_overlap: int = 100
    top_k: int = 5
    hybrid_alpha: float = 0.7
    rerank_top_k: int = 10
    rerank_threshold: float = 0.0
    max_context_chars: int = 8000

@dataclass
class VectorRecord:
    id: str
    text: str
    embedding: Optional[np.ndarray] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

class EmbeddingModel:
    """Wrapper for sentence-transformers with graceful fallback."""
    def __init__(self, model_name: str):
        self.model_name = model_name
        self._ok = False
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
            self._model = SentenceTransformer(model_name)
            self._ok = True
        except Exception:
            logger.warning("sentence-transformers not available; embeddings will be random (dev only)")

    def encode(self, texts: List[str], batch_size: int = 64) -> np.ndarray:
        if self._ok:
            vecs = self._model.encode(texts, batch_size=batch_size, show_progress_bar=False, normalize_embeddings=True)
            return np.array(vecs, dtype=np.float32)
        # DEV fallback: deterministic random via hash
        rng = np.random.default_rng(42)
        vecs = rng.normal(size=(len(texts), 384)).astype(np.float32)
        # normalize
        norms = np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
        return vecs / norms

class BaseVectorStore(Protocol):
    """Protocol for vector stores with hybrid search support."""

    def add(self, records: Iterable[VectorRecord]) -> None: ...
    def delete(self, ids: Iterable[str]) -> None: ...
    def clear(self) -> None: ...
    def count(self) -> int: ...
    def query(
        self,
        query_texts: List[str],
        *,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
        hybrid: bool = False,
        alpha: float = 0.7,
    ) -> List[List[Tuple[VectorRecord, float]]]: ...
