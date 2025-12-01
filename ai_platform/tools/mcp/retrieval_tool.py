"""
MCP-ready retrieval tool using OpenAI embeddings and Pinecone.

This keeps the stack simple: one embedder (OpenAI) and one vector DB (Pinecone).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import Field

from ai_platform.agents.tools.base import BaseTool, ToolContext, ToolInput, ToolOutput, ToolExecutionError
from ai_platform.core.embeddings.embedding_factory import EmbeddingFactory
from ai_platform.core.model.embedding.embedding_config import OpenAIEmbeddingConfig
from ai_platform.core.vectordb.vector_db_factory import VectorDBFactory
from ai_platform.core.model.vectordb.vector_models import VectorQuery, VectorDBConfig
from ai_platform.core.model.vectordb.vector_models import Vector

logger = logging.getLogger(__name__)


class RetrievalRequest(ToolInput):
    query: str = Field(..., description="User query to search for")
    top_k: int = Field(5, ge=1, le=50, description="Number of results to return")
    namespace: Optional[str] = Field(None, description="Optional Pinecone namespace override")
    include_metadata: bool = Field(True, description="Whether to return metadata with results")
    filter: Optional[Dict[str, Any]] = Field(None, description="Optional metadata filter for Pinecone")


class RetrievalHit(ToolOutput):
    id: str
    score: float
    metadata: Optional[Dict[str, Any]] = None


class RetrievalResult(ToolOutput):
    results: List[RetrievalHit]


class MCPVectorSearchTool(BaseTool):
    """
    Retrieval tool for MCP that searches Pinecone using OpenAI embeddings.
    """

    name = "retrieve_documents"
    description = "Searches indexed documents using semantic similarity"
    required_permissions: tuple[str, ...] = ()
    input_model = RetrievalRequest
    output_model = RetrievalResult

    def __init__(
        self,
        *,
        openai_api_key: str,
        pinecone_api_key: str,
        pinecone_index: str,
        model_name: str = "text-embedding-3-small",
        dimension: int = 1536,
        default_namespace: Optional[str] = None,
    ):
        self._openai_api_key = openai_api_key
        self._pinecone_api_key = pinecone_api_key
        self._pinecone_index = pinecone_index
        self._model_name = model_name
        self._default_namespace = default_namespace
        self._embedder = EmbeddingFactory.create_embedding(
            provider="openai",
            config=OpenAIEmbeddingConfig(model_name=model_name, api_key=openai_api_key),
        )
        if not self._embedder:
            raise RuntimeError("Failed to initialize OpenAI embedding")

        db_config = VectorDBConfig(
            dimension=dimension,
            default_namespace=default_namespace,
        )
        # Pinecone client uses env vars internally; ensure key is set
        import os

        os.environ.setdefault("PINECONE_API_KEY", pinecone_api_key)
        self._vectordb = VectorDBFactory.create_vector_db(provider="pinecone", config=db_config)
        if not self._vectordb:
            raise RuntimeError("Failed to initialize Pinecone vector DB")
        self._initialized = False

    async def _ensure_initialized(self):
        if self._initialized:
            return
        init_result = await self._vectordb.initialize()
        if not init_result.success:
            raise ToolExecutionError(
                "Vector DB initialization failed",
                code="VECTORDB_INIT_FAILED",
                details={"error": init_result.error},
            )
        self._initialized = True

    async def run(self, payload: RetrievalRequest, context: ToolContext) -> RetrievalResult:
        await self._ensure_initialized()

        embedding_result = await self._embedder.embed_text(payload.query)
        if not embedding_result.success or not embedding_result.embeddings:
            raise ToolExecutionError(
                "Embedding failed",
                code="EMBEDDING_FAILED",
                details={"error": embedding_result.error},
            )

        vector = embedding_result.embeddings[0]
        namespace = payload.namespace or self._default_namespace

        query = VectorQuery(
            vector=vector,
            top_k=payload.top_k,
            filter=payload.filter,
            include_metadata=payload.include_metadata,
            include_values=False,
            namespace=namespace,
        )

        results = await self._vectordb.search_vectors(query)
        hits = [
            RetrievalHit(
                id=result.id or str(uuid4()),
                score=result.score or 0.0,
                metadata=result.metadata if payload.include_metadata else None,
            )
            for result in results
        ]
        return RetrievalResult(results=hits)
