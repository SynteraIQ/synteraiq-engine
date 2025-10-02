"""
Base Indexer - Abstract base class for search indexing.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import UUID
from datetime import datetime, timezone
import logging

from core_platform.entities.knowledge.chunk import Chunk

logger = logging.getLogger(__name__)

class IndexingResult:
    """Result of indexing operation."""
    
    def __init__(
        self,
        success: bool,
        indexed_count: int = 0,
        error: Optional[str] = None,
        processing_time_ms: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.success = success
        self.indexed_count = indexed_count
        self.error = error
        self.processing_time_ms = processing_time_ms or 0.0
        self.metadata = metadata or {}

class SearchResult:
    """Result of search operation."""
    
    def __init__(
        self,
        success: bool,
        results: Optional[List[Dict[str, Any]]] = None,
        total_count: int = 0,
        error: Optional[str] = None,
        processing_time_ms: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.success = success
        self.results = results or []
        self.total_count = total_count
        self.error = error
        self.processing_time_ms = processing_time_ms or 0.0
        self.metadata = metadata or {}

class BaseIndexer(ABC):
    """Abstract base class for search indexing."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        
        # Indexing settings
        self.index_name = self.config.get("index_name", "default")
        self.batch_size = self.config.get("batch_size", 100)
        self.max_results = self.config.get("max_results", 100)
        
        # Performance settings
        self.timeout_seconds = self.config.get("timeout_seconds", 30)
        self.retry_attempts = self.config.get("retry_attempts", 3)
        
        # Index management
        self.auto_create_index = self.config.get("auto_create_index", True)
        self.index_settings = self.config.get("index_settings", {})
    
    @abstractmethod
    async def create_index(
        self,
        index_name: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Create a new search index.
        
        Args:
            index_name: Name of the index to create
            settings: Index settings and mappings
            
        Returns:
            True if index was created successfully
        """
        pass
    
    @abstractmethod
    async def delete_index(
        self,
        index_name: Optional[str] = None
    ) -> bool:
        """
        Delete a search index.
        
        Args:
            index_name: Name of the index to delete
            
        Returns:
            True if index was deleted successfully
        """
        pass
    
    @abstractmethod
    async def index_chunks(
        self,
        chunks: List[Chunk],
        index_name: Optional[str] = None
    ) -> IndexingResult:
        """
        Index a list of chunks.
        
        Args:
            chunks: List of chunks to index
            index_name: Name of the index to use
            
        Returns:
            IndexingResult with indexing status
        """
        pass
    
    @abstractmethod
    async def search(
        self,
        query: str,
        index_name: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 20,
        offset: int = 0
    ) -> SearchResult:
        """
        Search the index.
        
        Args:
            query: Search query
            index_name: Name of the index to search
            filters: Search filters
            limit: Maximum number of results
            offset: Result offset
            
        Returns:
            SearchResult with search results
        """
        pass
    
    @abstractmethod
    async def delete_chunks(
        self,
        chunk_ids: List[UUID],
        index_name: Optional[str] = None
    ) -> IndexingResult:
        """
        Delete chunks from the index.
        
        Args:
            chunk_ids: List of chunk IDs to delete
            index_name: Name of the index to use
            
        Returns:
            IndexingResult with deletion status
        """
        pass
    
    @abstractmethod
    def get_indexer_type(self) -> str:
        """Get the type of indexer."""
        pass
    
    @abstractmethod
    def get_supported_features(self) -> List[str]:
        """Get list of supported indexing features."""
        pass
    
    def validate_chunks(self, chunks: List[Chunk]) -> List[Chunk]:
        """Validate chunks for indexing."""
        if not chunks:
            return []
        
        valid_chunks = []
        for chunk in chunks:
            if self._validate_chunk(chunk):
                valid_chunks.append(chunk)
            else:
                self.logger.warning(f"Skipping invalid chunk: {chunk.id}")
        
        return valid_chunks
    
    def _validate_chunk(self, chunk: Chunk) -> bool:
        """Validate a single chunk."""
        if not chunk:
            return False
        
        if not chunk.text or not chunk.text.strip():
            self.logger.warning(f"Chunk {chunk.id} has no text content")
            return False
        
        if not chunk.knowledge_item_id:
            self.logger.warning(f"Chunk {chunk.id} has no knowledge_item_id")
            return False
        
        return True
    
    def _prepare_chunk_for_indexing(self, chunk: Chunk) -> Dict[str, Any]:
        """Prepare chunk data for indexing."""
        return {
            "id": str(chunk.id),
            "knowledge_item_id": str(chunk.knowledge_item_id),
            "text": chunk.text,
            "title": chunk.title,
            "chunk_index": chunk.chunk_index,
            "page_number": chunk.page_number,
            "section": chunk.section,
            "chunk_metadata": chunk.chunk_metadata or {},
            "created_at": chunk.created_at.isoformat() if chunk.created_at else None,
            "updated_at": chunk.updated_at.isoformat() if chunk.updated_at else None,
            "workspace_id": str(chunk.workspace_id) if chunk.workspace_id else None
        }
    
    def _batch_chunks(self, chunks: List[Chunk]) -> List[List[Chunk]]:
        """Split chunks into batches for processing."""
        batches = []
        for i in range(0, len(chunks), self.batch_size):
            batch = chunks[i:i + self.batch_size]
            batches.append(batch)
        return batches
    
    def _format_search_result(
        self,
        chunk: Chunk,
        score: float,
        highlights: Optional[Dict[str, List[str]]] = None
    ) -> Dict[str, Any]:
        """Format chunk as search result."""
        return {
            "id": str(chunk.id),
            "knowledge_item_id": str(chunk.knowledge_item_id),
            "text": chunk.text,
            "title": chunk.title,
            "chunk_index": chunk.chunk_index,
            "page_number": chunk.page_number,
            "section": chunk.section,
            "score": score,
            "highlights": highlights or {},
            "metadata": chunk.chunk_metadata or {},
            "created_at": chunk.created_at.isoformat() if chunk.created_at else None,
            "updated_at": chunk.updated_at.isoformat() if chunk.updated_at else None
        }
    
    def get_indexer_info(self) -> Dict[str, Any]:
        """Get indexer information and capabilities."""
        return {
            "indexer_class": self.__class__.__name__,
            "indexer_type": self.get_indexer_type(),
            "supported_features": self.get_supported_features(),
            "index_name": self.index_name,
            "batch_size": self.batch_size,
            "max_results": self.max_results,
            "auto_create_index": self.auto_create_index,
            "config": self.config
        }

