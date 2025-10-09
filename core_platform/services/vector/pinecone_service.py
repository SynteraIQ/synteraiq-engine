"""
Pinecone Vector Service for storing and retrieving embeddings.
"""

import os
import uuid
from typing import List, Dict, Any, Optional, Tuple
import logging
from dataclasses import dataclass

from pinecone import Pinecone, ServerlessSpec

logger = logging.getLogger(__name__)


@dataclass
class VectorSearchResult:
    """Result from vector search."""
    id: str
    score: float
    metadata: Dict[str, Any]


class PineconeVectorService:
    """Service for managing vector embeddings in Pinecone."""
    
    def __init__(self, api_key: Optional[str] = None, environment: Optional[str] = None):
        """
        Initialize Pinecone service.
        
        Args:
            api_key: Pinecone API key (defaults to env var PINECONE_API_KEY)
            environment: Pinecone environment (defaults to env var PINECONE_ENVIRONMENT)
        """
        self.api_key = api_key or os.getenv("PINECONE_API_KEY")
        self.environment = environment or os.getenv("PINECONE_ENVIRONMENT", "us-east-1")
        
        if not self.api_key:
            raise ValueError("PINECONE_API_KEY environment variable is required")
        
        # Initialize Pinecone client
        self.pc = Pinecone(api_key=self.api_key)
        
        # Default index name
        self.index_name = os.getenv("PINECONE_INDEX_NAME", "synteraiq-knowledge")
        
        # Initialize index if it doesn't exist
        self._ensure_index_exists()
    
    def _ensure_index_exists(self):
        """Ensure the Pinecone index exists."""
        try:
            # Check if index exists
            if self.index_name not in self.pc.list_indexes().names():
                logger.info(f"Creating Pinecone index: {self.index_name}")
                
                # Create index with appropriate dimensions (OpenAI embeddings are 1536 dimensions)
                self.pc.create_index(
                    name=self.index_name,
                    dimension=1536,  # OpenAI text-embedding-ada-002 dimension
                    metric="cosine",
                    spec=ServerlessSpec(
                        cloud="aws",
                        region=self.environment
                    )
                )
                
                logger.info(f"Pinecone index '{self.index_name}' created successfully")
            else:
                logger.info(f"Pinecone index '{self.index_name}' already exists")
                
        except Exception as e:
            logger.error(f"Failed to ensure Pinecone index exists: {e}")
            raise
    
    def get_index(self):
        """Get the Pinecone index."""
        return self.pc.Index(self.index_name)
    
    def _clean_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Clean metadata values to ensure Pinecone compatibility.
        
        Pinecone only accepts string, number, boolean, or list of strings.
        This function converts None values to appropriate defaults.
        """
        cleaned = {}
        for key, value in metadata.items():
            if value is None:
                # Convert None to appropriate defaults based on field type
                if key in ['page']:
                    cleaned[key] = 0
                elif key in ['section', 'created_at']:
                    cleaned[key] = ''
                else:
                    cleaned[key] = ''
            elif isinstance(value, list):
                # Ensure list contains only strings
                cleaned[key] = [str(item) for item in value if item is not None]
            else:
                cleaned[key] = value
        return cleaned
    
    async def upsert_vectors(
        self,
        vectors: List[Dict[str, Any]],
        namespace: Optional[str] = None
    ) -> bool:
        """
        Upsert vectors to Pinecone.
        
        Args:
            vectors: List of vectors with 'id', 'values', and 'metadata'
            namespace: Optional namespace for organization
            
        Returns:
            True if successful
        """
        try:
            index = self.get_index()
            
            # Upsert vectors
            index.upsert(
                vectors=vectors,
                namespace=namespace
            )
            
            logger.info(f"Successfully upserted {len(vectors)} vectors to Pinecone")
            return True
            
        except Exception as e:
            logger.error(f"Failed to upsert vectors to Pinecone: {e}")
            return False
    
    async def search_vectors(
        self,
        query_vector: List[float],
        top_k: int = 10,
        filter_dict: Optional[Dict[str, Any]] = None,
        namespace: Optional[str] = None
    ) -> List[VectorSearchResult]:
        """
        Search for similar vectors in Pinecone.
        
        Args:
            query_vector: Query embedding vector
            top_k: Number of results to return
            filter_dict: Optional metadata filters
            namespace: Optional namespace
            
        Returns:
            List of VectorSearchResult objects
        """
        try:
            index = self.get_index()
            
            # Perform search
            search_response = index.query(
                vector=query_vector,
                top_k=top_k,
                filter=filter_dict,
                namespace=namespace,
                include_metadata=True
            )
            
            # Convert to VectorSearchResult objects
            results = []
            for match in search_response.matches:
                results.append(VectorSearchResult(
                    id=match.id,
                    score=match.score,
                    metadata=match.metadata or {}
                ))
            
            logger.info(f"Found {len(results)} similar vectors in Pinecone")
            return results
            
        except Exception as e:
            logger.error(f"Failed to search vectors in Pinecone: {e}")
            return []
    
    async def delete_vectors(
        self,
        vector_ids: List[str],
        namespace: Optional[str] = None
    ) -> bool:
        """
        Delete vectors from Pinecone.
        
        Args:
            vector_ids: List of vector IDs to delete
            namespace: Optional namespace
            
        Returns:
            True if successful
        """
        try:
            index = self.get_index()
            
            # Delete vectors
            index.delete(ids=vector_ids, namespace=namespace)
            
            logger.info(f"Successfully deleted {len(vector_ids)} vectors from Pinecone")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete vectors from Pinecone: {e}")
            return False
    
    async def delete_by_knowledge_item(
        self,
        workspace_id: str,
        knowledge_item_id: str
    ) -> bool:
        """
        Delete all vectors for a knowledge item using metadata filter.
        
        Args:
            workspace_id: Workspace ID
            knowledge_item_id: Knowledge item ID
            
        Returns:
            True if successful
        """
        try:
            index = self.get_index()
            
            # Delete using metadata filter
            # This is more efficient than fetching all chunks and deleting by ID
            index.delete(
                filter={
                    "workspace_id": workspace_id,
                    "knowledge_item_id": knowledge_item_id
                },
                namespace=workspace_id
            )
            
            logger.info(f"Successfully deleted all vectors for knowledge item {knowledge_item_id} in workspace {workspace_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete vectors by knowledge item: {e}")
            return False
    
    async def upsert_chunk_vectors(
        self,
        chunks: List[Dict[str, Any]],
        workspace_id: str,
        knowledge_item_id: str
    ) -> bool:
        """
        Upsert chunk vectors to Pinecone with proper metadata.
        
        Args:
            chunks: List of chunks with embeddings
            workspace_id: Workspace ID
            knowledge_item_id: Knowledge item ID
            
        Returns:
            True if successful
        """
        try:
            vectors = []
            
            for chunk in chunks:
                if chunk.get('embedding_vector'):
                    vector_id = f"{workspace_id}_{knowledge_item_id}_{chunk['chunk_index']}"
                    
                    # Prepare metadata and clean it for Pinecone compatibility
                    metadata = {
                        'workspace_id': workspace_id,
                        'knowledge_item_id': knowledge_item_id,
                        'chunk_id': str(chunk['id']),
                        'chunk_index': chunk['chunk_index'],
                        'text': chunk['text'][:1000],  # Limit text length for metadata
                        'page': chunk.get('page'),
                        'section': chunk.get('section'),
                        'created_at': chunk.get('created_at')
                    }
                    
                    vectors.append({
                        'id': vector_id,
                        'values': chunk['embedding_vector'],
                        'metadata': self._clean_metadata(metadata)
                    })
            
            if vectors:
                return await self.upsert_vectors(vectors, namespace=workspace_id)
            else:
                logger.warning("No vectors to upsert - no embeddings found in chunks")
                return False
                
        except Exception as e:
            logger.error(f"Failed to upsert chunk vectors: {e}")
            return False
    
    async def search_chunks(
        self,
        query_vector: List[float],
        workspace_id: str,
        knowledge_item_ids: Optional[List[str]] = None,
        top_k: int = 10,
        similarity_threshold: float = 0.0
    ) -> List[VectorSearchResult]:
        """
        Search for chunks using vector similarity.
        
        Args:
            query_vector: Query embedding vector
            workspace_id: Workspace ID
            knowledge_item_ids: Optional list of knowledge item IDs to filter by
            top_k: Number of results to return
            similarity_threshold: Minimum similarity score
            
        Returns:
            List of VectorSearchResult objects
        """
        try:
            # Build filter
            filter_dict = {"workspace_id": workspace_id}
            
            if knowledge_item_ids:
                filter_dict["knowledge_item_id"] = {"$in": knowledge_item_ids}
            
            # Search vectors
            results = await self.search_vectors(
                query_vector=query_vector,
                top_k=top_k,
                filter_dict=filter_dict,
                namespace=workspace_id
            )
            
            # Filter by similarity threshold
            filtered_results = [
                result for result in results 
                if result.score >= similarity_threshold
            ]
            
            logger.info(f"Found {len(filtered_results)} chunks above similarity threshold {similarity_threshold}")
            return filtered_results
            
        except Exception as e:
            logger.error(f"Failed to search chunks: {e}")
            return []
