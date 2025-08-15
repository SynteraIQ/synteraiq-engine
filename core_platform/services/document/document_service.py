# core_platform/services/document/document_service.py
"""
Document Service - Handles document processing operations.

This is a clean service layer for document operations,
not a pipeline or orchestrator.
"""

import logging
import hashlib
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime

# Parsers
from rag.ingestion.parsers.pdf_parser import PDFParser
from rag.ingestion.parsers.doc_parser import DocParser
from rag.ingestion.parsers.spreadsheet_parser import SpreadsheetParser

# Chunkers
from rag.ingestion.chunkers.adaptive_chunker import AdaptiveChunker, AdaptiveChunkerConfig
from rag.ingestion.chunkers.base_chunker import Chunk, BaseChunker

# Vector Store
from rag.vectorstore.providers.enhanced_chromadb_store import (
    EnhancedChromaDBStore,
    ChromaDBConfig
)
from rag.vectorstore.base_store import VectorRecord, EmbeddingModel

logger = logging.getLogger(__name__)


@dataclass
class ProcessedDocument:
    """Result of document processing"""
    document_id: str
    filename: str
    file_type: str
    blocks: List[Any]
    chunks: List[Chunk]
    metadata: Dict[str, Any]
    processing_time: float
    
    @property
    def chunk_count(self) -> int:
        return len(self.chunks)
    
    @property
    def has_financial_content(self) -> bool:
        return any(c.metadata.is_financial for c in self.chunks)
    
    @property
    def has_tables(self) -> bool:
        return any(c.metadata.contains_table for c in self.chunks)


class DocumentService:
    """
    Service for document processing operations.
    
    Provides:
    - Document parsing
    - Text chunking
    - Vector storage
    - Document retrieval
    """
    
    def __init__(self, 
                 vector_store: Optional[EnhancedChromaDBStore] = None,
                 chunker: Optional[BaseChunker] = None):
        """
        Initialize document service.
        
        Args:
            vector_store: Optional vector store instance
            chunker: Optional chunker instance
        """
        # Initialize parsers
        self.parsers = {
            '.pdf': PDFParser(),
            '.docx': DocParser(),
            '.doc': DocParser(),
            '.xlsx': SpreadsheetParser(),
            '.xls': SpreadsheetParser(),
            '.txt': None  # Handle raw text directly
        }
        
        # Initialize chunker
        self.chunker = chunker or AdaptiveChunker(
            AdaptiveChunkerConfig(
                max_tokens=512,
                min_tokens=100,
                group_financial_sections=True
            )
        )
        
        # Initialize vector store if not provided
        if vector_store:
            self.vector_store = vector_store
        else:
            embedder = EmbeddingModel("sentence-transformers/all-MiniLM-L6-v2")
            self.vector_store = EnhancedChromaDBStore(
                embedder,
                ChromaDBConfig(
                    collection_name="documents",
                    persist_directory="./data/vectors",
                    enable_caching=True
                )
            )
        
        logger.info("Initialized document service")
    
    async def process_file(self, 
                          file_path: str,
                          metadata: Optional[Dict[str, Any]] = None) -> ProcessedDocument:
        """
        Process a document file.
        
        Args:
            file_path: Path to document
            metadata: Optional metadata
            
        Returns:
            ProcessedDocument with parsed and chunked content
        """
        start_time = datetime.now()
        metadata = metadata or {}
        
        # Generate document ID
        doc_id = self._generate_document_id(file_path)
        
        # Get file info
        path = Path(file_path)
        filename = path.name
        file_type = path.suffix.lower()
        
        # Parse document
        logger.info(f"Parsing document: {filename}")
        blocks = await self._parse_document(file_path, file_type)
        
        # Chunk content
        logger.info(f"Chunking {len(blocks)} blocks")
        chunks = self.chunker.chunk(blocks)
        
        # Calculate processing time
        processing_time = (datetime.now() - start_time).total_seconds()
        
        return ProcessedDocument(
            document_id=doc_id,
            filename=filename,
            file_type=file_type,
            blocks=blocks,
            chunks=chunks,
            metadata={
                **metadata,
                "file_size": path.stat().st_size,
                "parsed_at": datetime.now().isoformat()
            },
            processing_time=processing_time
        )
    
    async def store_document(self, 
                           document: ProcessedDocument,
                           additional_metadata: Optional[Dict[str, Any]] = None) -> int:
        """
        Store processed document in vector database.
        
        Args:
            document: Processed document
            additional_metadata: Extra metadata to store
            
        Returns:
            Number of vectors stored
        """
        metadata = {
            **document.metadata,
            **(additional_metadata or {}),
            "document_id": document.document_id,
            "filename": document.filename
        }
        
        # Create vector records
        records = []
        for chunk in document.chunks:
            record = VectorRecord(
                id=f"{document.document_id}_{chunk.metadata.chunk_id}",
                text=chunk.text,
                metadata={
                    **chunk.metadata.__dict__,
                    **metadata
                }
            )
            records.append(record)
        
        # Store in vector database
        self.vector_store.add(records)
        logger.info(f"Stored {len(records)} vectors for document {document.document_id}")
        
        return len(records)
    
    async def search(self, 
                    query: str,
                    top_k: int = 5,
                    filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """
        Search for relevant document chunks.
        
        Args:
            query: Search query
            top_k: Number of results
            filters: Optional metadata filters
            
        Returns:
            List of search results
        """
        results = self.vector_store.query(
            [query],
            top_k=top_k,
            filters=filters,
            hybrid=True
        )
        
        # Format results
        formatted = []
        for result_list in results:
            for record, score in result_list:
                formatted.append({
                    "text": record.text,
                    "score": score,
                    "metadata": record.metadata,
                    "document_id": record.metadata.get("document_id"),
                    "filename": record.metadata.get("filename")
                })
        
        return formatted
    
    async def get_similar_documents(self, 
                                   document: ProcessedDocument,
                                   top_k: int = 5) -> List[Dict[str, Any]]:
        """
        Find documents similar to the given document.
        
        Args:
            document: Reference document
            top_k: Number of similar documents
            
        Returns:
            List of similar documents
        """
        # Use first chunk as query
        if not document.chunks:
            return []
        
        query_text = document.chunks[0].text[:500]  # First 500 chars
        
        # Search with document exclusion filter
        results = await self.search(
            query_text,
            top_k=top_k + 1,  # Get extra to exclude self
            filters={"document_id": {"$ne": document.document_id}}
        )
        
        # Group by document
        doc_scores = {}
        for result in results:
            doc_id = result["document_id"]
            if doc_id not in doc_scores:
                doc_scores[doc_id] = {
                    "document_id": doc_id,
                    "filename": result["filename"],
                    "max_score": result["score"],
                    "metadata": result["metadata"]
                }
            else:
                doc_scores[doc_id]["max_score"] = max(
                    doc_scores[doc_id]["max_score"],
                    result["score"]
                )
        
        # Sort by score and return top-k
        sorted_docs = sorted(
            doc_scores.values(),
            key=lambda x: x["max_score"],
            reverse=True
        )
        
        return sorted_docs[:top_k]
    
    async def _parse_document(self, file_path: str, file_type: str) -> List[Any]:
        """Parse document based on file type"""
        parser = self.parsers.get(file_type)
        
        if parser is None:
            # Handle raw text
            if file_type == '.txt':
                with open(file_path, 'r', encoding='utf-8') as f:
                    text = f.read()
                return [{"content": text, "type": "text"}]
            else:
                raise ValueError(f"Unsupported file type: {file_type}")
        
        # Parse with appropriate parser
        return await parser.parse(file_path)
    
    def _generate_document_id(self, file_path: str) -> str:
        """Generate unique document ID"""
        # Use file path and timestamp for uniqueness
        content = f"{file_path}_{datetime.now().isoformat()}"
        return hashlib.md5(content.encode()).hexdigest()[:16]
    
    def chunk_text(self, text: str, max_tokens: int = 512) -> List[str]:
        """
        Utility method to chunk raw text.
        
        Args:
            text: Text to chunk
            max_tokens: Maximum tokens per chunk
            
        Returns:
            List of text chunks
        """
        # Simple chunking for raw text
        words = text.split()
        chunks = []
        current_chunk = []
        current_length = 0
        
        for word in words:
            word_length = len(word) // 4  # Rough token estimate
            
            if current_length + word_length > max_tokens and current_chunk:
                chunks.append(' '.join(current_chunk))
                current_chunk = [word]
                current_length = word_length
            else:
                current_chunk.append(word)
                current_length += word_length
        
        if current_chunk:
            chunks.append(' '.join(current_chunk))
        
        return chunks
    
    async def delete_document(self, document_id: str) -> bool:
        """
        Delete a document from vector store.
        
        Args:
            document_id: Document ID to delete
            
        Returns:
            True if deleted successfully
        """
        try:
            # Find all vectors for this document
            results = await self.search(
                "",  # Empty query
                top_k=1000,  # Get all
                filters={"document_id": document_id}
            )
            
            # Extract vector IDs
            vector_ids = [r["metadata"].get("id") for r in results if r["metadata"].get("id")]
            
            if vector_ids:
                self.vector_store.delete(vector_ids)
                logger.info(f"Deleted {len(vector_ids)} vectors for document {document_id}")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete document {document_id}: {e}")
            return False
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get document service statistics"""
        return {
            "total_documents": self.vector_store.count(),
            "vector_store_metrics": self.vector_store.get_metrics(),
            "supported_formats": list(self.parsers.keys())
        }


# Singleton instance
_document_service: Optional[DocumentService] = None


def get_document_service() -> DocumentService:
    """Get or create document service instance"""
    global _document_service
    
    if _document_service is None:
        _document_service = DocumentService()
    
    return _document_service