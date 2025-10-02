from __future__ import annotations

"""
RAG Executor - Retrieval Augmented Generation executor

Handles retrieval operations: vector/hybrid/semantic/contextual/multi-hop,
optional reranking, and chunk aggregation. Production-ready with DI hooks.
"""

import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple, Callable
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict
import hashlib

import numpy as np

from .base_executor import BaseExecutor, ExecutorConfig

logger = logging.getLogger(__name__)


class RetrievalStrategy(str, Enum):
    SIMILARITY = "similarity"   # Pure vector similarity
    HYBRID = "hybrid"           # Vector + keyword
    SEMANTIC = "semantic"       # Semantic expansion then hybrid
    CONTEXTUAL = "contextual"   # Uses plan context to bias search
    MULTI_HOP = "multi_hop"     # Iterative refinement using hits


@dataclass
class RAGConfig(ExecutorConfig):
    name: str = "rag_executor"
    default_strategy: RetrievalStrategy = RetrievalStrategy.HYBRID
    default_top_k: int = 5
    chunk_size: int = 512
    chunk_overlap: int = 50
    enable_reranking: bool = True
    rerank_top_k: int = 3
    similarity_threshold: float = 0.7
    max_context_length: int = 4096
    enable_query_expansion: bool = True
    enable_chunk_aggregation: bool = True


class VectorStore:
    """
    Simple in-memory vector store (for dev/tests).
    In production, replace via DI with your real store (FAISS, pgvector, Elasticsearch, etc).
    """

    def __init__(self):
        self.documents: List[Dict[str, Any]] = []
        self.embeddings: Optional[np.ndarray] = None
        self._norm: Optional[np.ndarray] = None  # cached normalized embeddings
        self.metadata: List[Dict[str, Any]] = []

    def add_documents(self, docs: List[Dict[str, Any]], embeddings: np.ndarray):
        if embeddings is None or len(docs) != embeddings.shape[0]:
            raise ValueError("Embeddings must be provided per document")
        self.documents.extend(docs)
        self.metadata.extend([d.get("metadata", {}) for d in docs])
        if self.embeddings is None:
            self.embeddings = embeddings.astype(np.float32, copy=True)
        else:
            self.embeddings = np.vstack([self.embeddings, embeddings.astype(np.float32, copy=False)])
        # precompute normalized embeddings
        self._norm = self._normalize(self.embeddings)

    def _normalize(self, arr: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return arr / norms

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filter_dict: Optional[Dict[str, Any]] = None,
        threshold: float = 0.0,
    ) -> List[Tuple[Dict[str, Any], float]]:
        if self.embeddings is None or len(self.documents) == 0:
            return []

        q = query_embedding.astype(np.float32, copy=False)
        q_norm = q / (np.linalg.norm(q) or 1.0)
        doc_norms = self._norm if self._norm is not None else self._normalize(self.embeddings)

        # cosine similarity
        sims = doc_norms @ q_norm  # (N,)

        # filter if needed
        valid_idx = range(len(self.documents))
        if filter_dict:
            valid_idx = [
                i for i, md in enumerate(self.metadata)
                if all(md.get(k) == v for k, v in filter_dict.items())
            ]

        scored = [(i, float(sims[i])) for i in valid_idx if float(sims[i]) >= float(threshold)]
        scored.sort(key=lambda x: x[1], reverse=True)

        out: List[Tuple[Dict[str, Any], float]] = []
        for i, score in scored[:top_k]:
            out.append((self.documents[i], score))
        return out

    def clear(self):
        self.documents.clear()
        self.metadata.clear()
        self.embeddings = None
        self._norm = None


class RAGExecutor(BaseExecutor):
    """
    Executor for Retrieval Augmented Generation operations.

    DI hooks (via context["deps"]):
      - vector_store: a store implementing .search(query_embedding, top_k, filter_dict, threshold)
      - embedder: async callable(text: str) -> np.ndarray or list[float]
      - reranker: async callable(queries: List[str], results: List[Dict]) -> List[Dict]
    """

    name = "rag"

    def __init__(self, config: Optional[RAGConfig] = None):
        super().__init__(config or RAGConfig())
        self.config: RAGConfig
        self._default_store = VectorStore()
        self._embedding_cache: Dict[str, np.ndarray] = {}

    async def _initialize(self):
        logger.info("RAG executor initialized")

    # ------------------------------ validation ------------------------------

    def _validate_input(self, input_data: Dict[str, Any]):
        super()._validate_input(input_data)
        if "query" not in input_data and "queries" not in input_data:
            raise ValueError("RAGExecutor requires 'query' or 'queries'")

        if "strategy" in input_data:
            s = input_data["strategy"]
            allowed = {e.value for e in RetrievalStrategy}
            if isinstance(s, str) and s not in allowed:
                raise ValueError(f"Invalid strategy: {s}. Allowed: {sorted(allowed)}")

    # ------------------------------ execution -------------------------------

    async def _execute_impl(self, step: Any, context: Dict[str, Any], *, input_data: Dict[str, Any]) -> Any:
        queries: List[str] = input_data.get("queries") or [input_data.get("query")]
        queries = [q for q in queries if q]  # drop Nones
        if not queries:
            raise ValueError("Empty query set")

        strategy = input_data.get("strategy", self.config.default_strategy)
        if isinstance(strategy, str):
            strategy = RetrievalStrategy(strategy)
        top_k = int(input_data.get("top_k", self.config.default_top_k))
        filters = input_data.get("filters", {}) or {}
        top_k = max(1, top_k)

        deps = context.get("deps") or {}
        store = self._get_vector_store(deps)
        embedder = self._get_embedder(deps)

        # Expand queries (optional)
        if self.config.enable_query_expansion:
            queries = await self._expand_queries(queries, context)

        # Dispatch by strategy
        if strategy == RetrievalStrategy.SIMILARITY:
            results = await self._similarity_search(queries, top_k, filters, store, embedder)
        elif strategy == RetrievalStrategy.HYBRID:
            results = await self._hybrid_search(queries, top_k, filters, store, embedder)
        elif strategy == RetrievalStrategy.SEMANTIC:
            results = await self._semantic_search(queries, top_k, filters, store, embedder)
        elif strategy == RetrievalStrategy.CONTEXTUAL:
            results = await self._contextual_search(queries, top_k, filters, context, store, embedder)
        elif strategy == RetrievalStrategy.MULTI_HOP:
            results = await self._multi_hop_search(queries, top_k, filters, context, store, embedder)
        else:
            raise ValueError(f"Unsupported strategy: {strategy}")

        # Rerank
        if self.config.enable_reranking and len(results) > self.config.rerank_top_k:
            reranker = self._get_reranker(deps)
            results = await self._rerank_results(queries, results, reranker)

        # Aggregate chunks
        if self.config.enable_chunk_aggregation:
            results = await self._aggregate_chunks(results)

        return {
            "strategy": strategy.value,
            "queries": queries,
            "results": results[:top_k],
            "total_retrieved": len(results),
            "metadata": {
                "reranked": self.config.enable_reranking,
                "aggregated": self.config.enable_chunk_aggregation,
                "expanded_queries": self.config.enable_query_expansion,
            },
        }

    # ------------------------------- helpers --------------------------------

    def _get_vector_store(self, deps: Dict[str, Any]) -> VectorStore:
        return deps.get("vector_store") or self._default_store

    def _get_embedder(self, deps: Dict[str, Any]) -> Callable[[str], Any]:
        """
        Returns an async function(text) -> np.ndarray
        Tries deps.embedder, then deps.llm.embed, else mock-embeddings.
        """
        emb = deps.get("embedder")
        if callable(emb):
            if asyncio.iscoroutinefunction(emb):
                return emb
            async def _wrap(t: str):  # sync -> async
                v = emb(t)
                return np.array(v, dtype=np.float32)
            return _wrap

        llm = deps.get("llm")
        if llm and hasattr(llm, "embed"):
            async def _llm_embed(t: str):
                v = await llm.embed(t)
                return np.array(v, dtype=np.float32)
            return _llm_embed

        async def _mock(t: str):
            # deterministic mock based on text hash
            h = hashlib.blake2b(t.encode("utf-8"), digest_size=16).digest()
            rng = np.random.default_rng(int.from_bytes(h, "little", signed=False))
            vec = rng.normal(size=768).astype(np.float32)
            vec /= (np.linalg.norm(vec) or 1.0)
            return vec
        return _mock

    def _get_reranker(self, deps: Dict[str, Any]) -> Optional[Callable[[List[str], List[Dict[str, Any]]], Any]]:
        rr = deps.get("reranker")
        if rr and callable(rr):
            return rr
        return None

    async def _get_embedding(self, text: str, embedder: Callable[[str], Any]) -> np.ndarray:
        if text in self._embedding_cache:
            return self._embedding_cache[text]
        v = await embedder(text)
        if not isinstance(v, np.ndarray):
            v = np.array(v, dtype=np.float32)
        v = v.astype(np.float32, copy=False)
        v /= (np.linalg.norm(v) or 1.0)
        self._embedding_cache[text] = v
        return v

    # ------------------------------ strategies ------------------------------

    async def _similarity_search(
        self,
        queries: List[str],
        top_k: int,
        filters: Dict[str, Any],
        store: VectorStore,
        embedder: Callable[[str], Any],
    ) -> List[Dict[str, Any]]:
        # Embed queries in parallel
        q_embs = await asyncio.gather(*[self._get_embedding(q, embedder) for q in queries])
        per_query = []
        for q, qe in zip(queries, q_embs):
            hits = store.search(qe, top_k=top_k, filter_dict=filters, threshold=self.config.similarity_threshold)
            rows = [
                {
                    "id": _doc_id(doc),
                    "content": doc.get("content", ""),
                    "score": score,
                    "metadata": doc.get("metadata", {}),
                    "source": "vector",
                    "query": q,
                }
                for (doc, score) in hits
            ]
            per_query.extend(rows)

        # de-duplicate by (id or content hash)
        unique = _dedup_rows(per_query)
        unique.sort(key=lambda x: x["score"], reverse=True)
        return unique[: max(top_k, self.config.rerank_top_k)]

    async def _hybrid_search(
        self,
        queries: List[str],
        top_k: int,
        filters: Dict[str, Any],
        store: VectorStore,
        embedder: Callable[[str], Any],
    ) -> List[Dict[str, Any]]:
        vec = await self._similarity_search(queries, top_k * 2, filters, store, embedder)
        # naive keyword scoring over in-memory docs
        kw_rows: List[Dict[str, Any]] = []
        terms_list = [q.lower().split() for q in queries]
        for doc in store.documents:
            text = (doc.get("content") or "").lower()
            score = 0.0
            for terms in terms_list:
                if terms:
                    score += sum(1 for t in terms if t in text) / len(terms)
            if score > 0:
                kw_rows.append({
                    "id": _doc_id(doc),
                    "content": doc.get("content", ""),
                    "score": float(score),
                    "metadata": doc.get("metadata", {}),
                    "source": "keyword",
                    "query": queries[0],
                })

        # Combine scores: 0.7 * vector + 0.3 * keyword
        combined: Dict[str, Dict[str, Any]] = {}
        for r in vec:
            combined[r["id"]] = dict(r)
            combined[r["id"]]["score"] = r["score"] * 0.7
            combined[r["id"]]["sources"] = {"vector"}

        for r in kw_rows:
            e = combined.get(r["id"])
            if e:
                e["score"] += r["score"] * 0.3
                e["sources"].add("keyword")
            else:
                combined[r["id"]] = dict(r)
                combined[r["id"]]["score"] = r["score"] * 0.3
                combined[r["id"]]["sources"] = {"keyword"}

        rows = list(combined.values())
        for r in rows:
            r["sources"] = sorted(r["sources"])
            r["source"] = "hybrid"
        rows.sort(key=lambda x: x["score"], reverse=True)
        return rows[: max(top_k, self.config.rerank_top_k)]

    async def _semantic_search(
        self,
        queries: List[str],
        top_k: int,
        filters: Dict[str, Any],
        store: VectorStore,
        embedder: Callable[[str], Any],
    ) -> List[Dict[str, Any]]:
        # very light intent expansion
        enhanced = list(queries)
        for q in queries:
            ql = q.lower()
            if "how" in ql:
                enhanced.append(q.replace("how", "what method"))
            if "why" in ql:
                enhanced.append(q.replace("why", "what reason"))
        return await self._hybrid_search(list(set(enhanced)), top_k, filters, store, embedder)

    async def _contextual_search(
        self,
        queries: List[str],
        top_k: int,
        filters: Dict[str, Any],
        context: Dict[str, Any],
        store: VectorStore,
        embedder: Callable[[str], Any],
    ) -> List[Dict[str, Any]]:
        ctx_queries = list(queries)
        variables = context.get("variables", {}) if isinstance(context, dict) else {}
        for k, v in variables.items():
            if isinstance(v, str) and len(v) <= 100:
                ctx_queries.append(f"{queries[0]} {v}")

        # use previous results keywords if present
        prev = context.get("results", {}) if isinstance(context, dict) else {}
        for _, res in prev.items():
            out = getattr(res, "output", None)
            if isinstance(out, dict) and "keywords" in out:
                ctx_queries.extend([str(x) for x in out["keywords"]])

        rows = await self._semantic_search(list(set(ctx_queries)), top_k * 2, filters, store, embedder)

        # boost based on variables presence
        boost_terms = {str(v).lower() for v in variables.values() if isinstance(v, (str, int))}
        for r in rows:
            txt = r.get("content", "").lower()
            if any(bt in txt for bt in boost_terms):
                r["score"] *= 1.2

        rows.sort(key=lambda x: x["score"], reverse=True)
        return rows[: max(top_k, self.config.rerank_top_k)]

    async def _multi_hop_search(
        self,
        queries: List[str],
        top_k: int,
        filters: Dict[str, Any],
        context: Dict[str, Any],
        store: VectorStore,
        embedder: Callable[[str], Any],
    ) -> List[Dict[str, Any]]:
        all_rows: List[Dict[str, Any]] = []
        hop_queries = list(queries)
        for _ in range(3):  # up to 3 hops
            hop_rows = await self._contextual_search(hop_queries, top_k, filters, context, store, embedder)
            if not hop_rows:
                break
            all_rows.extend(hop_rows)
            # naive follow-up extraction
            hop_queries = []
            for r in hop_rows[:2]:
                content = r.get("content", "")
                if "?" in content:
                    q = content.split("?")[0].strip()
                    if q:
                        hop_queries.append(q)
            if not hop_queries:
                break

        unique = _dedup_rows(all_rows)
        unique.sort(key=lambda x: x["score"], reverse=True)
        return unique[: max(top_k, self.config.rerank_top_k)]

    # ------------------------------- reranking ------------------------------

    async def _rerank_results(
        self,
        queries: List[str],
        results: List[Dict[str, Any]],
        reranker: Optional[Callable[[List[str], List[Dict[str, Any]]], Any]],
    ) -> List[Dict[str, Any]]:
        if reranker:
            try:
                ranked = await reranker(queries, results)
                if isinstance(ranked, list) and ranked:
                    return ranked[: self.config.rerank_top_k]
            except Exception as e:
                logger.warning(f"External reranker failed, falling back: {e}")

        # fallback heuristic
        for r in results:
            text = (r.get("content") or "").lower()
            rel = 0.0
            for q in queries:
                terms = q.lower().split()
                if terms:
                    rel += sum(1 for t in terms if t in text) / len(terms)
            r["original_score"] = r.get("score", 0.0)
            r["rerank_score"] = rel / max(1, len(queries))
            r["score"] = 0.6 * r["original_score"] + 0.4 * r["rerank_score"]

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[: self.config.rerank_top_k]

    # ------------------------------ aggregation -----------------------------

    async def _aggregate_chunks(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in results:
            src = (r.get("metadata") or {}).get("source") or r.get("source") or "unknown"
            grouped[src].append(r)

        aggregated: List[Dict[str, Any]] = []
        for src, chunks in grouped.items():
            if len(chunks) > 1:
                combined = "\n\n".join([c.get("content", "") for c in chunks])
                if len(combined) > self.config.max_context_length:
                    combined = combined[: self.config.max_context_length]
                aggregated.append({
                    "id": _stable_hash(src + combined),
                    "content": combined,
                    "score": max(c.get("score", 0.0) for c in chunks),
                    "metadata": chunks[0].get("metadata", {}),
                    "source": src,
                    "chunk_count": len(chunks),
                    "aggregated": True,
                })
            else:
                one = dict(chunks[0])
                one["aggregated"] = False
                aggregated.append(one)
        return aggregated

    # ----------------------------- query helpers ----------------------------

    async def _expand_queries(self, queries: List[str], context: Dict[str, Any]) -> List[str]:
        expanded: List[str] = list(queries)
        for q in list(queries):
            if "?" in q:
                expanded.append(q.replace("?", ""))
        variables = context.get("variables", {}) if isinstance(context, dict) else {}
        domain = variables.get("domain")
        if isinstance(domain, str) and domain.strip():
            expanded.extend([f"{q} {domain}" for q in queries])
        # unique preserve order
        seen = set()
        out = []
        for q in expanded:
            if q not in seen:
                seen.add(q)
                out.append(q)
        return out

    # ------------------------------- API ------------------------------------

    def add_documents(self, documents: List[Dict[str, Any]], embeddings: Optional[np.ndarray] = None):
        """Add documents to the default in-memory vector store (dev/test only)."""
        if embeddings is None:
            rng = np.random.default_rng(42)
            embeddings = rng.normal(size=(len(documents), 768)).astype(np.float32)
            # normalize rows
            norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            embeddings = embeddings / norms
        self._default_store.add_documents(documents, embeddings)
        logger.info("Added %d documents to in-memory vector store", len(documents))

    def clear_vector_store(self):
        self._default_store.clear()
        self._embedding_cache.clear()
        logger.info("Cleared vector store and embedding cache")

    async def health_check(self) -> Dict[str, Any]:
        base = await super().health_check()
        base.update({
            "vector_store": {
                "documents": len(self._default_store.documents),
                "has_embeddings": self._default_store.embeddings is not None,
                "embedding_cache_size": len(self._embedding_cache),
            },
            "config": {
                "default_strategy": self.config.default_strategy.value,
                "reranking": self.config.enable_reranking,
                "query_expansion": self.config.enable_query_expansion,
                "chunk_aggregation": self.config.enable_chunk_aggregation,
            },
        })
        return base


# ------------------------------ utilities ---------------------------------

def _doc_id(doc: Dict[str, Any]) -> str:
    if "id" in doc:
        return str(doc["id"])
    md = doc.get("metadata") or {}
    if "doc_id" in md:
        return str(md["doc_id"])
    return _stable_hash((doc.get("content") or "")[:512])

def _stable_hash(s: str) -> str:
    return hashlib.blake2b(s.encode("utf-8"), digest_size=16).hexdigest()

def _dedup_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: set[str] = set()
    out: List[Dict[str, Any]] = []
    for r in rows:
        key = r.get("id") or _stable_hash((r.get("content") or "")[:512])
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out
