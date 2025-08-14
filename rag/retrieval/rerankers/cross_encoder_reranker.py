# rag/retrieval/rerankers/cross_encoder_reranker.py
from __future__ import annotations
from typing import List
from ..retrievers.base_retriever import RetrievedChunk
import logging

logger = logging.getLogger(__name__)

class CrossEncoderReranker:
    """
    Cross-encoder reranker using sentence-transformers CrossEncoder, with a
    keyword-overlap fallback if unavailable.
    """
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        self._ok = False
        try:
            from sentence_transformers import CrossEncoder  # type: ignore
            self._ce = CrossEncoder(model_name)
            self._ok = True
        except Exception:
            logger.warning("CrossEncoder not available; using keyword-overlap fallback")

    def rerank(self, query: str, docs: List[RetrievedChunk], top_k: int) -> List[RetrievedChunk]:
        if not docs:
            return docs
        if self._ok:
            pairs = [[query, d.text] for d in docs]
            scores = self._ce.predict(pairs)
            for d, s in zip(docs, scores):
                d.score = float(s)  # overwrite with cross-enc score
        else:
            q_terms = set(query.lower().split())
            for d in docs:
                d_terms = set(d.text.lower().split())
                inter = len(q_terms & d_terms)
                d.score = inter / max(1, len(q_terms))
        return sorted(docs, key=lambda x: x.score, reverse=True)[:top_k]
