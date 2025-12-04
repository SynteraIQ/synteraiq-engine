"""
Pinecone Vector Database - Pinecone vector database implementation.
"""

from typing import List, Optional, Dict, Any, TYPE_CHECKING
import logging
import asyncio
import time
import os
from pinecone import Pinecone

if TYPE_CHECKING:
    from pinecone import Index

from ai_platform.core.vectordb.base_vector_db import BaseVectorDB
from ai_platform.core.model.vectordb.vector_models import Vector
from ai_platform.core.model.vectordb.vector_models import VectorQuery
from ai_platform.core.model.vectordb.vector_models import VectorSearchResult
from ai_platform.core.model.vectordb.vector_models import VectorOperationResult
from ai_platform.core.model.vectordb.vector_models import VectorDBConfig


class PineconeVectorDB(BaseVectorDB):
    """Pinecone vector database implementation."""
    
    def __init__(self, config: Optional[VectorDBConfig] = None):
        """
        Initialize the Pinecone vector database.
        
        Args:
            config: Configuration for the vector database
        """
        super().__init__(config)
        self._client: Optional[Pinecone] = None
        self._index: Optional["Index"] = None
        self._api_key: Optional[str] = None
        self._index_name: Optional[str] = None
        
        # Batch processing settings
        self.max_batch_size = self.config.max_batch_size
        self.max_concurrent_requests = self.config.max_concurrent_requests
    
    def _get_config_class(self):
        """Get the Pinecone vector database config class."""
        return VectorDBConfig
    
    def _initialize_client(self, api_key: str, index_name: str):
        """Initialize Pinecone client and ensure index exists with correct dimension."""
        try:
            # Initialize Pinecone client
            self._client = Pinecone(api_key=api_key)
            
            # Check if index exists and create if needed
            self._ensure_index_exists(index_name)
            
            # Get the index
            self._index = self._client.Index(index_name)
            
            self.logger.info(f"Initialized Pinecone client with index: {index_name}")
            
        except ImportError:
            self.logger.error("Pinecone library not available. Install with: pip install pinecone-client")
            self._client = None
            self._index = None
        except Exception as e:
            self.logger.error(f"Failed to initialize Pinecone client: {e}")
            self._client = None
            self._index = None
    
    def _ensure_index_exists(self, index_name: str):
        """Ensure the Pinecone index exists with the correct dimension."""
        try:
            if not self._client:
                self.logger.error("Pinecone client not initialized")
                return
            
            # List existing indexes
            existing_indexes = self._client.list_indexes()
            existing_names = [idx.name for idx in existing_indexes]
            
            if index_name not in existing_names:
                self.logger.info(f"Creating Pinecone index: {index_name} with dimension: {self.config.dimension}")
                
                # Create index with the specified dimension
                spec = self._get_index_spec()
                
                self._client.create_index(
                    name=index_name,
                    dimension=self.config.dimension,  # Use the dimension from config
                    metric=self.config.metric,
                    spec=spec
                )
                
                self.logger.info(f"Pinecone index '{index_name}' created successfully with dimension {self.config.dimension}")
            else:
                # Check if existing index has correct dimension
                index_info = self._client.describe_index(index_name)
                if hasattr(index_info, 'dimension') and index_info.dimension != self.config.dimension:
                    self.logger.warning(
                        f"Existing index '{index_name}' has dimension {index_info.dimension}, "
                        f"but config specifies {self.config.dimension}. "
                        f"Using existing index dimension."
                    )
                else:
                    self.logger.info(f"Pinecone index '{index_name}' already exists with correct dimension")
                    
        except Exception as e:
            self.logger.error(f"Failed to ensure Pinecone index exists: {e}")
            raise
    
    def _get_index_spec(self):
        """Get the index specification for creating Pinecone index."""
        # Get region from config metadata or use default
        region = self.config.metadata.get("region", "us-east-1")
        cloud = self.config.metadata.get("cloud", "aws")
        
        return {
            "serverless": {
                "cloud": cloud,
                "region": region
            }
        }
    
    def _clean_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Clean metadata values to ensure Pinecone compatibility.
        
        Pinecone only accepts string, number, boolean, or list of strings.
        This function converts None values and validates metadata fields.
        """
        if not metadata:
            return {}
        
        cleaned = {}
        if self.config.searchable_metadata_fields:
            searchable_fields = set(self.config.searchable_metadata_fields)
        else:
            searchable_fields = set()
        
        for key, value in metadata.items():
            if value is None:
                # Convert None to appropriate defaults based on field type
                if key in ['page', 'index', 'count']:
                    cleaned[key] = 0
                elif key in ['section', 'created_at', 'updated_at', 'text']:
                    cleaned[key] = ''
                else:
                    cleaned[key] = ''
            elif isinstance(value, list):
                # Ensure list contains only strings
                cleaned[key] = [str(item) for item in value if item is not None]
            elif isinstance(value, (str, int, float, bool)):
                cleaned[key] = value
            else:
                # Convert other types to string
                cleaned[key] = str(value)
        
        # Validate against metadata schema if provided
        if self.config.metadata_schema:
            for field, expected_type in self.config.metadata_schema.items():
                if field in cleaned:
                    if expected_type == "string" and not isinstance(cleaned[field], str):
                        cleaned[field] = str(cleaned[field])
                    elif expected_type == "number" and not isinstance(cleaned[field], (int, float)):
                        try:
                            cleaned[field] = float(cleaned[field])
                        except (ValueError, TypeError):
                            cleaned[field] = 0
                    elif expected_type == "boolean" and not isinstance(cleaned[field], bool):
                        cleaned[field] = bool(cleaned[field])
        
        return cleaned
    
    def _split_vectors_into_batches(self, vectors: List[Vector], batch_size: int) -> List[List[Vector]]:
        """
        Split vectors into batches of specified size.
        
        Args:
            vectors: List of vectors to split
            batch_size: Maximum size of each batch
            
        Returns:
            List of vector batches
        """
        batches = []
        for i in range(0, len(vectors), batch_size):
            batch = vectors[i:i + batch_size]
            batches.append(batch)
        return batches
    
    async def _process_vector_batches_parallel(self, vector_batches: List[List[Vector]], namespace: Optional[str]) -> None:
        """
        Process multiple vector batches in parallel with concurrency control.
        
        Args:
            vector_batches: List of vector batches to process
            namespace: Namespace for the vectors
        """
        semaphore = asyncio.Semaphore(self.max_concurrent_requests)
        start_time = time.time()
        
        async def process_single_vector_batch(batch: List[Vector], batch_index: int) -> None:
            """Process a single batch of vectors."""
            batch_start_time = time.time()
            print(f"Starting batch {batch_index+1}/{len(vector_batches)} processing ({len(batch)} vectors)")
            
            async with semaphore:
                try:
                    # Prepare vectors for Pinecone
                    pinecone_vectors = []
                    for vector in batch:
                        cleaned_metadata = self._clean_metadata(vector.metadata)
                        pinecone_vectors.append((vector.id, vector.values, cleaned_metadata))
                    
                    # Insert batch to Pinecone
                    loop = asyncio.get_event_loop()
                    await loop.run_in_executor(
                        None,
                        self._index.upsert,
                        pinecone_vectors,
                        namespace
                    )
                    
                    batch_end_time = time.time()
                    batch_elapsed = batch_end_time - batch_start_time
                    print(f"Completed batch {batch_index+1}/{len(vector_batches)}: {len(batch)} vectors in {batch_elapsed:.4f}s ({len(batch)/batch_elapsed:.2f} vectors/sec)")
                    
                except Exception as e:
                    batch_end_time = time.time()
                    batch_elapsed = batch_end_time - batch_start_time
                    print(f"Failed batch {batch_index+1}/{len(vector_batches)} after {batch_elapsed:.4f}s: {e}")
                    raise
        
        # Process all batches concurrently
        print(f"Launching {len(vector_batches)} batch processing tasks with max {self.max_concurrent_requests} concurrent")
        tasks = [process_single_vector_batch(batch, i) for i, batch in enumerate(vector_batches)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle any exceptions and log completion
        successful_batches = 0
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                print(f"Batch {i+1} failed: {result}")
                raise result
            successful_batches += 1
        
        total_elapsed = time.time() - start_time
        total_vectors = sum(len(batch) for batch in vector_batches)
        print(f"Batch processing completed: {successful_batches}/{len(vector_batches)} batches successful, {total_vectors} vectors in {total_elapsed:.4f}s ({total_vectors/total_elapsed:.2f} vectors/sec)")
    
    def _split_ids_into_batches(self, vector_ids: List[str], batch_size: int) -> List[List[str]]:
        """
        Split vector IDs into batches of specified size.
        
        Args:
            vector_ids: List of vector IDs to split
            batch_size: Maximum size of each batch
            
        Returns:
            List of ID batches
        """
        batches = []
        for i in range(0, len(vector_ids), batch_size):
            batch = vector_ids[i:i + batch_size]
            batches.append(batch)
        return batches
    
    async def _process_deletion_batches_parallel(self, id_batches: List[List[str]], namespace: Optional[str]) -> None:
        """
        Process multiple deletion batches in parallel with concurrency control.
        
        Args:
            id_batches: List of ID batches to delete
            namespace: Namespace for the vectors
        """
        semaphore = asyncio.Semaphore(self.max_concurrent_requests)
        start_time = time.time()
        
        async def process_single_deletion_batch(batch: List[str], batch_index: int) -> None:
            """Process a single batch of vector deletions."""
            batch_start_time = time.time()
            print(f"Starting deletion batch {batch_index+1}/{len(id_batches)} processing ({len(batch)} vectors)")
            
            async with semaphore:
                try:
                    # Delete batch from Pinecone
                    loop = asyncio.get_event_loop()
                    await loop.run_in_executor(
                        None,
                        lambda: self._index.delete(ids=batch, namespace=namespace)
                    )
                    
                    batch_end_time = time.time()
                    batch_elapsed = batch_end_time - batch_start_time
                    print(f"Completed deletion batch {batch_index+1}/{len(id_batches)}: {len(batch)} vectors in {batch_elapsed:.4f}s ({len(batch)/batch_elapsed:.2f} vectors/sec)")
                    
                except Exception as e:
                    batch_end_time = time.time()
                    batch_elapsed = batch_end_time - batch_start_time
                    print(f"Failed deletion batch {batch_index+1}/{len(id_batches)} after {batch_elapsed:.4f}s: {e}")
                    raise
        
        # Process all batches concurrently
        print(f"Launching {len(id_batches)} deletion batch processing tasks with max {self.max_concurrent_requests} concurrent")
        tasks = [process_single_deletion_batch(batch, i) for i, batch in enumerate(id_batches)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle any exceptions and log completion
        successful_batches = 0
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                print(f"Deletion batch {i+1} failed: {result}")
                raise result
            successful_batches += 1
        
        total_elapsed = time.time() - start_time
        total_vectors = sum(len(batch) for batch in id_batches)
        print(f"Deletion batch processing completed: {successful_batches}/{len(id_batches)} batches successful, {total_vectors} vectors in {total_elapsed:.4f}s ({total_vectors/total_elapsed:.2f} vectors/sec)")
    
    async def initialize(self) -> VectorOperationResult:
        """
        Initialize the vector database.
        
        Returns:
            VectorOperationResult with initialization status
        """
        try:
            # Extract Pinecone-specific config
            self._api_key = self.config.metadata.get("api_key") or os.getenv("PINECONE_API_KEY")
            self._index_name = self.config.metadata.get("index_name", "default")
            
            if not self._api_key:
                return self._create_operation_result(
                    success=False,
                    message="Pinecone API key not provided",
                    operation_type="initialize",
                    error="API key required in config.metadata or PINECONE_API_KEY environment variable"
                )
            
            # Initialize client (no host needed with modern Pinecone client)
            if not self._index_name:
                return self._create_operation_result(
                    success=False,
                    message="Index name not provided",
                    operation_type="initialize",
                    error="Index name required in config.metadata"
                )
            
            self._initialize_client(self._api_key, self._index_name)
            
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
    
    async def insert_vector(self, vector: Vector, namespace: Optional[str] = None) -> VectorOperationResult:
        """
        Insert a single vector.
        
        Args:
            vector: Vector to insert
            namespace: Optional namespace for the vector
            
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
            
            if not self._index:
                return self._create_operation_result(
                    success=False,
                    message="Index not initialized",
                    operation_type="insert",
                    error="Index not initialized",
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
            
            # Use default namespace if not provided
            target_namespace = namespace or self.config.default_namespace
            
            # Clean metadata for Pinecone compatibility
            cleaned_metadata = self._clean_metadata(vector.metadata)
            
            # Insert vector to Pinecone
            self._index.upsert(
                vectors=[(vector.id, vector.values, cleaned_metadata)],
                namespace=target_namespace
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
    
    async def insert_vectors(self, vectors: List[Vector], namespace: Optional[str] = None) -> VectorOperationResult:
        """
        Insert multiple vectors.
        
        Args:
            vectors: List of vectors to insert
            namespace: Optional namespace for the vectors
            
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
            
            if not self._index:
                return self._create_operation_result(
                    success=False,
                    message="Index not initialized",
                    operation_type="insert",
                    error="Index not initialized",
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
            
            # Use default namespace if not provided
            target_namespace = namespace or self.config.default_namespace
            
            # Split vectors into batches based on max_batch_size
            vector_batches = self._split_vectors_into_batches(valid_vectors, self.max_batch_size)
            print(f"Starting batch processing: {len(valid_vectors)} vectors → {len(vector_batches)} batches (max {self.max_batch_size} per batch, max {self.max_concurrent_requests} concurrent)")
            
            # Process batches with concurrency control
            await self._process_vector_batches_parallel(vector_batches, target_namespace)
            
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
            
            # Use namespace from query or default
            target_namespace = query.namespace or self.config.default_namespace
            
            # Search in Pinecone
            search_response = self._index.query(
                vector=query.vector,
                top_k=query.top_k,
                filter=query.filter,
                include_metadata=query.include_metadata,
                include_values=query.include_values,
                namespace=target_namespace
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
    
    async def get_vector(self, vector_id: str, namespace: Optional[str] = None) -> Optional[Vector]:
        """
        Get a vector by ID.
        
        Args:
            vector_id: ID of the vector to retrieve
            namespace: Optional namespace to search in
            
        Returns:
            Vector if found, None otherwise
        """
        try:
            if not self._initialized:
                self.logger.error("Database not initialized")
                return None
            
            # Use default namespace if not provided
            target_namespace = namespace or self.config.default_namespace
            
            # Fetch vector from Pinecone
            fetch_response = self._index.fetch(ids=[vector_id], namespace=target_namespace)
            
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
    
    async def update_vector(self, vector: Vector, namespace: Optional[str] = None) -> VectorOperationResult:
        """
        Update a vector.
        
        Args:
            vector: Vector to update
            namespace: Optional namespace for the vector
            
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
            
            # Use default namespace if not provided
            target_namespace = namespace or self.config.default_namespace
            
            # Clean metadata for Pinecone compatibility
            cleaned_metadata = self._clean_metadata(vector.metadata)
            
            # Update vector in Pinecone (upsert)
            self._index.upsert(
                vectors=[(vector.id, vector.values, cleaned_metadata)],
                namespace=target_namespace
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
    
    async def delete_vector(self, vector_id: str, namespace: Optional[str] = None) -> VectorOperationResult:
        """
        Delete a vector by ID.
        
        Args:
            vector_id: ID of the vector to delete
            namespace: Optional namespace to delete from
            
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
            
            # Use default namespace if not provided
            target_namespace = namespace or self.config.default_namespace
            
            # Delete vector from Pinecone
            self._index.delete(ids=[vector_id], namespace=target_namespace)
            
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
    
    async def delete_vectors(self, vector_ids: List[str], namespace: Optional[str] = None) -> VectorOperationResult:
        """
        Delete multiple vectors.
        
        Args:
            vector_ids: List of vector IDs to delete
            namespace: Optional namespace to delete from
            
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
            
            # Use default namespace if not provided
            target_namespace = namespace or self.config.default_namespace
            
            # Split vector IDs into batches for better performance
            id_batches = self._split_ids_into_batches(vector_ids, self.max_batch_size)
            print(f"Starting batch deletion: {len(vector_ids)} vectors → {len(id_batches)} batches (max {self.max_batch_size} per batch)")
            
            # Process deletion batches with concurrency control
            await self._process_deletion_batches_parallel(id_batches, target_namespace)
            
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
