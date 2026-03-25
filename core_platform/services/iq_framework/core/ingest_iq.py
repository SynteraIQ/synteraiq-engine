"""
IngestIQ - Base Ingestion Service

Handles the ingestion pipeline: parse → chunk → embed → index.
This is a modular service that can be composed with other IQ services.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..base.base_iq_service import BaseIQService
from ..base.iq_service_protocols import IQResult, IQContext, IngestInput, IngestOutput
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class IngestIQ(BaseIQService):
    """
    Base ingestion service for processing documents and content.
    
    Capabilities:
    - Document parsing (PDF, Word, text)
    - Content chunking (semantic, layout-aware)
    - Vector embedding generation
    - Search index updates
    
    This service is designed to be modular and composable.
    """
    
    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None,
        chunking_strategy: str = "semantic",
        embedding_model: str = "text-embedding-ada-002"
    ):
        super().__init__(session, current_user_id, request_id, session_id)
        self.chunking_strategy = chunking_strategy
        self.embedding_model = embedding_model
    
    async def process(
        self, 
        input_data: IngestInput, 
        context: IQContext
    ) -> IQResult[IngestOutput]:
        """
        Process ingestion pipeline.
        
        Args:
            input_data: IngestInput with source URI and metadata
            context: IQ operation context
            
        Returns:
            IQResult with IngestOutput containing processing results
        """
        try:
            logger.info(f"Starting ingestion for {input_data.source_uri}")
            
            # Step 1: Parse content
            parse_result = await self._parse_content(input_data, context)
            if not parse_result.success:
                return IQResult.error_result(f"Parsing failed: {parse_result.message}")
            
            # Step 2: Chunk content
            if not parse_result.data:
                return IQResult.error_result("No parsed data available for chunking")
            chunk_result = await self._chunk_content(parse_result.data, context)
            if not chunk_result.success:
                return IQResult.error_result(f"Chunking failed: {chunk_result.message}")
            
            # Step 3: Generate embeddings
            if not chunk_result.data:
                return IQResult.error_result("No chunked data available for embedding")
            embed_result = await self._generate_embeddings(chunk_result.data, context)
            if not embed_result.success:
                return IQResult.error_result(f"Embedding failed: {embed_result.message}")
            
            # Step 4: Update search index
            if not embed_result.data:
                return IQResult.error_result("No embedding data available for indexing")
            index_result = await self._update_search_index(embed_result.data, context)
            if not index_result.success:
                return IQResult.error_result(f"Indexing failed: {index_result.message}")
            
            # Create output
            output = IngestOutput(
                item_id=UUID("00000000-0000-0000-0000-000000000000"),  # TODO: Get from actual processing
                status="completed",
                chunks_created=chunk_result.metadata.get("chunks_created", 0) if chunk_result.metadata else 0,
                processing_time_ms=self._calculate_processing_time()
            )
            
            logger.info(f"Completed ingestion for {input_data.source_uri}")
            return IQResult.success_result(
                output,
                message="Ingestion completed successfully",
                metadata={
                    "chunks_created": output.chunks_created,
                    "embedding_model": self.embedding_model,
                    "chunking_strategy": self.chunking_strategy
                }
            )
            
        except Exception as e:
            logger.error(f"Error in ingestion: {e}")
            return IQResult.error_result(f"Ingestion failed: {str(e)}")
    
    async def _parse_content(
        self, 
        input_data: IngestInput, 
        context: IQContext
    ) -> IQResult[Dict[str, Any]]:
        """
        Parse content from source using parsing components.
        
        Args:
            input_data: IngestInput with source information
            context: IQ operation context
            
        Returns:
            IQResult with parsed content data
        """
        try:
            logger.info(f"Parsing content from {input_data.source_uri}")
            
            # Import parsing components
            from core_platform.services.iq_framework.components import ParserFactory, StorageFactory
            from core_platform.entities.knowledge.content_blob import ContentBlob
            from core_platform.entities.enums import ContentBlobKind
            
            # Get storage instance and retrieve file content
            s3_cfg: Dict[str, Any] = {}
            if context.account_id:
                s3_cfg["account_id"] = str(context.account_id)
            if context.workspace_id:
                s3_cfg["workspace_id"] = context.workspace_id
            storage = StorageFactory.create_storage("s3", s3_cfg)
            if not storage:
                return IQResult.error_result("Failed to create storage instance")
            
            # Extract S3 key from URI
            if not input_data.source_uri.startswith("s3://"):
                return IQResult.error_result(f"Unsupported source URI format: {input_data.source_uri}")
            
            parts = input_data.source_uri.replace("s3://", "").split("/", 1)
            if len(parts) <= 1:
                return IQResult.error_result(f"Invalid S3 URI format: {input_data.source_uri}")
            
            s3_key = parts[1]
            
            # Retrieve file from S3 (account-level uses path segment "account")
            storage_result = await storage.retrieve_file(s3_key, context.workspace_id)
            if not storage_result.success:
                return IQResult.error_result(f"Failed to retrieve file from S3: {storage_result.error}")
            
            # Get file content from storage result metadata
            file_content = storage_result.metadata.get('file_content')
            if not file_content:
                return IQResult.error_result("Storage result does not contain file content")
            
            # Document id (async pipeline sets IQContext.session_id to doc UUID string)
            if not context.session_id:
                return IQResult.error_result("session_id (document id) is required for parsing")
            try:
                doc_id_ctx = UUID(context.session_id)
            except ValueError:
                return IQResult.error_result("Invalid session_id for document context")
            
            # ContentBlob is persisted metadata; parsers read in-memory bytes from .content_data
            # (not a SQLAlchemy column — set after construction).
            content_blob = ContentBlob(
                knowledge_item_id=doc_id_ctx,
                kind=ContentBlobKind.RAW.value,
                mime_type=input_data.content_type,
                bytes_size=len(file_content),
            )
            content_blob.content_data = file_content
            
            # Determine parser type based on content type
            parser_type = self._get_parser_type(input_data.content_type)
            parser = ParserFactory.create_parser(parser_type)
            
            if not parser:
                return IQResult.error_result(f"No parser available for content type: {input_data.content_type}")
            
            # Parse content
            parse_result = await parser.parse(content_blob, input_data.metadata or {})
            
            if not parse_result.success:
                return IQResult.error_result(f"Parsing failed: {parse_result.error}")
            
            parsed_data = {
                "content": parse_result.content,
                "pages": parse_result.content.pages if parse_result.content else [],
                "sections": parse_result.content.sections if parse_result.content else [],
                "metadata": {**(input_data.metadata or {}), **parse_result.metadata}
            }
            
            return IQResult.success_result(
                parsed_data,
                message="Content parsed successfully"
            )
            
        except Exception as e:
            return IQResult.error_result(f"Content parsing failed: {str(e)}")
    
    def _get_parser_type(self, content_type: str) -> str:
        """Determine parser type from content type."""
        if content_type == "application/pdf":
            return "pdf"
        elif content_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            return "word"
        elif content_type in ["text/plain", "text/markdown"]:
            return "text"
        else:
            return "text"  # Default fallback
    
    async def _chunk_content(
        self, 
        parsed_data: Dict[str, Any], 
        context: IQContext
    ) -> IQResult[Dict[str, Any]]:
        """
        Chunk parsed content using chunking components.
        
        Args:
            parsed_data: Parsed content data
            context: IQ operation context
            
        Returns:
            IQResult with chunked content data
        """
        try:
            logger.info(f"Chunking content using {self.chunking_strategy} strategy")
            
            # Import chunking components
            from core_platform.services.iq_framework.components import ChunkerFactory
            
            # Create chunker based on strategy
            chunker = ChunkerFactory.create_chunker(self.chunking_strategy)
            
            if not chunker:
                return IQResult.error_result(f"No chunker available for strategy: {self.chunking_strategy}")
            
            # Chunk content
            # Use the real document ID from context.session_id
            from core_platform.entities.knowledge.knowledge_item import KnowledgeItem
            doc_id = UUID(context.session_id) if context.session_id else UUID("00000000-0000-0000-0000-000000000000")
            
            # Create a minimal knowledge item with the real ID for chunking
            knowledge_item = KnowledgeItem(
                id=doc_id,
                workspace_id=context.workspace_id,
                title="Document",  # Will be updated later
                type="document"
            )
            
            chunk_result = await chunker.chunk(
                knowledge_item,
                parsed_data["content"].text,
                None  # Use default chunking options
            )
            
            if not chunk_result.success:
                return IQResult.error_result(f"Chunking failed: {chunk_result.error}")
            
            chunked_data = {
                "chunks": chunk_result.chunks,
                "chunking_strategy": self.chunking_strategy,
                "total_chunks": len(chunk_result.chunks)
            }
            
            return IQResult.success_result(
                chunked_data,
                message="Content chunked successfully",
                metadata={"chunks_created": len(chunk_result.chunks)}
            )
            
        except Exception as e:
            return IQResult.error_result(f"Content chunking failed: {str(e)}")
    
    async def _generate_embeddings(
        self, 
        chunked_data: Dict[str, Any], 
        context: IQContext
    ) -> IQResult[Dict[str, Any]]:
        """
        Generate embeddings for chunks using embedding components.
        
        Args:
            chunked_data: Chunked content data
            context: IQ operation context
            
        Returns:
            IQResult with embedding data
        """
        try:
            logger.info(f"Generating embeddings using {self.embedding_model}")
            
            # Import embedding components
            from core_platform.services.iq_framework.components import EmbedderFactory
            
            # Create embedder based on model
            embedder = EmbedderFactory.create_embedder_by_model(self.embedding_model)
            
            if not embedder:
                return IQResult.error_result(f"No embedder available for model: {self.embedding_model}")
            
            # Generate embeddings for chunks
            chunks = chunked_data.get("chunks", [])
            # Chunks are Chunk entities, access fields directly
            chunk_texts = [chunk.text if hasattr(chunk, 'text') else chunk.get("text", "") for chunk in chunks]
            
            embed_result = await embedder.embed_batch(chunk_texts)
            
            if not embed_result.success:
                return IQResult.error_result(f"Embedding generation failed: {embed_result.error}")
            
            # Combine chunks with embeddings - preserve page numbers!
            embeddings = []
            for i, (chunk, embedding) in enumerate(zip(chunks, embed_result.embeddings)):
                # Handle both Chunk entities and dict chunks
                if hasattr(chunk, 'id'):  # Chunk entity
                    embeddings.append({
                        "chunk_id": str(chunk.id),
                        "text": chunk.text,
                        "vector": embedding,
                        "metadata": {
                            "page": chunk.page,  # ← Page number preserved!
                            "section": chunk.section,
                            "chunk_index": chunk.chunk_index,
                            "chunk_metadata": chunk.chunk_metadata or {}
                        }
                    })
                else:  # Dict chunk (fallback)
                    embeddings.append({
                        "chunk_id": chunk.get("id", f"chunk_{i}"),
                        "text": chunk.get("text", ""),
                        "vector": embedding,
                        "metadata": chunk.get("metadata", {})
                    })
            
            embedding_data = {
                "embeddings": embeddings,
                "model": self.embedding_model,
                "dimension": len(embed_result.embeddings[0]) if embed_result.embeddings else 0
            }
            
            return IQResult.success_result(
                embedding_data,
                message="Embeddings generated successfully"
            )
            
        except Exception as e:
            return IQResult.error_result(f"Embedding generation failed: {str(e)}")
    
    async def _update_search_index(
        self, 
        embedding_data: Dict[str, Any], 
        context: IQContext
    ) -> IQResult[Dict[str, Any]]:
        """
        Update search index with embeddings using indexing components.
        
        Args:
            embedding_data: Embedding data
            context: IQ operation context
            
        Returns:
            IQResult with indexing results
        """
        try:
            logger.info("Updating search index")
            
            # Import indexing components
            from core_platform.services.iq_framework.components import IndexerFactory
            
            # Create hybrid indexer for both vector and text search
            indexer = IndexerFactory.create_indexer_by_requirements({
                "vector_search": True,
                "text_search": True
            })
            
            if not indexer:
                return IQResult.error_result("No suitable indexer available")
            
            # Convert embeddings to chunks for indexing
            embeddings = embedding_data.get("embeddings", [])
            chunks = []
            
            for embedding_data_item in embeddings:
                # Extract metadata with page and section
                metadata = embedding_data_item.get("metadata", {})
                
                # Create chunk object for indexing with page info preserved
                chunk_data = {
                    "id": embedding_data_item["chunk_id"],
                    "text": embedding_data_item["text"],
                    "embedding_vector": embedding_data_item["vector"],
                    "page": metadata.get("page"),  # ← Extract page from metadata
                    "section": metadata.get("section"),  # ← Extract section from metadata
                    "chunk_index": metadata.get("chunk_index"),
                    "chunk_metadata": metadata.get("chunk_metadata", {}),
                    "metadata": metadata  # Keep full metadata too
                }
                chunks.append(chunk_data)
            
            # Index chunks
            index_result = await indexer.index_chunks(chunks)
            
            if not index_result.success:
                return IQResult.error_result(f"Indexing failed: {index_result.error}")
            
            index_data = {
                "indexed_chunks": index_result.indexed_count,
                "index_status": "updated",
                "indexer_type": indexer.get_indexer_type()
            }
            
            return IQResult.success_result(
                index_data,
                message="Search index updated successfully"
            )
            
        except Exception as e:
            return IQResult.error_result(f"Index update failed: {str(e)}")
    
    def get_service_name(self) -> str:
        """Get the service name for this IQ service."""
        return "IngestIQ"
    
    def _get_capabilities(self) -> List[str]:
        """Get list of service capabilities."""
        return [
            "content_parsing",
            "content_chunking", 
            "embedding_generation",
            "search_indexing"
        ]
    
    def _get_dependencies(self) -> List[str]:
        """Get list of service dependencies."""
        return [
            "parsing_components",
            "chunking_components",
            "embedding_components", 
            "indexing_components"
        ]
