"""
Vector Database Models - Pydantic models for vector database operations.
"""

from typing import List, Dict, Any, Optional, Union
from pydantic import BaseModel, Field
from datetime import datetime


class Vector(BaseModel):
    """Individual vector model."""
    
    id: str = Field(description="Unique identifier for the vector")
    values: List[float] = Field(description="Vector embedding values")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Metadata associated with the vector")
    created_at: datetime = Field(default_factory=datetime.now, description="When the vector was created")
    updated_at: Optional[datetime] = Field(default=None, description="When the vector was last updated")


class VectorQuery(BaseModel):
    """Query model for vector search."""
    
    vector: List[float] = Field(description="Query vector for similarity search")
    top_k: int = Field(default=10, description="Number of top results to return")
    filter: Optional[Dict[str, Any]] = Field(default=None, description="Metadata filter for search")
    include_metadata: bool = Field(default=True, description="Whether to include metadata in results")
    include_values: bool = Field(default=False, description="Whether to include vector values in results")
    namespace: Optional[str] = Field(default=None, description="Namespace to search in")


class VectorSearchResult(BaseModel):
    """Result of vector search operation."""
    
    id: str = Field(description="Vector ID")
    score: float = Field(description="Similarity score")
    vector: Optional[List[float]] = Field(default=None, description="Vector values if requested")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Vector metadata if requested")


class VectorOperationResult(BaseModel):
    """Result of vector database operations."""
    
    success: bool = Field(description="Whether the operation was successful")
    message: str = Field(description="Operation result message")
    data: Optional[Dict[str, Any]] = Field(default=None, description="Additional operation data")
    error: Optional[str] = Field(default=None, description="Error message if operation failed")
    operation_type: str = Field(description="Type of operation performed")
    vectors_affected: int = Field(default=0, description="Number of vectors affected by the operation")
    processing_time: Optional[float] = Field(default=None, description="Time taken to process in seconds")


class VectorBatchOperation(BaseModel):
    """Batch operation for multiple vectors."""
    
    vectors: List[Vector] = Field(description="List of vectors to process")
    operation: str = Field(description="Operation type: 'insert', 'update', 'delete'")
    batch_size: int = Field(default=100, description="Size of each batch for processing")


class VectorDBConfig(BaseModel):
    """Base configuration for vector databases."""
    
    dimension: int = Field(description="Dimension of vectors")
    metric: str = Field(default="cosine", description="Distance metric: 'cosine', 'euclidean', 'dotproduct'")
    index_type: str = Field(default="flat", description="Index type: 'flat', 'ivf', 'hnsw'")
    max_elements: int = Field(default=1000000, description="Maximum number of elements to store")
    ef_construction: int = Field(default=200, description="Construction parameter for HNSW")
    m: int = Field(default=16, description="M parameter for HNSW")
    ef: int = Field(default=50, description="Search parameter for HNSW")
    nlist: int = Field(default=1000, description="Number of clusters for IVF")
    nprobe: int = Field(default=10, description="Number of clusters to search for IVF")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional configuration metadata")
    
    # Pinecone-specific configurations
    default_namespace: Optional[str] = Field(default=None, description="Default namespace for operations")
    searchable_metadata_fields: Optional[List[str]] = Field(default_factory=list, description="List of metadata fields that can be used for filtering")
    metadata_schema: Optional[Dict[str, str]] = Field(default=None, description="Metadata schema for validation")
    
    # Batch processing settings
    max_batch_size: int = Field(default=40, ge=1, le=1000, description="Maximum batch size for single API request")
    max_concurrent_requests: int = Field(default=5, ge=1, le=20, description="Maximum concurrent API requests")