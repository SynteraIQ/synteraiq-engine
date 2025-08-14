# rag/retrieval/retrievers/base_retriever.py
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, Protocol

from ...vectorstore.base_store import BaseVectorStore

@dataclass
class Query:
    text: str
    filters: Optional[Dict[str, Any]] = None
    top_k: int = 5
    expand: bool = True

@dataclass
class RetrievedChunk:
    id: str
    text: str
    score: float
    metadata: Dict[str, Any]

class BaseRetriever(Protocol):
    def retrieve(self, q: Query) -> List[RetrievedChunk]: ...

class _QueryExpander:
    def expand(self, text: str) -> List[str]:
        # very light expansion; replace with LLM expansion if desired
        alts = {text}
        low = text.lower()
        for rep in (("roi", "return on investment"), ("capex", "capital expenditures")):
            if rep[0] in low:
                alts.add(low.replace(rep[0], rep[1]))
        if text.endswith("?"):
            alts.add(text[:-1])
        return list(alts)
