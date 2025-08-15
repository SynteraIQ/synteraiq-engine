"""
Vector Memory for Semantic Search

Provides semantic memory capabilities using embeddings.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import hashlib
import json


@dataclass
class Embedding:
    """Represents an embedding vector"""
    vector: List[float]
    dimension: int
    model: str = "text-embedding-ada-002"
    
    def to_numpy(self) -> np.ndarray:
        """Convert to numpy array"""
        return np.array(self.vector)
    
    @classmethod
    def from_numpy(cls, array: np.ndarray, model: str = "text-embedding-ada-002") -> "Embedding":
        """Create from numpy array"""
        return cls(
            vector=array.tolist(),
            dimension=len(array),
            model=model
        )


@dataclass
class VectorMemoryItem:
    """Single item in vector memory"""
    id: str
    content: str
    embedding: Embedding
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    def __post_init__(self):
        """Generate ID if not provided"""
        if not self.id:
            content_hash = hashlib.md5(
                f"{self.content}:{self.timestamp.isoformat()}".encode()
            ).hexdigest()[:12]
            self.id = f"vec_{content_hash}"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "id": self.id,
            "content": self.content,
            "embedding": self.embedding.vector,
            "embedding_model": self.embedding.model,
            "metadata": self.metadata,
            "timestamp": self.timestamp.isoformat()
        }


class SimilaritySearch:
    """Similarity search algorithms"""
    
    @staticmethod
    def cosine_similarity(vec1: np.ndarray, vec2: np.ndarray) -> float:
        """Calculate cosine similarity between two vectors"""
        dot_product = np.dot(vec1, vec2)
        norm1 = np.linalg.norm(vec1)
        norm2 = np.linalg.norm(vec2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return float(dot_product / (norm1 * norm2))
    
    @staticmethod
    def euclidean_distance(vec1: np.ndarray, vec2: np.ndarray) -> float:
        """Calculate Euclidean distance"""
        return float(np.linalg.norm(vec1 - vec2))
    
    @staticmethod
    def dot_product(vec1: np.ndarray, vec2: np.ndarray) -> float:
        """Calculate dot product"""
        return float(np.dot(vec1, vec2))


class VectorStore:
    """
    In-memory vector store for embeddings
    
    In production, this would use a vector database like:
    - Pinecone, Weaviate, Qdrant, Milvus, etc.
    """
    
    def __init__(self, dimension: int = 1536):
        """
        Initialize vector store
        
        Args:
            dimension: Embedding dimension (1536 for OpenAI ada-002)
        """
        self.dimension = dimension
        self.items: Dict[str, VectorMemoryItem] = {}
        self.vectors: Optional[np.ndarray] = None
        self.ids: List[str] = []
        self._needs_rebuild = True
    
    def add(self, item: VectorMemoryItem):
        """Add item to store"""
        if item.embedding.dimension != self.dimension:
            raise ValueError(
                f"Embedding dimension {item.embedding.dimension} "
                f"doesn't match store dimension {self.dimension}"
            )
        
        self.items[item.id] = item
        self._needs_rebuild = True
    
    def add_batch(self, items: List[VectorMemoryItem]):
        """Add multiple items"""
        for item in items:
            self.add(item)
    
    def remove(self, item_id: str) -> bool:
        """Remove item from store"""
        if item_id in self.items:
            del self.items[item_id]
            self._needs_rebuild = True
            return True
        return False
    
    def get(self, item_id: str) -> Optional[VectorMemoryItem]:
        """Get item by ID"""
        return self.items.get(item_id)
    
    def _rebuild_index(self):
        """Rebuild numpy array index for fast search"""
        if not self.items:
            self.vectors = None
            self.ids = []
            return
        
        self.ids = list(self.items.keys())
        vectors_list = [
            self.items[id].embedding.to_numpy()
            for id in self.ids
        ]
        self.vectors = np.stack(vectors_list)
        self._needs_rebuild = False
    
    def search(
        self,
        query_embedding: Embedding,
        top_k: int = 10,
        threshold: float = 0.0,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[Tuple[VectorMemoryItem, float]]:
        """
        Search for similar items
        
        Args:
            query_embedding: Query embedding
            top_k: Number of results
            threshold: Minimum similarity threshold
            filter_metadata: Metadata filters
            
        Returns:
            List of (item, similarity_score) tuples
        """
        if not self.items:
            return []
        
        if self._needs_rebuild:
            self._rebuild_index()
        
        query_vec = query_embedding.to_numpy()
        
        # Calculate similarities
        similarities = []
        for i, id in enumerate(self.ids):
            item = self.items[id]
            
            # Apply metadata filter
            if filter_metadata:
                match = all(
                    item.metadata.get(k) == v
                    for k, v in filter_metadata.items()
                )
                if not match:
                    continue
            
            # Calculate similarity
            item_vec = self.vectors[i]
            similarity = SimilaritySearch.cosine_similarity(query_vec, item_vec)
            
            if similarity >= threshold:
                similarities.append((item, similarity))
        
        # Sort by similarity
        similarities.sort(key=lambda x: x[1], reverse=True)
        
        return similarities[:top_k]
    
    def search_by_content(
        self,
        content: str,
        top_k: int = 10,
        threshold: float = 0.0
    ) -> List[Tuple[VectorMemoryItem, float]]:
        """
        Search by content similarity (requires embedding function)
        
        This is a placeholder - in production, would use embedding API
        """
        # Simple keyword matching as placeholder
        results = []
        content_lower = content.lower()
        
        for item in self.items.values():
            # Simple text similarity
            item_lower = item.content.lower()
            
            # Count common words
            content_words = set(content_lower.split())
            item_words = set(item_lower.split())
            common = len(content_words & item_words)
            
            if common > 0:
                # Normalize by total words
                similarity = common / max(len(content_words), len(item_words))
                if similarity >= threshold:
                    results.append((item, similarity))
        
        results.sort(key=lambda x: x[1], reverse=True)
        return results[:top_k]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get store statistics"""
        return {
            "total_items": len(self.items),
            "dimension": self.dimension,
            "index_built": not self._needs_rebuild,
            "memory_usage_mb": self._estimate_memory() / (1024 * 1024)
        }
    
    def _estimate_memory(self) -> int:
        """Estimate memory usage in bytes"""
        if not self.vectors:
            return 0
        # Each float is 4 bytes
        return self.vectors.nbytes
    
    def clear(self):
        """Clear all items"""
        self.items.clear()
        self.vectors = None
        self.ids = []
        self._needs_rebuild = True


class VectorMemory:
    """
    High-level vector memory interface with persistence
    """
    
    def __init__(
        self,
        dimension: int = 1536,
        embedding_model: str = "text-embedding-ada-002"
    ):
        """
        Initialize vector memory
        
        Args:
            dimension: Embedding dimension
            embedding_model: Name of embedding model
        """
        self.dimension = dimension
        self.embedding_model = embedding_model
        self.store = VectorStore(dimension)
        
        # Categories for organization
        self.categories: Dict[str, List[str]] = {}
    
    def add_memory(
        self,
        content: str,
        embedding: Optional[Embedding] = None,
        category: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Add memory to vector store
        
        Args:
            content: Content to store
            embedding: Pre-computed embedding (or compute it)
            category: Optional category for organization
            metadata: Additional metadata
            
        Returns:
            Memory ID
        """
        if not embedding:
            # In production, compute embedding via API
            # For now, create random embedding as placeholder
            embedding = self._create_placeholder_embedding()
        
        # Create memory item
        item = VectorMemoryItem(
            id="",  # Will be auto-generated
            content=content,
            embedding=embedding,
            metadata=metadata or {}
        )
        
        # Add category to metadata
        if category:
            item.metadata["category"] = category
            if category not in self.categories:
                self.categories[category] = []
            self.categories[category].append(item.id)
        
        # Add to store
        self.store.add(item)
        
        return item.id
    
    def search(
        self,
        query: str,
        query_embedding: Optional[Embedding] = None,
        top_k: int = 10,
        category: Optional[str] = None,
        threshold: float = 0.0
    ) -> List[Tuple[str, float, Dict[str, Any]]]:
        """
        Search memories
        
        Args:
            query: Query text
            query_embedding: Pre-computed embedding
            top_k: Number of results
            category: Filter by category
            threshold: Similarity threshold
            
        Returns:
            List of (content, similarity, metadata) tuples
        """
        if not query_embedding:
            # In production, compute embedding
            # For now, use content search
            results = self.store.search_by_content(query, top_k, threshold)
        else:
            # Use embedding search
            filter_metadata = {"category": category} if category else None
            results = self.store.search(
                query_embedding,
                top_k,
                threshold,
                filter_metadata
            )
        
        # Format results
        formatted = []
        for item, score in results:
            formatted.append((
                item.content,
                score,
                item.metadata
            ))
        
        return formatted
    
    def get_by_category(self, category: str) -> List[VectorMemoryItem]:
        """Get all memories in a category"""
        if category not in self.categories:
            return []
        
        items = []
        for item_id in self.categories[category]:
            item = self.store.get(item_id)
            if item:
                items.append(item)
        
        return items
    
    def remove_memory(self, memory_id: str) -> bool:
        """Remove a memory"""
        item = self.store.get(memory_id)
        if item:
            # Remove from category index
            category = item.metadata.get("category")
            if category and category in self.categories:
                self.categories[category].remove(memory_id)
                if not self.categories[category]:
                    del self.categories[category]
            
            # Remove from store
            return self.store.remove(memory_id)
        
        return False
    
    def _create_placeholder_embedding(self) -> Embedding:
        """Create placeholder embedding (random for testing)"""
        # In production, this would call embedding API
        vector = np.random.randn(self.dimension).tolist()
        return Embedding(
            vector=vector,
            dimension=self.dimension,
            model=self.embedding_model
        )
    
    def export(self) -> Dict[str, Any]:
        """Export memories for persistence"""
        items = []
        for item in self.store.items.values():
            items.append(item.to_dict())
        
        return {
            "dimension": self.dimension,
            "embedding_model": self.embedding_model,
            "items": items,
            "categories": self.categories
        }
    
    def import_from(self, data: Dict[str, Any]):
        """Import memories from exported data"""
        self.dimension = data.get("dimension", self.dimension)
        self.embedding_model = data.get("embedding_model", self.embedding_model)
        self.categories = data.get("categories", {})
        
        # Recreate store
        self.store = VectorStore(self.dimension)
        
        # Import items
        for item_data in data.get("items", []):
            embedding = Embedding(
                vector=item_data["embedding"],
                dimension=len(item_data["embedding"]),
                model=item_data.get("embedding_model", self.embedding_model)
            )
            
            item = VectorMemoryItem(
                id=item_data["id"],
                content=item_data["content"],
                embedding=embedding,
                metadata=item_data.get("metadata", {}),
                timestamp=datetime.fromisoformat(item_data["timestamp"])
            )
            
            self.store.add(item)
    
    def clear(self):
        """Clear all memories"""
        self.store.clear()
        self.categories.clear()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get memory statistics"""
        stats = self.store.get_stats()
        stats.update({
            "categories": list(self.categories.keys()),
            "category_counts": {
                cat: len(ids) for cat, ids in self.categories.items()
            }
        })
        return stats