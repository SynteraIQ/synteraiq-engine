# rag/retrieval/rerankers/base_reranker.py
from __future__ import annotations
from typing import List, Protocol
from ..retrievers.base_retriever import RetrievedChunk

class BaseReranker(Protocol):
    def rerank(self, query: str, docs: List[RetrievedChunk], top_k: int) -> List[RetrievedChunk]: ...
