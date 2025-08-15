# rag/retrieval/retrievers/semantic_retriever.py
from __future__ import annotations
from typing import Any, Dict, List, Optional
from .base_retriever import BaseRetriever, Query, RetrievedChunk, _QueryExpander
from ...vectorstore.base_store import BaseVectorStore

class SemanticRetriever(BaseRetriever):
    def __init__(self, store: BaseVectorStore):
        self.store = store
        self._expander = _QueryExpander()

    def retrieve(self, q: Query) -> List[RetrievedChunk]:
        texts = self._expander.expand(q.text) if q.expand else [q.text]
        raw = self.store.query(texts, top_k=q.top_k, filters=q.filters, hybrid=False)
        # flatten best-per-query
        merged: Dict[str, RetrievedChunk] = {}
        for lst in raw:
            for rec, score in lst:
                if rec.id not in merged or score > merged[rec.id].score:
                    merged[rec.id] = RetrievedChunk(
                        id=rec.id, text=rec.text, score=score, metadata=rec.metadata
                    )
        # top-k
        return sorted(merged.values(), key=lambda x: x.score, reverse=True)[: q.top_k]
