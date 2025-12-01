"""
Base Vector Database Class - Abstract base class for all vector databases.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
import logging
import time

from ai_platform.core.model.vectordb.vector_models import Vector
from ai_platform.core.model.vectordb.vector_models import VectorQuery
from ai_platform.core.model.vectordb.vector_models import VectorSearchResult
from ai_platform.core.model.vectordb.vector_models import VectorOperationResult
from ai_platform.core.model.vectordb.vector_models import VectorBatchOperation
from ai_platform.core.model.vectordb.vector_models import VectorDBConfig


class BaseVectorDB(ABC):
    """Abstract base class for vector databases."""
    
    def __init__(self, config: Optional[VectorDBConfig] = None):
        """
        Initialize the vector database.
        
        Args:
            config: Configuration object for the vector database
        """
        # Use provided config or create default
        if config is None:
            self.config = self._get_config_class()(dimension=384)  # Default dimension
        else:
            self.config = config
        
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        self._initialized = False
    
    def _get_config_class(self):
        """Get the appropriate config class for this vector database."""
        return VectorDBConfig
    
    @abstractmethod
    async def initialize(self) -> VectorOperationResult:
        """
        Initialize the vector database.
        
        Returns:
            VectorOperationResult with initialization status
        """
        pass
    
    @abstractmethod
    async def insert_vector(self, vector: Vector) -> VectorOperationResult:
        """
        Insert a single vector.
        
        Args:
            vector: Vector to insert
            
        Returns:
            VectorOperationResult with insertion status
        """
        pass
    
    @abstractmethod
    async def insert_vectors(self, vectors: List[Vector]) -> VectorOperationResult:
        """
        Insert multiple vectors.
        
        Args:
            vectors: List of vectors to insert
            
        Returns:
            VectorOperationResult with insertion status
        """
        pass
    
    @abstractmethod
    async def search_vectors(self, query: VectorQuery) -> List[VectorSearchResult]:
        """
        Search for similar vectors.
        
        Args:
            query: Search query
            
        Returns:
            List of search results
        """
        pass
    
    @abstractmethod
    async def get_vector(self, vector_id: str) -> Optional[Vector]:
        """
        Get a vector by ID.
        
        Args:
            vector_id: ID of the vector to retrieve
            
        Returns:
            Vector if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def update_vector(self, vector: Vector) -> VectorOperationResult:
        """
        Update a vector.
        
        Args:
            vector: Vector to update
            
        Returns:
            VectorOperationResult with update status
        """
        pass
    
    @abstractmethod
    async def delete_vector(self, vector_id: str) -> VectorOperationResult:
        """
        Delete a vector by ID.
        
        Args:
            vector_id: ID of the vector to delete
            
        Returns:
            VectorOperationResult with deletion status
        """
        pass
    
    @abstractmethod
    async def delete_vectors(self, vector_ids: List[str]) -> VectorOperationResult:
        """
        Delete multiple vectors.
        
        Args:
            vector_ids: List of vector IDs to delete
            
        Returns:
            VectorOperationResult with deletion status
        """
        pass
    
    @abstractmethod
    async def get_stats(self) -> Dict[str, Any]:
        """
        Get database statistics.
        
        Returns:
            Dictionary with database statistics
        """
        pass
    
    async def batch_operation(self, batch: VectorBatchOperation) -> VectorOperationResult:
        """
        Perform batch operations on vectors.
        
        Args:
            batch: Batch operation to perform
            
        Returns:
            VectorOperationResult with operation status
        """
        start_time = time.time()
        
        try:
            if batch.operation == "insert":
                result = await self.insert_vectors(batch.vectors)
            elif batch.operation == "update":
                # Update vectors one by one
                updated_count = 0
                for vector in batch.vectors:
                    update_result = await self.update_vector(vector)
                    if update_result.success:
                        updated_count += 1
                result = VectorOperationResult(
                    success=True,
                    message=f"Updated {updated_count} vectors",
                    operation_type="batch_update",
                    vectors_affected=updated_count
                )
            elif batch.operation == "delete":
                vector_ids = [v.id for v in batch.vectors]
                result = await self.delete_vectors(vector_ids)
            else:
                result = VectorOperationResult(
                    success=False,
                    message=f"Unknown operation: {batch.operation}",
                    operation_type="batch_operation",
                    error=f"Unknown operation: {batch.operation}"
                )
            
            result.processing_time = time.time() - start_time
            return result
            
        except Exception as e:
            self.logger.error(f"Batch operation failed: {e}")
            return VectorOperationResult(
                success=False,
                message="Batch operation failed",
                operation_type="batch_operation",
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    def _validate_vector(self, vector: Vector) -> bool:
        """
        Validate a vector.
        
        Args:
            vector: Vector to validate
            
        Returns:
            True if valid, False otherwise
        """
        if not vector.id or not vector.values:
            return False
        
        if len(vector.values) != self.config.dimension:
            self.logger.warning(f"Vector dimension {len(vector.values)} doesn't match config dimension {self.config.dimension}")
            return False
        
        return True
    
    def _create_operation_result(
        self,
        success: bool,
        message: str,
        operation_type: str,
        vectors_affected: int = 0,
        error: Optional[str] = None,
        processing_time: Optional[float] = None,
        data: Optional[Dict[str, Any]] = None
    ) -> VectorOperationResult:
        """
        Create a vector operation result.
        
        Args:
            success: Whether operation was successful
            message: Result message
            operation_type: Type of operation
            vectors_affected: Number of vectors affected
            error: Error message if failed
            processing_time: Time taken to process
            data: Additional data
            
        Returns:
            VectorOperationResult object
        """
        return VectorOperationResult(
            success=success,
            message=message,
            operation_type=operation_type,
            vectors_affected=vectors_affected,
            error=error,
            processing_time=processing_time,
            data=data
        )
