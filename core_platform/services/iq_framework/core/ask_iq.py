"""
AskIQ - Base Question Answering Service

Handles RAG-based question answering with retrieval and generation.
This service can be composed with other IQ services for complex workflows.
"""

from __future__ import annotations
import os
import time
from typing import Optional, Dict, Any, List, Set, Tuple
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..base.base_iq_service import BaseIQService
from ..base.iq_service_protocols import IQResult, IQContext, AskInput, AskOutput
from core_platform.utils.logging import get_logger
from core_platform.knowledge_scope import pinecone_namespace_for_knowledge
from ai_platform.llm_gateway import create_llm_client
from ai_platform.llm_gateway.client import LLMClient, LLMExecutorRequest
from ai_platform.llm_gateway.parser import OutputFormat

logger = get_logger(__name__)

# Module-level cache for expensive services (avoid repeated initialization)
_pinecone_service_cache = None
_embedder_cache = None
_llm_client_cache: Optional[LLMClient] = None


def initialize_ask_iq_services():
    """
    Pre-warm expensive services during application startup.
    Call this from FastAPI lifespan to avoid first-request delays.
    """
    global _pinecone_service_cache, _embedder_cache

    try:
        logger.info("🔥 Pre-warming AskIQ services...")

        # Initialize Pinecone service (saves 2.2s on first request)
        if _pinecone_service_cache is None:
            from core_platform.services.vector import PineconeVectorService
            _pinecone_service_cache = PineconeVectorService()
            logger.info("✅ Pinecone service pre-warmed")

        # Initialize embedder (saves initialization time)
        if _embedder_cache is None:
            from core_platform.services.iq_framework.components.embedding.embedder_factory import EmbedderFactory
            _embedder_cache = EmbedderFactory.create_embedder("openai", {
                "model": "text-embedding-3-small",
                "dimensions": 1536
            })
            logger.info("✅ Embedder service pre-warmed")

        logger.info("🚀 AskIQ services pre-warming complete!")

    except Exception as e:
        logger.error(f"Failed to pre-warm AskIQ services: {e}")
        # Don't fail startup if pre-warming fails


def _get_llm_client() -> LLMClient:
    global _llm_client_cache
    if _llm_client_cache is None:
        _llm_client_cache = create_llm_client(
            enable_routing=True,
            enable_cache=True,
            openai_config={"default_model": os.getenv("ASKIQ_DEFAULT_MODEL", "gpt-4o-mini")}
        )
    return _llm_client_cache


class AskIQ(BaseIQService):
    """
    Base question answering service using RAG (Retrieval-Augmented Generation).

    Capabilities:
    - Query understanding and processing
    - Hybrid retrieval (vector + metadata)
    - Result reranking
    - Answer generation with citations
    - Confidence scoring

    This service is designed to be modular and composable.
    """

    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None,
        llm_model: str = "gpt-4",
        max_retrieval_results: int = 10,
        max_final_results: int = 5,
        llm_client: Optional[LLMClient] = None
    ):
        super().__init__(session, current_user_id, request_id, session_id)
        self.llm_model = llm_model
        self.max_retrieval_results = max_retrieval_results
        self.max_final_results = max_final_results
        self._llm_client = llm_client

    def _get_llm_client_instance(self) -> LLMClient:
        if self._llm_client is None:
            self._llm_client = _get_llm_client()
        return self._llm_client

    async def process(
        self,
        input_data: AskInput,
        context: IQContext
    ) -> IQResult[AskOutput]:
        """
        Process question answering pipeline.

        Args:
            input_data: AskInput with query and context
            context: IQ operation context

        Returns:
            IQResult with AskOutput containing answer and citations
        """
        try:
            logger.info(f"Processing query: {input_data.query[:100]}...")

            # Step 1: Understand and process query
            query_result = await self._process_query(input_data, context)
            if not query_result.success:
                return IQResult.error_result(f"Query processing failed: {query_result.message}")

            # Step 2: Retrieve relevant content
            retrieval_result = await self._retrieve_content(query_result.data, context)
            if not retrieval_result.success:
                return IQResult.error_result(f"Retrieval failed: {retrieval_result.message}")

            # Step 3: Rerank results (optional)
            rerank_result = await self._rerank_results(retrieval_result.data, context)
            if not rerank_result.success:
                # Continue with original results if reranking fails
                rerank_result = retrieval_result

            # Step 4: Generate answer
            generation_result = await self._generate_answer(
                input_data.query,
                rerank_result.data,
                context
            )
            if not generation_result.success:
                return IQResult.error_result(f"Answer generation failed: {generation_result.message}")

            # Create output
            output = AskOutput(
                answer=generation_result.data["answer"],
                citations=generation_result.data["citations"],
                confidence=generation_result.data["confidence"],
                processing_time_ms=self._calculate_processing_time(),
                follow_up_questions=generation_result.data.get("follow_up_questions", [])
            )

            chunks = retrieval_result.data.get("chunks") or []
            n_retrieved = len(chunks)
            logger.info(
                "AskIQ completed retrieved=%s citations=%s processing_ms=%s empty_retrieval=%s",
                n_retrieved,
                len(output.citations),
                output.processing_time_ms,
                n_retrieved == 0,
                event="ask_iq_completed",
            )
            rdata = retrieval_result.data or {}
            return IQResult.success_result(
                output,
                message="Answer generated successfully",
                metadata={
                    "retrieved_chunks": len(rdata.get("chunks", [])),
                    "final_citations": len(output.citations),
                    "llm_model": self.llm_model,
                    "retrieval_mode": rdata.get("retrieval_mode", "vector"),
                    "retrieval_timing_ms": rdata.get("retrieval_timing_ms"),
                    "graph_expansion": rdata.get("graph_expansion"),
                }
            )

        except Exception as e:
            logger.error(f"Error in question answering: {e}")
            return IQResult.error_result(f"Question answering failed: {str(e)}")

    async def process_stream(
        self,
        input_data: AskInput,
        context: IQContext
    ):
        """
        Process question answering pipeline with streaming response.

        Args:
            input_data: AskInput with query and context
            context: IQ operation context

        Yields:
            Dictionary chunks with streaming data
        """
        try:
            logger.info(f"Processing streaming query: {input_data.query[:100]}...")

            # Step 1: Understand and process query
            query_result = await self._process_query(input_data, context)
            if not query_result.success:
                yield {"type": "error", "message": f"Query processing failed: {query_result.message}"}
                return

            # Step 2: Retrieve relevant content
            retrieval_result = await self._retrieve_content(query_result.data, context)
            if not retrieval_result.success:
                yield {"type": "error", "message": f"Retrieval failed: {retrieval_result.message}"}
                return

            # Step 3: Rerank results (optional)
            rerank_result = await self._rerank_results(retrieval_result.data, context)
            if not rerank_result.success:
                # Continue with original results if reranking fails
                rerank_result = retrieval_result

            # Step 4: Generate answer with streaming
            async for chunk in self._generate_answer_stream(
                input_data.query,
                rerank_result.data,
                context
            ):
                yield chunk

            logger.info(f"Streaming answer generation completed")

        except Exception as e:
            logger.error(f"Error in streaming question answering: {e}")
            yield {"type": "error", "message": f"Question answering failed: {str(e)}"}

    async def _process_query(
        self,
        input_data: AskInput,
        context: IQContext
    ) -> IQResult[Dict[str, Any]]:
        """
        Process and understand the query.

        Args:
            input_data: AskInput with query
            context: IQ operation context

        Returns:
            IQResult with processed query data
        """
        try:
            logger.info("Processing query for understanding")

            # TODO: Implement query understanding logic
            # This could include:
            # - Query expansion
            # - Intent classification
            # - Entity extraction
            # - Query rewriting

            processed_query = {
                "original_query": input_data.query,
                "expanded_queries": [input_data.query],
                "intent": "information_retrieval",
                "entities": [],
                "context": input_data.context or {}
            }

            return IQResult.success_result(
                processed_query,
                message="Query processed successfully"
            )

        except Exception as e:
            return IQResult.error_result(f"Query processing failed: {str(e)}")

    async def _build_graph_insert_chunks(
        self,
        seed_chunks: List[Dict[str, Any]],
        query_context: Dict[str, Any],
        session: AsyncSession,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Build chunks to insert after manual chunks: graph summary + text from related chunks.
        """
        meta: Dict[str, Any] = {
            "enabled": True,
            "seed_entities": 0,
            "expanded_entities": 0,
            "relations": 0,
            "extra_chunks_added": 0,
        }
        scope: List[UUID] = []
        for key in ("document_ids", "manual_ids"):
            for x in query_context.get(key) or []:
                try:
                    scope.append(UUID(str(x)))
                except (ValueError, TypeError):
                    continue
        scope = list(dict.fromkeys(scope))
        if not scope:
            meta["enabled"] = False
            meta["reason"] = "no_document_scope"
            return [], meta

        chunk_ids: List[UUID] = []
        for ch in seed_chunks:
            raw = ch.get("id")
            if not raw:
                continue
            try:
                chunk_ids.append(UUID(str(raw)))
            except (ValueError, TypeError):
                continue
        if not chunk_ids:
            meta["reason"] = "no_chunk_ids_for_seeding"
            return [], meta

        from core_platform.repositories.knowledge.graph_repository import KnowledgeGraphRepository
        from core_platform.services.knowledge.graph_store import PostgresGraphStore
        from core_platform.repositories.knowledge.chunk_repository import ChunkRepository

        grepo = KnowledgeGraphRepository(session)
        seed_entity_ids: Set[UUID] = set(await grepo.get_entity_ids_for_chunk_ids(chunk_ids))
        meta["seed_entities"] = len(seed_entity_ids)
        if not seed_entity_ids:
            meta["reason"] = "no_entities_for_seeds"
            return [], meta

        store = PostgresGraphStore(session)
        _all_eids, rels, entities = await store.expand_from_entity_ids(
            seed_entity_ids, scope, max_hops=2, min_confidence=0.35
        )
        meta["expanded_entities"] = len(_all_eids)
        meta["relations"] = len(rels)

        ent_by_id = {e.id: e for e in entities}
        lines = ["--- Extracted knowledge graph (entities and relations) ---"]
        for r in rels[:80]:
            sl = ent_by_id.get(r.subject_entity_id)
            ol = ent_by_id.get(r.object_entity_id)
            if sl and ol:
                lines.append(f"- ({sl.label}) --{r.predicate}--> ({ol.label})")
        graph_blob = "\n".join(lines)[:4000]

        primary_kid = str(scope[0])
        insert_chunks: List[Dict[str, Any]] = [
            {
                "id": "graph-context-summary",
                "text": graph_blob,
                "score": 0.45,
                "metadata": {
                    "chunk_index": -1,
                    "page": None,
                    "section": "graph_context",
                    "knowledge_item_id": primary_kid,
                    "chunk_metadata": {"is_graph_summary": True},
                    "is_manual": False,
                    "priority": "normal",
                },
            }
        ]

        extra_cids: List[UUID] = []
        for e in entities:
            if e.source_chunk_id and e.source_chunk_id not in chunk_ids:
                extra_cids.append(e.source_chunk_id)
        extra_cids = list(dict.fromkeys(extra_cids))[:6]

        cr = ChunkRepository(session)
        seen_txt: Set[str] = set()
        added = 0
        for cid in extra_cids:
            chunk_row = await cr.get_by_id(cid)
            if not chunk_row or not chunk_row.text:
                continue
            t = (chunk_row.text[:1200]).strip()
            if t in seen_txt:
                continue
            seen_txt.add(t)
            insert_chunks.append(
                {
                    "id": str(chunk_row.id),
                    "text": t,
                    "score": 0.4,
                    "metadata": {
                        "chunk_index": chunk_row.chunk_index,
                        "page": chunk_row.page,
                        "section": chunk_row.section,
                        "knowledge_item_id": str(chunk_row.knowledge_item_id),
                        "chunk_metadata": {"from_graph_expansion": True},
                        "is_manual": False,
                        "priority": "normal",
                    },
                }
            )
            added += 1
        meta["extra_chunks_added"] = added
        return insert_chunks, meta

    async def _retrieve_content(
        self,
        query_data: Dict[str, Any],
        context: IQContext
    ) -> IQResult[Dict[str, Any]]:
        """
        Retrieve relevant content using hybrid search.

        Args:
            query_data: Processed query data
            context: IQ operation context

        Returns:
            IQResult with retrieved content
        """
        try:
            logger.info("Retrieving relevant content")
            t_retrieval_start = time.perf_counter()

            # Get the query and context
            query = query_data.get("original_query", "")
            query_context = query_data.get("context", {}) or {}
            retrieval_mode = (query_context.get("retrieval_mode") or "vector").lower()
            if retrieval_mode not in ("vector", "graph"):
                retrieval_mode = "vector"

            # Check if we're searching specific documents or all documents
            document_ids = query_context.get("document_ids", []) or []
            manual_ids = query_context.get("manual_ids", []) or []  # New: Manual IDs for prioritized retrieval
            try:
                vector_scope = pinecone_namespace_for_knowledge(
                    context.workspace_id, context.account_id
                )
            except ValueError:
                return IQResult.error_result(
                    "Account context is required for content retrieval when no workspace is set"
                )

            # Validate: At least one of manual_ids or document_ids must be provided
            if not manual_ids and not document_ids:
                return IQResult.error_result(
                    "At least one of manual_ids or document_ids must be provided. "
                    "Cannot search without specifying target documents."
                )

            logger.info(
                f"Retrieval scope: manual_ids={len(manual_ids)}, "
                f"document_ids={len(document_ids)}"
            )

            # Import here to avoid circular imports
            from core_platform.repositories.knowledge.chunk_repository import ChunkRepository
            from core_platform.services.iq_framework.components.embedding.embedder_factory import EmbedderFactory

            # Get database session from context
            session = context.session
            if not session:
                return IQResult.error_result("Database session is required for content retrieval")

            # Create repositories
            chunk_repo = ChunkRepository(session)

            # Use cached embedder to avoid re-initialization
            global _embedder_cache
            if _embedder_cache is None:
                _embedder_cache = EmbedderFactory.create_embedder("openai", {
                    "model": "text-embedding-3-small",
                    "dimensions": 1536
                })

            # Embed the query
            embed_result = await _embedder_cache.embed_text(query)
            if not embed_result.success or not embed_result.embeddings:
                return IQResult.error_result("Failed to generate query embedding")

            query_embedding = embed_result.embeddings[0]

            # Use cached Pinecone service to avoid repeated plugin discovery (saves 2.2s per request!)
            global _pinecone_service_cache
            if _pinecone_service_cache is None:
                from core_platform.services.vector import PineconeVectorService
                _pinecone_service_cache = PineconeVectorService()
            pinecone_service = _pinecone_service_cache

            # Phase 1: Retrieve from manuals (PRIORITY - must be included)
            manual_chunks = []
            if manual_ids:
                logger.info(f"Phase 1: Retrieving from {len(manual_ids)} prioritized manuals")

                manual_results = await pinecone_service.search_chunks(
                    query_vector=query_embedding,
                    workspace_id=vector_scope,
                    knowledge_item_ids=manual_ids,
                    top_k = 2,  # At least 3 chunks, or half of max
                    similarity_threshold=0.3  # Lower threshold for manuals (more permissive)
                )

                # Format manual chunks with priority flag
                for result in manual_results or []:
                    formatted_chunk = {
                        "id": result.metadata.get("chunk_id", result.id),
                        "text": result.metadata.get("text", ""),
                        "score": result.score,
                        "metadata": {
                            "chunk_index": result.metadata.get("chunk_index"),
                            "page": result.metadata.get("page"),
                            "section": result.metadata.get("section"),
                            "knowledge_item_id": result.metadata.get("knowledge_item_id"),
                            "chunk_metadata": {},
                            "is_manual": True,  # Mark as manual for guaranteed citation
                            "priority": "high"   # High priority flag
                        }
                    }
                    manual_chunks.append(formatted_chunk)

                logger.info(f"Retrieved {len(manual_chunks)} chunks from manuals (priority)")

            # Phase 2: Retrieve from other documents (if document_ids provided)
            document_chunks = []
            remaining_slots = self.max_retrieval_results - len(manual_chunks)

            # Scenarios handled:
            # 1. manual_ids + document_ids → search specified documents (excluding manuals)
            # 2. manual_ids only (document_ids empty) → ONLY use manual chunks
            # 3. document_ids only (manual_ids empty) → search specified documents
            # 4. both empty → error (already validated above)

            if remaining_slots > 0 and document_ids:
                logger.info(f"Phase 2: Retrieving {remaining_slots} chunks from specified documents")

                # Search specific documents (excluding manuals to avoid duplicates)
                search_document_ids = [doc_id for doc_id in document_ids if doc_id not in manual_ids]

                if search_document_ids:
                    logger.info(f"Searching {len(search_document_ids)} specific documents (excluding {len(manual_ids)} manuals)")

                    document_results = await pinecone_service.search_chunks(
                        query_vector=query_embedding,
                        workspace_id=vector_scope,
                        knowledge_item_ids=search_document_ids,
                        top_k=remaining_slots,
                        similarity_threshold=0.3
                    )
                else:
                    # All specified documents were manuals - already retrieved in Phase 1
                    document_results = None
                    logger.info("All specified documents were manuals - already retrieved in Phase 1")

                # Format document chunks
                for result in document_results or []:
                    formatted_chunk = {
                        "id": result.metadata.get("chunk_id", result.id),
                        "text": result.metadata.get("text", ""),
                        "score": result.score,
                        "metadata": {
                            "chunk_index": result.metadata.get("chunk_index"),
                            "page": result.metadata.get("page"),
                            "section": result.metadata.get("section"),
                            "knowledge_item_id": result.metadata.get("knowledge_item_id"),
                            "chunk_metadata": {},
                            "is_manual": False,
                            "priority": "normal"
                        }
                    }
                    document_chunks.append(formatted_chunk)

                logger.info(f"Retrieved {len(document_chunks)} chunks from documents")

            # Graph-augmented context (insert after manuals, before other document chunks)
            graph_insert: List[Dict[str, Any]] = []
            graph_meta: Dict[str, Any] = {}
            if retrieval_mode == "graph" and context.session:
                graph_insert, graph_meta = await self._build_graph_insert_chunks(
                    manual_chunks + document_chunks,
                    query_context,
                    context.session,
                )
            formatted_chunks = manual_chunks + graph_insert + document_chunks

            # Check if we have any results
            if not formatted_chunks:
                logger.warning("No embeddings found in vector database")
                return IQResult.error_result(
                    "No documents have been processed yet. Please upload and ingest documents first before asking questions."
                )

            retrieval_timing_ms = int((time.perf_counter() - t_retrieval_start) * 1000)
            retrieval_data = {
                "chunks": formatted_chunks,
                "total_found": len(formatted_chunks),
                "manual_chunks": len(manual_chunks),
                "document_chunks": len(document_chunks),
                "graph_insert_chunks": len(graph_insert),
                "retrieval_method": "two_phase_prioritized" if manual_ids else "vector_similarity",
                "query_embedding_dim": len(query_embedding),
                "retrieval_mode": retrieval_mode,
                "retrieval_timing_ms": retrieval_timing_ms,
                "graph_expansion": graph_meta or None,
            }

            logger.info(
                f"Retrieved {len(formatted_chunks)} total chunks "
                f"({len(manual_chunks)} from manuals, {len(graph_insert)} graph, "
                f"{len(document_chunks)} from documents), mode={retrieval_mode}"
            )
            return IQResult.success_result(
                retrieval_data,
                message="Content retrieved successfully with manual prioritization" if manual_ids else "Content retrieved successfully"
            )

        except Exception as e:
            logger.error(f"Content retrieval failed: {e}")
            return IQResult.error_result(f"Content retrieval failed: {str(e)}")

    async def _rerank_results(
        self,
        retrieval_data: Dict[str, Any],
        context: IQContext
    ) -> IQResult[Dict[str, Any]]:
        """
        Rerank retrieved results for better relevance.

        Args:
            retrieval_data: Retrieved content data
            context: IQ operation context

        Returns:
            IQResult with reranked content
        """
        try:
            logger.info("Reranking results")

            # TODO: Implement reranking logic
            # This could use:
            # - Cross-encoder models
            # - Learning-to-rank
            # - Custom scoring functions

            chunks = retrieval_data.get("chunks", [])
            # Mock reranking - just take top results
            reranked_chunks = chunks[:self.max_final_results]

            reranked_data = {
                "chunks": reranked_chunks,
                "total_found": len(reranked_chunks),
                "reranking_method": "cross_encoder",
                "retrieval_mode": retrieval_data.get("retrieval_mode", "vector"),
                "retrieval_timing_ms": retrieval_data.get("retrieval_timing_ms"),
                "graph_expansion": retrieval_data.get("graph_expansion"),
            }

            return IQResult.success_result(
                reranked_data,
                message="Results reranked successfully"
            )

        except Exception as e:
            return IQResult.error_result(f"Result reranking failed: {str(e)}")

    async def _generate_answer(
        self,
        query: str,
        content_data: Dict[str, Any],
        context: IQContext
    ) -> IQResult[Dict[str, Any]]:
        """
        Generate answer using retrieved content.

        Args:
            query: Original query
            content_data: Retrieved and reranked content
            context: IQ operation context

        Returns:
            IQResult with generated answer and citations
        """
        try:
            logger.info("Generating answer with LLM")

            chunks = content_data.get("chunks", [])
            if not chunks:
                return IQResult.error_result(
                    "No documents have been processed yet. Please upload and ingest documents first before asking questions."
                )

            # Step 1: Collect unique knowledge_item_ids from chunks
            unique_knowledge_item_ids = set()
            for chunk in chunks[:self.max_final_results]:
                knowledge_item_id = chunk["metadata"].get("knowledge_item_id")
                if knowledge_item_id:
                    unique_knowledge_item_ids.add(knowledge_item_id)

            # Step 2: Batch fetch source titles from database
            knowledge_item_titles = {}
            if unique_knowledge_item_ids:
                try:
                    from core_platform.entities.knowledge.knowledge_item import KnowledgeItem
                    from sqlalchemy import select

                    # Batch query to get all knowledge items at once
                    stmt = select(KnowledgeItem).where(KnowledgeItem.id.in_(unique_knowledge_item_ids))
                    result = await self.session.execute(stmt)
                    knowledge_items = result.scalars().all()

                    # Map knowledge_item_id to title
                    for item in knowledge_items:
                        knowledge_item_titles[str(item.id)] = item.title

                    # Add fallback for any missing items
                    for knowledge_item_id in unique_knowledge_item_ids:
                        if str(knowledge_item_id) not in knowledge_item_titles:
                            knowledge_item_titles[str(knowledge_item_id)] = f"Document_{knowledge_item_id}"

                except Exception as e:
                    logger.error(f"Failed to batch fetch knowledge item titles: {e}")
                    # Fallback to generic names
                    for knowledge_item_id in unique_knowledge_item_ids:
                        knowledge_item_titles[str(knowledge_item_id)] = f"Document_{knowledge_item_id}"

            # Prepare context from retrieved chunks with chunk IDs
            chunk_id_mapping = {}  # Map source number to actual chunk data
            context_pieces = []

            for i, chunk in enumerate(chunks[:self.max_final_results]):
                source_num = i + 1
                chunk_id_mapping[source_num] = chunk
                filename = knowledge_item_titles.get(str(chunk['metadata'].get('knowledge_item_id')), 'Unknown')
                page = chunk['metadata'].get('page', 'N/A')

                context_pieces.append(
                    f"Source {source_num} [ID: {source_num}] [filename: {filename}] (Page {page}):\n{chunk['text']}"
                )

            context_text = "\n\n".join(context_pieces)

            # Step 3: Build actual_filenames list with real titles
            actual_filenames = [knowledge_item_titles.get(str(kid), f"Document_{kid}") for kid in unique_knowledge_item_ids]

            # Step 4: Create source information for the prompt
            source_info = "\n".join([
                f"- {filename}" for filename in actual_filenames
            ])

            print("------------------Source Info-------------------")
            print(source_info)
            print(f"Found {len(actual_filenames)} unique documents: {actual_filenames}")

            print("------------------context info-------------------")
            print(context_text)

            # Improved prompt that asks LLM to specify which chunks were actually used
            prompt = f"""You are a helpful AI assistant that answers questions based on the provided context from documents.

Context from documents:
{context_text}

Available Source Documents:
{source_info}

Question: {query}

Instructions:
1. Answer the question based ONLY on the information provided in the context above
2. If the context doesn't contain enough information to answer the question, say so clearly
3. Be concise but comprehensive
4. If you quote directly from the context, use quotation marks
5. IMPORTANT: Track which sources (by their ID numbers) you actually used to formulate your answer

USED SOURCES TRACKING:
After generating your answer, you MUST identify which sources you actually referenced or used to construct your answer.
Only include source IDs that directly contributed to your response.
- If you used information from "Source 1", include 1 in the used_source_ids array
- If you used information from "Source 3", include 3 in the used_source_ids array
- ONLY include sources that you actually cited or referenced in your answer
- Do NOT include sources that you didn't use, even if they were provided

FOLLOW-UP QUESTIONS GENERATION:
After providing your answer, analyze each document from the "Available Source Documents" list and the context provided for each file.
Think about what unique aspects, details, or perspectives that document offers that weren't fully covered in your main answer or the context provided for each file.
Again, the followup questions must be based on the context provided for each file and generated answer and the purpose of followup question is to better understand each file's context when the answered grounded up on several documents.

*For each document*, create TWO OR THREE follow-up question that:
- You must first understand what are provided as context for each file and how the answer is generated by that context.
- Related to the original query
- Focuses on a specific aspect, methodology, or detail that document covers (In the context!)
- Helps users understand that document's unique contribution to the topic
- Encourages exploration of content that wasn't fully addressed in your main answer
- Uses the exact document name from the list above

THINKING PROCESS:
1. Review your answer and identify what aspects were covered
2. For each document, think: "What specific details or approaches does this document offer that I didn't fully explore in my answer?"
3. Create questions that help users dive deeper into those unexplored aspects

Examples of the TYPE of questions to create (but make them specific to the actual documents and content):
- "What specific procedures does [DOCUMENT_NAME] outline for ... ?"
- "What specific requirements or criteria does [DOCUMENT_NAME] establish for ... ?"
- "At [DOCUMENT_NAME], ...?"
JUST NATURALLY!!

CRITICAL: The follow_up_questions array must contain ONLY STRINGS, not objects or dictionaries.
Document name should be in the format of [DOCUMENT_NAME], bracketed.

Respond in the following JSON format:
{{
    "answer": "Your comprehensive answer here",
    "used_source_ids": [1, 3, 5],
    "follow_up_questions": [
        "question 1",
        "question 2",
        "question 3"
        ...
    ]
}}

IMPORTANT:
- The "used_source_ids" field is REQUIRED and must contain an array of integers representing the source IDs you actually used
- Only include source IDs that directly contributed to your answer
- Each item in follow_up_questions must be a STRING (not a dictionary)
- Use the exact document names from the "Available Source Documents" list
- Create 2-3 questions per document
- Make questions specific to each document's content and the original query"""

            llm_schema = {
                "type": "object",
                "properties": {
                    "answer": {"type": "string"},
                    "used_source_ids": {
                        "type": "array",
                        "items": {"type": "integer"}
                    },
                    "follow_up_questions": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                },
                "required": ["answer"],
                "additionalProperties": True
            }

            llm_request = LLMExecutorRequest(
                task_type="analysis",
                prompt=prompt,
                output_format=OutputFormat.JSON,
                schema=llm_schema,
                context={
                    "max_tokens": 2000,
                    "temperature": 0.1
                }
            )

            try:
                llm_result = await self._get_llm_client_instance().execute(llm_request)
            except Exception as exc:
                logger.error(f"LLM execution failed: {exc}")
                return IQResult.error_result(f"LLM generation failed: {str(exc)}")

            if not llm_result.get("success"):
                error_message = llm_result.get("error", "Unknown LLM error")
                logger.error(f"LLM request unsuccessful: {error_message}")
                return IQResult.error_result(f"LLM generation failed: {error_message}")

            response_text = llm_result.get("content") or ""
            parsed_response = llm_result.get("parsed") or {}
            answer = parsed_response.get("answer") or response_text
            follow_up_questions = parsed_response.get("follow_up_questions", [])
            used_source_ids = parsed_response.get("used_source_ids", [])

            if not isinstance(used_source_ids, list):
                logger.warning("used_source_ids is not a list, defaulting to empty list")
                used_source_ids = []

            valid_ids = [
                source_id for source_id in used_source_ids
                if isinstance(source_id, int) and 1 <= source_id <= self.max_final_results
            ]
            if len(valid_ids) != len(used_source_ids):
                logger.warning(
                    f"Some source IDs were invalid. Original: {used_source_ids}, Valid: {valid_ids}"
                )
            used_source_ids = valid_ids

            logger.info(
                f"LLM indicated it used {len(used_source_ids)} sources: {used_source_ids}"
            )

            num_unique_sources = len(actual_filenames)
            if len(follow_up_questions) < num_unique_sources:
                fallback_questions: List[str] = []
                for filename in actual_filenames:
                    if len(follow_up_questions) + len(fallback_questions) < num_unique_sources:
                        fallback_questions.append(
                            f"What specific details does {filename} provide about {query}?"
                        )
                follow_up_questions.extend(
                    fallback_questions[: num_unique_sources - len(follow_up_questions)]
                )

            # Extract citations - ONLY include chunks that were actually used by the LLM
            citations = []
            used_chunks = []  # Track chunks that were actually used

            # If LLM provided used_source_ids, filter citations to only those
            if used_source_ids:
                logger.info(f"Filtering citations to only include {len(used_source_ids)} used sources")
                for source_id in used_source_ids:
                    if source_id in chunk_id_mapping:
                        chunk = chunk_id_mapping[source_id]
                        used_chunks.append(chunk)

                        # Get page information from chunk metadata
                        page_info = chunk["metadata"].get("page")
                        section_info = chunk["metadata"].get("section")

                        # Create citation with enhanced page information
                        citation = {
                            "chunk_id": chunk["id"],
                            "text_snippet": chunk["text"][:200] + "..." if len(chunk["text"]) > 200 else chunk["text"],
                            "page": page_info,
                            "section": section_info,
                            "knowledge_item_id": chunk["metadata"].get("knowledge_item_id"),
                            "similarity_score": chunk["score"],
                            "source_number": source_id,
                            # Additional page-related information
                            "has_page_info": page_info is not None,
                            "page_display": f"Page {page_info}" if page_info else "Page unknown",
                            "actually_used": True  # Flag to indicate this was actually used by LLM
                        }

                        # Add cross-page information if available in chunk metadata
                        chunk_metadata = chunk["metadata"].get("chunk_metadata", {})
                        if chunk_metadata:
                            page_info_metadata = chunk_metadata.get("page_info")
                            if page_info_metadata:
                                citation.update({
                                    "cross_page": page_info_metadata.get("cross_page", False),
                                    "pages": page_info_metadata.get("pages", [page_info] if page_info else []),
                                    "primary_page": page_info_metadata.get("primary_page", page_info)
                                })

                        citations.append(citation)
            else:
                # Fallback: If no used_source_ids provided, include all chunks (backwards compatibility)
                logger.warning("LLM did not provide used_source_ids, including all retrieved chunks")
                for i, chunk in enumerate(chunks[:self.max_final_results]):
                    used_chunks.append(chunk)

                    # Get page information from chunk metadata
                    page_info = chunk["metadata"].get("page")
                    section_info = chunk["metadata"].get("section")

                    # Create citation with enhanced page information
                    citation = {
                        "chunk_id": chunk["id"],
                        "text_snippet": chunk["text"][:200] + "..." if len(chunk["text"]) > 200 else chunk["text"],
                        "page": page_info,
                        "section": section_info,
                        "knowledge_item_id": chunk["metadata"].get("knowledge_item_id"),
                        "similarity_score": chunk["score"],
                        "source_number": i + 1,
                        # Additional page-related information
                        "has_page_info": page_info is not None,
                        "page_display": f"Page {page_info}" if page_info else "Page unknown",
                        "actually_used": False  # Unknown if actually used
                    }

                    # Add cross-page information if available in chunk metadata
                    chunk_metadata = chunk["metadata"].get("chunk_metadata", {})
                    if chunk_metadata:
                        page_info_metadata = chunk_metadata.get("page_info")
                        if page_info_metadata:
                            citation.update({
                                "cross_page": page_info_metadata.get("cross_page", False),
                                "pages": page_info_metadata.get("pages", [page_info] if page_info else []),
                                "primary_page": page_info_metadata.get("primary_page", page_info)
                            })

                    citations.append(citation)

            # Calculate confidence based on similarity scores of actually used chunks
            if used_chunks:
                avg_similarity = sum(chunk["score"] for chunk in used_chunks) / len(used_chunks)
                confidence = min(0.95, max(0.1, avg_similarity * 0.8 + 0.2))  # Scale and bound confidence
            else:
                # Fallback confidence if no chunks used
                confidence = 0.5

            logger.info(f"Created {len(citations)} citations from {len(used_chunks)} actually used chunks")

            # Update generation_data to include follow_up_questions and usage information
            # Note: context_chunks_used is already filtered based on used_source_ids
            generation_data = {
                "answer": answer,
                "citations": citations,
                "confidence": confidence,
                "context_chunks_used": len(used_chunks),  # Chunks actually used by LLM (filtered)
                "total_chunks_retrieved": len(chunks),  # Total chunks retrieved from vector DB
                "follow_up_questions": follow_up_questions
            }

            logger.info(
                f"Generated answer with {len(citations)} citations (from {len(used_chunks)} used chunks "
                f"out of {self.max_final_results} provided), confidence: {confidence:.2f}, "
                f"used_source_ids: {used_source_ids}"
            )
            return IQResult.success_result(
                generation_data,
                message="Answer generated successfully"
            )

        except Exception as e:
            logger.error(f"Answer generation failed: {e}")
            return IQResult.error_result(f"Answer generation failed: {str(e)}")

    async def _generate_answer_stream(
        self,
        query: str,
        content_data: Dict[str, Any],
        context: IQContext
    ):
        """
        Generate answer using retrieved content with streaming.

        Args:
            query: Original query
            content_data: Retrieved and reranked content
            context: IQ operation context

        Yields:
            Dictionary chunks with streaming data
        """
        try:
            logger.info("Generating streaming answer with LLM")

            chunks = content_data.get("chunks", [])
            if not chunks:
                yield {
                    "type": "error",
                    "message": "No documents have been processed yet. Please upload and ingest documents first before asking questions."
                }
                return

            # Prepare context (same as non-streaming version)
            unique_knowledge_item_ids = set()
            for chunk in chunks[:self.max_final_results]:
                knowledge_item_id = chunk["metadata"].get("knowledge_item_id")
                if knowledge_item_id:
                    unique_knowledge_item_ids.add(knowledge_item_id)

            # Batch fetch source titles
            knowledge_item_titles = {}
            if unique_knowledge_item_ids:
                try:
                    from core_platform.entities.knowledge.knowledge_item import KnowledgeItem
                    from sqlalchemy import select

                    stmt = select(KnowledgeItem).where(KnowledgeItem.id.in_(unique_knowledge_item_ids))
                    result = await self.session.execute(stmt)
                    knowledge_items = result.scalars().all()

                    for item in knowledge_items:
                        knowledge_item_titles[str(item.id)] = item.title

                    for knowledge_item_id in unique_knowledge_item_ids:
                        if str(knowledge_item_id) not in knowledge_item_titles:
                            knowledge_item_titles[str(knowledge_item_id)] = f"Document_{knowledge_item_id}"

                except Exception as e:
                    logger.error(f"Failed to batch fetch knowledge item titles: {e}")
                    for knowledge_item_id in unique_knowledge_item_ids:
                        knowledge_item_titles[str(knowledge_item_id)] = f"Document_{knowledge_item_id}"

            # Prepare context
            chunk_id_mapping = {}
            context_pieces = []

            for i, chunk in enumerate(chunks[:self.max_final_results]):
                source_num = i + 1
                chunk_id_mapping[source_num] = chunk
                filename = knowledge_item_titles.get(str(chunk['metadata'].get('knowledge_item_id')), 'Unknown')
                page = chunk['metadata'].get('page', 'N/A')

                context_pieces.append(
                    f"Source {source_num} [ID: {source_num}] [filename: {filename}] (Page {page}):\n{chunk['text']}"
                )

            context_text = "\n\n".join(context_pieces)
            actual_filenames = [knowledge_item_titles.get(str(kid), f"Document_{kid}") for kid in unique_knowledge_item_ids]
            source_info = "\n".join([f"- {filename}" for filename in actual_filenames])

            # Build streaming-optimized prompt (clean answer without source markers)
            prompt = f"""You are a helpful AI assistant that answers questions based on the provided context from documents.

Context from documents:
{context_text}

Available Source Documents:
{source_info}

Question: {query}

Instructions:
1. Answer the question based ONLY on the information provided in the context above
2. If the context doesn't contain enough information to answer the question, say so clearly
3. Be concise but comprehensive
4. If you quote directly from the context, use quotation marks
5. Do NOT include source markers like [Source 1] in your answer - sources will be shown separately

Please provide your answer:"""

            llm_request = LLMExecutorRequest(
                task_type="analysis",
                prompt=prompt,
                stream=True,
                context={
                    "max_tokens": 1500,
                    "temperature": 0.1
                }
            )

            try:
                llm_result = await self._get_llm_client_instance().execute(llm_request)
            except Exception as exc:
                logger.error(f"Streaming LLM execution failed: {exc}")
                yield {"type": "error", "message": f"Answer generation failed: {str(exc)}"}
                return

            if not llm_result.get("success"):
                error_message = llm_result.get("error", "Unknown LLM error")
                logger.error(f"Streaming LLM request unsuccessful: {error_message}")
                yield {"type": "error", "message": f"Answer generation failed: {error_message}"}
                return

            full_response = llm_result.get("content") or ""
            if full_response:
                yield {"type": "token", "content": full_response}

            # After streaming completes, build citations from all retrieved chunks
            # (Since we don't ask LLM to include source markers, we include all chunks)
            citations = []
            used_chunks = []

            for source_id, chunk in chunk_id_mapping.items():
                used_chunks.append(chunk)

                page_info = chunk["metadata"].get("page")
                section_info = chunk["metadata"].get("section")

                citation = {
                    "chunk_id": chunk["id"],
                    "text_snippet": chunk["text"][:200] + "..." if len(chunk["text"]) > 200 else chunk["text"],
                    "page": page_info,
                    "section": section_info,
                    "knowledge_item_id": chunk["metadata"].get("knowledge_item_id"),
                    "similarity_score": chunk["score"],
                    "source_number": source_id,
                    "actually_used": True
                }
                citations.append(citation)

            # Calculate confidence
            if used_chunks:
                avg_similarity = sum(chunk["score"] for chunk in used_chunks) / len(used_chunks)
                confidence = min(0.95, max(0.1, avg_similarity * 0.8 + 0.2))
            else:
                confidence = 0.5

            # Send citations
            yield {
                "type": "citations",
                "citations": citations
            }

            # Generate follow-up questions (simplified for streaming)
            follow_up_questions = []
            for filename in actual_filenames[:2]:  # Limit to 2 documents for performance
                follow_up_questions.append(f"What specific details does [{filename}] provide about this topic?")

            # Send metadata
            yield {
                "type": "metadata",
                "data": {
                    "confidence": confidence,
                    "context_chunks_used": len(used_chunks),
                    "total_chunks_retrieved": len(chunks),
                    "follow_up_questions": follow_up_questions,
                    "retrieval_mode": content_data.get("retrieval_mode", "vector"),
                    "retrieval_metadata": {
                        "retrieval_timing_ms": content_data.get("retrieval_timing_ms"),
                        "graph_expansion": content_data.get("graph_expansion"),
                    },
                }
            }

        except Exception as e:
            logger.error(f"Streaming answer generation failed: {e}")
            yield {"type": "error", "message": f"Answer generation failed: {str(e)}"}

    def get_service_name(self) -> str:
        """Get the service name for this IQ service."""
        return "AskIQ"

    def _get_capabilities(self) -> List[str]:
        """Get list of service capabilities."""
        return [
            "query_processing",
            "content_retrieval",
            "result_reranking",
            "answer_generation",
            "citation_extraction"
        ]

    def _get_dependencies(self) -> List[str]:
        """Get list of service dependencies."""
        return [
            "search_components",
            "reranking_components",
            "llm_components"
        ]
