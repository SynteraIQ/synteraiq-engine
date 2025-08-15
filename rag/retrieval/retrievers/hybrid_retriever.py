# rag/retrieval/retrievers/hybrid_retriever.py
from __future__ import annotations
from typing import Any, Dict, List, Optional
from .base_retriever import BaseRetriever, Query, RetrievedChunk, _QueryExpander
from ...vectorstore.base_store import BaseVectorStore

class HybridRetriever(BaseRetriever):
    def __init__(self, store: BaseVectorStore, alpha: float = 0.7):
        self.store = store
        self.alpha = alpha
        self._expander = _QueryExpander()

    def retrieve(self, q: Query) -> List[RetrievedChunk]:
        texts = self._expander.expand(q.text) if q.expand else [q.text]
        raw = self.store.query(
            texts, top_k=q.top_k, filters=q.filters, hybrid=True, alpha=self.alpha
        )
        merged: Dict[str, RetrievedChunk] = {}
        for lst in raw:
            for rec, score in lst:
                if rec.id not in merged or score > merged[rec.id].score:
                    merged[rec.id] = RetrievedChunk(
                        id=rec.id, text=rec.text, score=score, metadata=rec.metadata
                    )
        return sorted(merged.values(), key=lambda x: x.score, reverse=True)[: q.top_k]
