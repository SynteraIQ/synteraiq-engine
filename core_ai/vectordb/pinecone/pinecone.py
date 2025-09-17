"""
Pinecone Vector Database - Pinecone vector database implementation.
"""

from typing import List, Optional, Dict, Any
import logging
import time
import pinecone

from core_ai.vectordb.base_vector_db import BaseVectorDB
from core_ai.model.vectordb.vector_models import Vector
from core_ai.model.vectordb.vector_models import VectorQuery
from core_ai.model.vectordb.vector_models import VectorSearchResult
from core_ai.model.vectordb.vector_models import VectorOperationResult
from core_ai.model.vectordb.vector_models import VectorDBConfig


class PineconeVectorDB(BaseVectorDB):
    """Pinecone vector database implementation."""
    
    def __init__(self, config: Optional[VectorDBConfig] = None):
        """
        Initialize the Pinecone vector database.
        
        Args:
            config: Configuration for the vector database
        """
        super().__init__(config)
        self._client = None
        self._index = None
        self._api_key = None
        self._environment = None
        self._index_name = None
    
    def _get_config_class(self):
        """Get the Pinecone vector database config class."""
        return VectorDBConfig
    
    def _initialize_client(self, api_key: str, index_name: str, host: str):
        """Initialize Pinecone client."""
        try:
            # Get index with host and api_key parameters
            self._index = pinecone.Index(
                index_name=index_name,
                api_key=api_key,
                host=host
            )
            
            self.logger.info(f"Initialized Pinecone client with index: {index_name}")
            
        except ImportError:
            self.logger.error("Pinecone library not available. Install with: pip install pinecone-client")
            self._client = None
        except Exception as e:
            self.logger.error(f"Failed to initialize Pinecone client: {e}")
            self._client = None
    
    async def initialize(self) -> VectorOperationResult:
        """
        Initialize the vector database.
        
        Returns:
            VectorOperationResult with initialization status
        """
        try:
            # Extract Pinecone-specific config
            self._api_key = self.config.metadata.get("api_key")
            self._index_name = self.config.metadata.get("index_name", "default")
            self._host = self.config.metadata.get("host")
            
            if not self._api_key:
                return self._create_operation_result(
                    success=False,
                    message="Pinecone API key not provided",
                    operation_type="initialize",
                    error="API key required in config.metadata"
                )
            
            if not self._host:
                return self._create_operation_result(
                    success=False,
                    message="Pinecone host URL not provided",
                    operation_type="initialize",
                    error="Host URL required in config.metadata"
                )
            
            # Initialize client
            self._initialize_client(self._api_key, self._index_name, self._host)
            
            if self._index is None:
                return self._create_operation_result(
                    success=False,
                    message="Failed to initialize Pinecone client",
                    operation_type="initialize",
                    error="Client initialization failed"
                )
            
            self._initialized = True
            
            return self._create_operation_result(
                success=True,
                message="Pinecone vector database initialized successfully",
                operation_type="initialize"
            )
            
        except Exception as e:
            self.logger.error(f"Failed to initialize Pinecone vector database: {e}")
            return self._create_operation_result(
                success=False,
                message="Failed to initialize Pinecone vector database",
                operation_type="initialize",
                error=str(e)
            )
    
    async def insert_vector(self, vector: Vector) -> VectorOperationResult:
        """
        Insert a single vector.
        
        Args:
            vector: Vector to insert
            
        Returns:
            VectorOperationResult with insertion status
        """
        start_time = time.time()
        
        try:
            if not self._initialized:
                return self._create_operation_result(
                    success=False,
                    message="Database not initialized",
                    operation_type="insert",
                    error="Call initialize() first",
                    processing_time=time.time() - start_time
                )
            
            if not self._validate_vector(vector):
                return self._create_operation_result(
                    success=False,
                    message="Invalid vector",
                    operation_type="insert",
                    error="Vector validation failed",
                    processing_time=time.time() - start_time
                )
            
            # Insert vector to Pinecone
            self._index.upsert(
                vectors=[(vector.id, vector.values, vector.metadata)]
            )
            
            return self._create_operation_result(
                success=True,
                message=f"Vector {vector.id} inserted successfully",
                operation_type="insert",
                vectors_affected=1,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            self.logger.error(f"Failed to insert vector: {e}")
            return self._create_operation_result(
                success=False,
                message="Failed to insert vector",
                operation_type="insert",
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    async def insert_vectors(self, vectors: List[Vector]) -> VectorOperationResult:
        """
        Insert multiple vectors.
        
        Args:
            vectors: List of vectors to insert
            
        Returns:
            VectorOperationResult with insertion status
        """
        start_time = time.time()
        
        try:
            if not self._initialized:
                return self._create_operation_result(
                    success=False,
                    message="Database not initialized",
                    operation_type="insert",
                    error="Call initialize() first",
                    processing_time=time.time() - start_time
                )
            
            # Validate vectors
            valid_vectors = []
            for vector in vectors:
                if self._validate_vector(vector):
                    valid_vectors.append(vector)
            
            if not valid_vectors:
                return self._create_operation_result(
                    success=False,
                    message="No valid vectors to insert",
                    operation_type="insert",
                    error="All vectors failed validation",
                    processing_time=time.time() - start_time
                )
            
            # Prepare vectors for Pinecone
            pinecone_vectors = []
            for vector in valid_vectors:
                pinecone_vectors.append((vector.id, vector.values, vector.metadata))
            
            # Insert vectors to Pinecone
            self._index.upsert(vectors=pinecone_vectors)
            
            return self._create_operation_result(
                success=True,
                message=f"Inserted {len(valid_vectors)} vectors successfully",
                operation_type="insert",
                vectors_affected=len(valid_vectors),
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            self.logger.error(f"Failed to insert vectors: {e}")
            return self._create_operation_result(
                success=False,
                message="Failed to insert vectors",
                operation_type="insert",
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    async def search_vectors(self, query: VectorQuery) -> List[VectorSearchResult]:
        """
        Search for similar vectors.
        
        Args:
            query: Search query
            
        Returns:
            List of search results
        """
        try:
            if not self._initialized:
                self.logger.error("Database not initialized")
                return []
            
            # Search in Pinecone
            search_response = self._index.query(
                vector=query.vector,
                top_k=query.top_k,
                filter=query.filter,
                include_metadata=query.include_metadata,
                include_values=query.include_values
            )
            
            # Convert to our format
            results = []
            for match in search_response.matches:
                result = VectorSearchResult(
                    id=match.id,
                    score=match.score
                )
                
                if query.include_metadata and hasattr(match, 'metadata'):
                    result.metadata = match.metadata
                
                if query.include_values and hasattr(match, 'values'):
                    result.vector = match.values
                
                results.append(result)
            
            return results
            
        except Exception as e:
            self.logger.error(f"Failed to search vectors: {e}")
            return []
    
    async def get_vector(self, vector_id: str) -> Optional[Vector]:
        """
        Get a vector by ID.
        
        Args:
            vector_id: ID of the vector to retrieve
            
        Returns:
            Vector if found, None otherwise
        """
        try:
            if not self._initialized:
                self.logger.error("Database not initialized")
                return None
            
            # Fetch vector from Pinecone
            fetch_response = self._index.fetch(ids=[vector_id])
            
            if vector_id in fetch_response.vectors:
                vector_data = fetch_response.vectors[vector_id]
                return Vector(
                    id=vector_data.id,
                    values=vector_data.values,
                    metadata=vector_data.metadata or {}
                )
            
            return None
            
        except Exception as e:
            self.logger.error(f"Failed to get vector: {e}")
            return None
    
    async def update_vector(self, vector: Vector) -> VectorOperationResult:
        """
        Update a vector.
        
        Args:
            vector: Vector to update
            
        Returns:
            VectorOperationResult with update status
        """
        start_time = time.time()
        
        try:
            if not self._initialized:
                return self._create_operation_result(
                    success=False,
                    message="Database not initialized",
                    operation_type="update",
                    error="Call initialize() first",
                    processing_time=time.time() - start_time
                )
            
            if not self._validate_vector(vector):
                return self._create_operation_result(
                    success=False,
                    message="Invalid vector",
                    operation_type="update",
                    error="Vector validation failed",
                    processing_time=time.time() - start_time
                )
            
            # Update vector in Pinecone (upsert)
            self._index.upsert(
                vectors=[(vector.id, vector.values, vector.metadata)]
            )
            
            return self._create_operation_result(
                success=True,
                message=f"Vector {vector.id} updated successfully",
                operation_type="update",
                vectors_affected=1,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            self.logger.error(f"Failed to update vector: {e}")
            return self._create_operation_result(
                success=False,
                message="Failed to update vector",
                operation_type="update",
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    async def delete_vector(self, vector_id: str) -> VectorOperationResult:
        """
        Delete a vector by ID.
        
        Args:
            vector_id: ID of the vector to delete
            
        Returns:
            VectorOperationResult with deletion status
        """
        start_time = time.time()
        
        try:
            if not self._initialized:
                return self._create_operation_result(
                    success=False,
                    message="Database not initialized",
                    operation_type="delete",
                    error="Call initialize() first",
                    processing_time=time.time() - start_time
                )
            
            # Delete vector from Pinecone
            self._index.delete(ids=[vector_id])
            
            return self._create_operation_result(
                success=True,
                message=f"Vector {vector_id} deleted successfully",
                operation_type="delete",
                vectors_affected=1,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            self.logger.error(f"Failed to delete vector: {e}")
            return self._create_operation_result(
                success=False,
                message="Failed to delete vector",
                operation_type="delete",
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    async def delete_vectors(self, vector_ids: List[str]) -> VectorOperationResult:
        """
        Delete multiple vectors.
        
        Args:
            vector_ids: List of vector IDs to delete
            
        Returns:
            VectorOperationResult with deletion status
        """
        start_time = time.time()
        
        try:
            if not self._initialized:
                return self._create_operation_result(
                    success=False,
                    message="Database not initialized",
                    operation_type="delete",
                    error="Call initialize() first",
                    processing_time=time.time() - start_time
                )
            
            # Delete vectors from Pinecone
            self._index.delete(ids=vector_ids)
            
            return self._create_operation_result(
                success=True,
                message=f"Deleted {len(vector_ids)} vectors successfully",
                operation_type="delete",
                vectors_affected=len(vector_ids),
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            self.logger.error(f"Failed to delete vectors: {e}")
            return self._create_operation_result(
                success=False,
                message="Failed to delete vectors",
                operation_type="delete",
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    async def get_stats(self) -> Dict[str, Any]:
        """
        Get database statistics.
        
        Returns:
            Dictionary with database statistics
        """
        try:
            if not self._initialized:
                return {"error": "Database not initialized"}
            
            # Get index stats from Pinecone
            stats = self._index.describe_index_stats()
            
            return {
                "total_vectors": stats.total_vector_count,
                "dimension": self.config.dimension,
                "metric": self.config.metric,
                "index_type": self.config.index_type,
                "index_name": self._index_name,
                "namespaces": stats.namespaces if hasattr(stats, 'namespaces') else {},
                "pinecone_stats": stats
            }
            
        except Exception as e:
            self.logger.error(f"Failed to get stats: {e}")
            return {"error": str(e)}
