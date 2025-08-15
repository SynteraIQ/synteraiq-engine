# rag/vectorstore/providers/chromadb_store.py
from __future__ import annotations
from typing import Any, Dict, Iterable, List, Optional, Tuple
from dataclasses import dataclass
import numpy as np
import logging

from ..base_store import BaseVectorStore, VectorRecord, EmbeddingModel

logger = logging.getLogger(__name__)

@dataclass
class _InMemIndex:
    # Minimal in-memory store to fallback if chromadb not installed
    texts: List[str]
    metas: List[Dict[str, Any]]
    ids: List[str]
    embeddings: Optional[np.ndarray]

class ChromaDBStore(BaseVectorStore):
    """
    ChromaDB-backed store with a minimal in-memory fallback.
    Supports dense and simple hybrid (dense + keyword) retrieval.
    """
    def __init__(self, collection: str, embedder: EmbeddingModel):
        self.collection_name = collection
        self.embedder = embedder
        self._use_chroma = False
        try:
            import chromadb  # type: ignore
            self._client = chromadb.Client()
            self._coll = self._client.get_or_create_collection(collection)
            self._use_chroma = True
        except Exception:
            self._idx = _InMemIndex(texts=[], metas=[], ids=[], embeddings=None)
            logger.warning("ChromaDB not available, using in-memory index (dev)")

    def add(self, records: Iterable[VectorRecord]) -> None:
        recs = list(records)
        if self._use_chroma:
            ids = [r.id for r in recs]
            docs = [r.text for r in recs]
            metas = [r.metadata for r in recs]
            embs = r"skip"
            # Let Chroma embed externally? We'll provide embeddings
            vecs = [r.embedding.tolist() if r.embedding is not None else None for r in recs]
            # If any None, compute now
            if any(v is None for v in vecs):
                texts_to_encode = [r.text for r, v in zip(recs, vecs) if v is None]
                new_vecs = self.embedder.encode(texts_to_encode)
                it = iter(new_vecs)
                vecs = [v if v is not None else next(it).tolist() for v in vecs]
            self._coll.add(ids=ids, documents=docs, embeddings=vecs, metadatas=metas)
            return

        # in-memory
        for r in recs:
            self._idx.ids.append(r.id)
            self._idx.texts.append(r.text)
            self._idx.metas.append(r.metadata)
        vecs = self.embedder.encode([r.text for r in recs])
        self._idx.embeddings = (
            vecs if self._idx.embeddings is None else
            np.vstack([self._idx.embeddings, vecs])
        )

    def delete(self, ids: Iterable[str]) -> None:
        ids = list(ids)
        if self._use_chroma:
            self._coll.delete(ids=ids)
            return
        keep = [i for i, rid in enumerate(self._idx.ids) if rid not in ids]
        self._idx.ids = [self._idx.ids[i] for i in keep]
        self._idx.texts = [self._idx.texts[i] for i in keep]
        self._idx.metas = [self._idx.metas[i] for i in keep]
        if self._idx.embeddings is not None:
            self._idx.embeddings = self._idx.embeddings[keep, :]

    def clear(self) -> None:
        if self._use_chroma:
            self._client.delete_collection(self.collection_name)
            self._coll = self._client.get_or_create_collection(self.collection_name)
            return
        self._idx = _InMemIndex(texts=[], metas=[], ids=[], embeddings=None)

    def count(self) -> int:
        if self._use_chroma:
            return self._coll.count()
        return len(self._idx.ids)

    def _keyword_scores(self, query: str, docs: List[str]) -> np.ndarray:
        q_terms = set(query.lower().split())
        scores = []
        for d in docs:
            d_terms = set(d.lower().split())
            inter = len(q_terms & d_terms)
            scores.append(inter / max(1, len(q_terms)))
        return np.array(scores, dtype=float)

    def query(
        self,
        query_texts: List[str],
        *,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
        hybrid: bool = False,
        alpha: float = 0.7,
    ) -> List[List[Tuple[VectorRecord, float]]]:
        results: List[List[Tuple[VectorRecord, float]]] = []
        for q in query_texts:
            if self._use_chroma:
                res = self._coll.query(
                    query_embeddings=None,
                    query_texts=[q],
                    n_results=top_k * 5 if hybrid else top_k,
                    where=filters or {}
                )
                docs = res["documents"][0]
                metas = res["metadatas"][0]
                ids = res["ids"][0]
                embs = res.get("embeddings")
                if hybrid:
                    kw = self._keyword_scores(q, docs)
                    # chroma returns distances; we’ll already have them ranked; mix with kw
                    dense_rank = np.linspace(1.0, 0.0, num=len(docs))
                    score = alpha * (1 - dense_rank) + (1 - alpha) * kw
                else:
                    score = np.linspace(1.0, 0.0, num=len(docs))
                ranked = sorted(
                    [(VectorRecord(i, d, None, m), float(s)) for i, d, m, s in zip(ids, docs, metas, score)],
                    key=lambda x: x[1],
                    reverse=True
                )[:top_k]
                results.append(ranked)
                continue

            # in-memory
            docs = self._idx.texts
            metas = self._idx.metas
            vecs = self._idx.embeddings
            if vecs is None or not len(docs):
                results.append([])
                continue
            qv = self.embedder.encode([q])[0]
            sims = (vecs @ qv)  # normalized cosine
            if hybrid:
                kws = self._keyword_scores(q, docs)
                sims = alpha * sims + (1 - alpha) * kws
            order = np.argsort(-sims)[: top_k * 5 if hybrid else top_k]
            ranked = [(VectorRecord(self._idx.ids[i], docs[i], None, metas[i]), float(sims[i])) for i in order[:top_k]]
            results.append(ranked)
        return results
