"""
Memory Store for Long-term Memory Management

Provides structured storage and retrieval of memories.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set
from enum import Enum
import json
import hashlib


class MemoryType(Enum):
    """Types of memories"""
    FACT = "fact"              # Factual information
    CONVERSATION = "conversation"  # Conversation history
    INSTRUCTION = "instruction"    # User instructions/preferences
    CONTEXT = "context"        # Contextual information
    DECISION = "decision"      # Decision history
    FEEDBACK = "feedback"      # User feedback


@dataclass
class MemoryRecord:
    """Single memory record"""
    id: str
    type: MemoryType
    content: str
    source: str  # Where this memory came from
    confidence: float = 1.0
    tags: Set[str] = field(default_factory=set)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)
    accessed_at: datetime = field(default_factory=datetime.utcnow)
    access_count: int = 0
    ttl: Optional[int] = None  # Time to live in seconds
    
    def __post_init__(self):
        """Generate ID if not provided"""
        if not self.id:
            content_hash = hashlib.md5(
                f"{self.type.value}:{self.content}:{self.created_at.isoformat()}".encode()
            ).hexdigest()[:12]
            self.id = f"mem_{content_hash}"
    
    def is_expired(self) -> bool:
        """Check if memory has expired"""
        if not self.ttl:
            return False
        
        age = (datetime.utcnow() - self.created_at).total_seconds()
        return age > self.ttl
    
    def access(self):
        """Record memory access"""
        self.accessed_at = datetime.utcnow()
        self.access_count += 1
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "id": self.id,
            "type": self.type.value,
            "content": self.content,
            "source": self.source,
            "confidence": self.confidence,
            "tags": list(self.tags),
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "accessed_at": self.accessed_at.isoformat(),
            "access_count": self.access_count,
            "ttl": self.ttl
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MemoryRecord":
        """Create from dictionary"""
        return cls(
            id=data["id"],
            type=MemoryType(data["type"]),
            content=data["content"],
            source=data["source"],
            confidence=data.get("confidence", 1.0),
            tags=set(data.get("tags", [])),
            metadata=data.get("metadata", {}),
            created_at=datetime.fromisoformat(data["created_at"]),
            accessed_at=datetime.fromisoformat(data["accessed_at"]),
            access_count=data.get("access_count", 0),
            ttl=data.get("ttl")
        )


@dataclass
class MemoryQuery:
    """Query for searching memories"""
    query_text: Optional[str] = None
    memory_types: Optional[List[MemoryType]] = None
    tags: Optional[Set[str]] = None
    source_filter: Optional[str] = None
    min_confidence: float = 0.0
    max_age_seconds: Optional[int] = None
    limit: int = 10
    
    def matches(self, record: MemoryRecord) -> bool:
        """Check if record matches query"""
        # Type filter
        if self.memory_types and record.type not in self.memory_types:
            return False
        
        # Tag filter
        if self.tags and not self.tags.intersection(record.tags):
            return False
        
        # Source filter
        if self.source_filter and self.source_filter not in record.source:
            return False
        
        # Confidence filter
        if record.confidence < self.min_confidence:
            return False
        
        # Age filter
        if self.max_age_seconds:
            age = (datetime.utcnow() - record.created_at).total_seconds()
            if age > self.max_age_seconds:
                return False
        
        # Text search
        if self.query_text:
            query_lower = self.query_text.lower()
            if query_lower not in record.content.lower():
                return False
        
        return True


@dataclass
class SearchResult:
    """Search result with relevance"""
    record: MemoryRecord
    relevance: float = 1.0
    match_reason: str = ""


class MemoryStore:
    """
    Structured memory storage and retrieval
    """
    
    def __init__(
        self,
        max_memories: int = 10000,
        default_ttl: Optional[int] = None,
        auto_cleanup: bool = True
    ):
        """
        Initialize memory store
        
        Args:
            max_memories: Maximum number of memories to store
            default_ttl: Default time to live for memories
            auto_cleanup: Automatically remove expired memories
        """
        self.max_memories = max_memories
        self.default_ttl = default_ttl
        self.auto_cleanup = auto_cleanup
        
        # Storage
        self.memories: Dict[str, MemoryRecord] = {}
        
        # Indexes for fast lookup
        self.type_index: Dict[MemoryType, Set[str]] = {}
        self.tag_index: Dict[str, Set[str]] = {}
        self.source_index: Dict[str, Set[str]] = {}
        
        # Statistics
        self.stats = {
            "total_added": 0,
            "total_accessed": 0,
            "total_expired": 0,
            "total_evicted": 0
        }
    
    def add(
        self,
        content: str,
        type: MemoryType,
        source: str,
        confidence: float = 1.0,
        tags: Optional[Set[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        ttl: Optional[int] = None
    ) -> MemoryRecord:
        """
        Add a memory
        
        Args:
            content: Memory content
            type: Type of memory
            source: Source of memory
            confidence: Confidence score
            tags: Tags for categorization
            metadata: Additional metadata
            ttl: Time to live in seconds
            
        Returns:
            Created memory record
        """
        # Clean up if needed
        if self.auto_cleanup:
            self._cleanup_expired()
        
        # Check capacity
        if len(self.memories) >= self.max_memories:
            self._evict_oldest()
        
        # Create record
        record = MemoryRecord(
            id="",  # Auto-generated
            type=type,
            content=content,
            source=source,
            confidence=confidence,
            tags=tags or set(),
            metadata=metadata or {},
            ttl=ttl or self.default_ttl
        )
        
        # Store and index
        self.memories[record.id] = record
        self._index_record(record)
        
        self.stats["total_added"] += 1
        
        return record
    
    def get(self, memory_id: str) -> Optional[MemoryRecord]:
        """Get memory by ID"""
        record = self.memories.get(memory_id)
        
        if record:
            # Check expiration
            if record.is_expired():
                if self.auto_cleanup:
                    self.remove(memory_id)
                return None
            
            # Update access
            record.access()
            self.stats["total_accessed"] += 1
        
        return record
    
    def search(self, query: MemoryQuery) -> List[SearchResult]:
        """
        Search memories
        
        Args:
            query: Search query
            
        Returns:
            List of search results
        """
        results = []
        
        # Get candidate IDs from indexes
        candidate_ids = self._get_candidates(query)
        
        # Filter and score
        for memory_id in candidate_ids:
            record = self.memories.get(memory_id)
            if not record:
                continue
            
            # Check expiration
            if record.is_expired():
                if self.auto_cleanup:
                    self.remove(memory_id)
                continue
            
            # Check if matches query
            if query.matches(record):
                # Calculate relevance
                relevance = self._calculate_relevance(record, query)
                
                results.append(SearchResult(
                    record=record,
                    relevance=relevance,
                    match_reason=self._get_match_reason(record, query)
                ))
                
                # Update access
                record.access()
                self.stats["total_accessed"] += 1
        
        # Sort by relevance
        results.sort(key=lambda x: x.relevance, reverse=True)
        
        return results[:query.limit]
    
    def remove(self, memory_id: str) -> bool:
        """Remove a memory"""
        if memory_id not in self.memories:
            return False
        
        record = self.memories[memory_id]
        
        # Remove from indexes
        self._unindex_record(record)
        
        # Remove from storage
        del self.memories[memory_id]
        
        return True
    
    def update_tags(self, memory_id: str, tags: Set[str]):
        """Update tags for a memory"""
        record = self.get(memory_id)
        if record:
            # Remove old indexes
            for tag in record.tags:
                if tag in self.tag_index and memory_id in self.tag_index[tag]:
                    self.tag_index[tag].remove(memory_id)
            
            # Update tags
            record.tags = tags
            
            # Add new indexes
            for tag in tags:
                if tag not in self.tag_index:
                    self.tag_index[tag] = set()
                self.tag_index[tag].add(memory_id)
    
    def _index_record(self, record: MemoryRecord):
        """Add record to indexes"""
        # Type index
        if record.type not in self.type_index:
            self.type_index[record.type] = set()
        self.type_index[record.type].add(record.id)
        
        # Tag index
        for tag in record.tags:
            if tag not in self.tag_index:
                self.tag_index[tag] = set()
            self.tag_index[tag].add(record.id)
        
        # Source index
        if record.source not in self.source_index:
            self.source_index[record.source] = set()
        self.source_index[record.source].add(record.id)
    
    def _unindex_record(self, record: MemoryRecord):
        """Remove record from indexes"""
        # Type index
        if record.type in self.type_index:
            self.type_index[record.type].discard(record.id)
        
        # Tag index
        for tag in record.tags:
            if tag in self.tag_index:
                self.tag_index[tag].discard(record.id)
        
        # Source index
        if record.source in self.source_index:
            self.source_index[record.source].discard(record.id)
    
    def _get_candidates(self, query: MemoryQuery) -> Set[str]:
        """Get candidate memory IDs from indexes"""
        if query.memory_types:
            # Start with type filter
            candidates = set()
            for mem_type in query.memory_types:
                if mem_type in self.type_index:
                    candidates.update(self.type_index[mem_type])
        else:
            # Start with all memories
            candidates = set(self.memories.keys())
        
        # Filter by tags if specified
        if query.tags:
            tag_matches = set()
            for tag in query.tags:
                if tag in self.tag_index:
                    tag_matches.update(self.tag_index[tag])
            candidates = candidates.intersection(tag_matches) if tag_matches else set()
        
        # Filter by source if specified
        if query.source_filter:
            source_matches = set()
            for source, ids in self.source_index.items():
                if query.source_filter in source:
                    source_matches.update(ids)
            candidates = candidates.intersection(source_matches) if source_matches else set()
        
        return candidates
    
    def _calculate_relevance(self, record: MemoryRecord, query: MemoryQuery) -> float:
        """Calculate relevance score"""
        relevance = record.confidence
        
        # Boost for recency
        age_hours = (datetime.utcnow() - record.accessed_at).total_seconds() / 3600
        recency_boost = 1.0 / (1.0 + age_hours / 24)  # Decay over days
        relevance *= (0.7 + 0.3 * recency_boost)
        
        # Boost for access frequency
        if record.access_count > 0:
            frequency_boost = min(1.0, record.access_count / 10)
            relevance *= (0.8 + 0.2 * frequency_boost)
        
        # Text similarity if query text provided
        if query.query_text:
            query_lower = query.query_text.lower()
            content_lower = record.content.lower()
            
            # Simple keyword matching
            query_words = set(query_lower.split())
            content_words = set(content_lower.split())
            common = len(query_words & content_words)
            
            if common > 0:
                similarity = common / len(query_words)
                relevance *= similarity
        
        return min(1.0, relevance)
    
    def _get_match_reason(self, record: MemoryRecord, query: MemoryQuery) -> str:
        """Get reason for match"""
        reasons = []
        
        if query.memory_types and record.type in query.memory_types:
            reasons.append(f"Type: {record.type.value}")
        
        if query.tags and query.tags.intersection(record.tags):
            matched_tags = query.tags.intersection(record.tags)
            reasons.append(f"Tags: {', '.join(matched_tags)}")
        
        if query.source_filter and query.source_filter in record.source:
            reasons.append(f"Source: {record.source}")
        
        if query.query_text and query.query_text.lower() in record.content.lower():
            reasons.append("Text match")
        
        return "; ".join(reasons) if reasons else "General match"
    
    def _cleanup_expired(self):
        """Remove expired memories"""
        expired = []
        
        for memory_id, record in self.memories.items():
            if record.is_expired():
                expired.append(memory_id)
        
        for memory_id in expired:
            self.remove(memory_id)
            self.stats["total_expired"] += 1
    
    def _evict_oldest(self):
        """Evict least recently accessed memory"""
        if not self.memories:
            return
        
        # Find least recently accessed
        oldest = min(
            self.memories.values(),
            key=lambda r: (r.accessed_at, r.access_count)
        )
        
        self.remove(oldest.id)
        self.stats["total_evicted"] += 1
    
    def get_stats(self) -> Dict[str, Any]:
        """Get store statistics"""
        type_counts = {
            t.value: len(ids) for t, ids in self.type_index.items()
        }
        
        return {
            "total_memories": len(self.memories),
            "max_memories": self.max_memories,
            "type_distribution": type_counts,
            "unique_tags": len(self.tag_index),
            "unique_sources": len(self.source_index),
            **self.stats
        }
    
    def export(self) -> Dict[str, Any]:
        """Export store for persistence"""
        return {
            "memories": [r.to_dict() for r in self.memories.values()],
            "stats": self.stats,
            "config": {
                "max_memories": self.max_memories,
                "default_ttl": self.default_ttl,
                "auto_cleanup": self.auto_cleanup
            }
        }
    
    def import_from(self, data: Dict[str, Any]):
        """Import from exported data"""
        # Clear existing
        self.clear()
        
        # Update config
        config = data.get("config", {})
        self.max_memories = config.get("max_memories", self.max_memories)
        self.default_ttl = config.get("default_ttl", self.default_ttl)
        self.auto_cleanup = config.get("auto_cleanup", self.auto_cleanup)
        
        # Import memories
        for record_data in data.get("memories", []):
            record = MemoryRecord.from_dict(record_data)
            self.memories[record.id] = record
            self._index_record(record)
        
        # Import stats
        self.stats.update(data.get("stats", {}))
    
    def clear(self):
        """Clear all memories"""
        self.memories.clear()
        self.type_index.clear()
        self.tag_index.clear()
        self.source_index.clear()