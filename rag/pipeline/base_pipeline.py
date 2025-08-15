# rag/pipeline/base_pipeline.py
"""
Base RAG Pipeline - Generic document processing pipeline.

This is the foundation for ALL document processing pipelines,
not specific to any domain (CapEx, HR, Legal, etc.).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol
import logging

from ..ingestion.parsers.base import BaseParser
from ..ingestion.chunkers.base_chunker import BaseChunker, Chunk
from ..vectorstore.base_store import BaseVectorStore, VectorRecord
from ..retrieval.retrievers.base_retriever import BaseRetriever

logger = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    """Generic result from any RAG pipeline"""
    success: bool
    chunks: List[Chunk]
    vectors_stored: int
    metadata: Dict[str, Any]
    errors: List[str] = None


class DocumentProcessor(Protocol):
    """Protocol for document processors"""
    async def process(self, file_path: str) -> List[Any]: ...


class BaseRAGPipeline(ABC):
    """
    Abstract base class for all RAG pipelines.
    
    Provides the fundamental RAG operations:
    1. Parse documents
    2. Chunk content
    3. Generate embeddings
    4. Store in vector database
    5. Enable retrieval
    
    Subclasses implement domain-specific logic.
    """
    
    def __init__(self,
                 parser: BaseParser,
                 chunker: BaseChunker,
                 vector_store: BaseVectorStore,
                 retriever: BaseRetriever):
        """
        Initialize base pipeline with core components.
        
        Args:
            parser: Document parser
            chunker: Text chunker
            vector_store: Vector storage
            retriever: Document retriever
        """
        self.parser = parser
        self.chunker = chunker
        self.vector_store = vector_store
        self.retriever = retriever
        
    async def ingest_document(self, 
                             file_path: str,
                             metadata: Optional[Dict] = None) -> PipelineResult:
        """
        Core RAG ingestion: Parse → Chunk → Embed → Store.
        
        This is the foundation of ALL RAG pipelines.
        
        Args:
            file_path: Path to document
            metadata: Optional metadata
            
        Returns:
            PipelineResult with ingestion details
        """
        metadata = metadata or {}
        errors = []
        
        try:
            # Step 1: Parse document
            logger.info(f"Parsing document: {file_path}")
            blocks = await self.parser.parse(file_path)
            
            if not blocks:
                raise ValueError("No content extracted from document")
            
            # Step 2: Chunk blocks
            logger.info(f"Chunking {len(blocks)} blocks")
            chunks = self.chunker.chunk(blocks)
            
            # Step 3: Create vector records
            records = self._create_vector_records(chunks, metadata)
            
            # Step 4: Store in vector database
            logger.info(f"Storing {len(records)} vectors")
            self.vector_store.add(records)
            
            return PipelineResult(
                success=True,
                chunks=chunks,
                vectors_stored=len(records),
                metadata={
                    "file_path": file_path,
                    "blocks_parsed": len(blocks),
                    "chunks_created": len(chunks)
                }
            )
            
        except Exception as e:
            logger.error(f"Ingestion failed: {e}")
            errors.append(str(e))
            
            return PipelineResult(
                success=False,
                chunks=[],
                vectors_stored=0,
                metadata={"file_path": file_path},
                errors=errors
            )
    
    async def search(self, 
                    query: str,
                    top_k: int = 5,
                    filters: Optional[Dict] = None) -> List[Dict]:
        """
        Search the vector store for relevant content.
        
        Args:
            query: Search query
            top_k: Number of results
            filters: Optional filters
            
        Returns:
            Search results
        """
        from ..retrieval.retrievers.base_retriever import Query
        
        search_query = Query(
            text=query,
            top_k=top_k,
            filters=filters
        )
        
        results = self.retriever.retrieve(search_query)
        
        return [
            {
                "text": chunk.text,
                "score": chunk.score,
                "metadata": chunk.metadata
            }
            for chunk in results
        ]
    
    def _create_vector_records(self, 
                              chunks: List[Chunk],
                              metadata: Dict) -> List[VectorRecord]:
        """
        Convert chunks to vector records.
        
        Args:
            chunks: Document chunks
            metadata: Additional metadata
            
        Returns:
            List of vector records
        """
        records = []
        
        for chunk in chunks:
            record = VectorRecord(
                id=chunk.metadata.chunk_id,
                text=chunk.text,
                metadata={
                    **chunk.metadata.__dict__,
                    **metadata
                }
            )
            records.append(record)
        
        return records
    
    @abstractmethod
    async def process(self, file_path: str, **kwargs) -> Any:
        """
        Domain-specific processing logic.
        
        Subclasses implement their specific workflows here.
        """
        pass


class GenericRAGPipeline(BaseRAGPipeline):
    """
    Generic RAG pipeline for any document type.
    
    Simply ingests and indexes documents without domain logic.
    """
    
    async def process(self, file_path: str, **kwargs) -> PipelineResult:
        """
        Generic processing - just ingest and index.
        
        Args:
            file_path: Path to document
            **kwargs: Additional arguments
            
        Returns:
            Ingestion result
        """
        return await self.ingest_document(file_path, kwargs.get("metadata"))