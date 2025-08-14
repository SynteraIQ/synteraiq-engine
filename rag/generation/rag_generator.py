# rag/generation/rag_generator.py
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional
import textwrap

from ..retrieval.retrievers.base_retriever import BaseRetriever, Query, RetrievedChunk
from ..retrieval.rerankers.base_reranker import BaseReranker
from ..vectorstore.base_store import RAGConfig

LLMCallable = Callable[[List[Dict[str, str]], Dict[str, Any]], str]

@dataclass
class GenerationResult:
    answer: str
    citations: List[Dict[str, Any]]
    context_chars: int
    used_chunks: int

class RAGGenerator:
    """
    Assembles context, builds prompts, tracks citations, and calls an LLM.
    Accepts an external LLM callable to stay decoupled from providers.
    """
    def __init__(
        self,
        retriever: BaseRetriever,
        reranker: Optional[BaseReranker] = None,
        cfg: RAGConfig = RAGConfig(),
    ):
        self.retriever = retriever
        self.reranker = reranker
        self.cfg = cfg

    def _assemble_context(self, query: str, chunks: List[RetrievedChunk]) -> List[RetrievedChunk]:
        # Trim to fit max_context_chars budget
        acc = 0
        selected: List[RetrievedChunk] = []
        for c in chunks:
            length = len(c.text)
            if acc + length > self.cfg.max_context_chars:
                break
            selected.append(c)
            acc += length
        return selected

    def _prompt(self, query: str, contexts: List[RetrievedChunk]) -> List[Dict[str, str]]:
        sources = []
        for i, c in enumerate(contexts, start=1):
            md = c.metadata or {}
            tag = f"[{i}] {md.get('source', md.get('doc_id','unknown'))}"
            if "page" in md:
                tag += f" p.{md['page']}"
            sources.append(f"{tag}\n{c.text}")
        sys = (
            "You are a FinOps assistant. Answer using ONLY the provided context. "
            "Cite sources in square brackets like [1], [2]. If you lack info, say you don't know."
        )
        ctx = "\n\n---\n\n".join(sources)
        user = f"Question: {query}\n\nContext:\n{ctx}"
        return [{"role": "system", "content": sys}, {"role": "user", "content": user}]

    def generate(
        self,
        query: str,
        *,
        llm_call: LLMCallable,
        filters: Optional[Dict[str, Any]] = None,
        **llm_kwargs: Any,
    ) -> GenerationResult:
        base = self.retriever.retrieve(Query(text=query, filters=filters, top_k=self.cfg.rerank_top_k))
        if self.reranker:
            base = self.reranker.rerank(query, base, self.cfg.top_k)
        # assemble
        selected = self._assemble_context(query, base[: self.cfg.top_k])
        messages = self._prompt(query, selected)
        answer = llm_call(messages, llm_kwargs or {})
        # citations: naive matching by [n]
        cits = []
        for i, c in enumerate(selected, start=1):
            cits.append({
                "marker": f"[{i}]",
                "source": c.metadata.get("source", c.metadata.get("doc_id", "unknown")),
                "page": c.metadata.get("page"),
                "score": c.score,
                "chunk_id": c.id,
            })
        return GenerationResult(
            answer=answer, citations=cits,
            context_chars=sum(len(c.text) for c in selected),
            used_chunks=len(selected),
        )
