"""
Memory Persistence Layer

Handles saving and loading memory to/from various storage backends.
"""

import json
import pickle
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime
import logging

from .conversation_memory import ConversationMemory, Message
from .memory_store import MemoryStore, MemoryRecord
from .vector_memory import VectorMemory


logger = logging.getLogger(__name__)


class ConversationSerializer:
    """Serializes conversation memory for storage"""
    
    @staticmethod
    def to_json(conversation: ConversationMemory) -> str:
        """Serialize conversation to JSON"""
        return json.dumps(conversation.export(), indent=2, default=str)
    
    @staticmethod
    def from_json(json_str: str) -> ConversationMemory:
        """Deserialize conversation from JSON"""
        data = json.loads(json_str)
        return ConversationMemory.import_from(data)
    
    @staticmethod
    def to_binary(conversation: ConversationMemory) -> bytes:
        """Serialize conversation to binary (pickle)"""
        return pickle.dumps(conversation.export())
    
    @staticmethod
    def from_binary(data: bytes) -> ConversationMemory:
        """Deserialize conversation from binary"""
        export_data = pickle.loads(data)
        return ConversationMemory.import_from(export_data)


class MemoryDatabase:
    """
    SQLite database for memory persistence
    """
    
    def __init__(self, db_path: str = "memory.db"):
        """
        Initialize database connection
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()
    
    def _init_schema(self):
        """Initialize database schema"""
        cursor = self.conn.cursor()
        
        # Conversations table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                data TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                metadata TEXT
            )
        """)
        
        # Memories table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                content TEXT NOT NULL,
                source TEXT NOT NULL,
                confidence REAL DEFAULT 1.0,
                tags TEXT,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                accessed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                access_count INTEGER DEFAULT 0,
                ttl INTEGER
            )
        """)
        
        # Vector memories table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vector_memories (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                embedding BLOB NOT NULL,
                dimension INTEGER NOT NULL,
                model TEXT,
                category TEXT,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_memories_type ON memories(type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_memories_source ON memories(source)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_vector_memories_category ON vector_memories(category)")
        
        self.conn.commit()
    
    def save_conversation(self, conversation: ConversationMemory, metadata: Optional[Dict] = None):
        """Save conversation to database"""
        cursor = self.conn.cursor()
        
        data = ConversationSerializer.to_json(conversation)
        metadata_json = json.dumps(metadata) if metadata else None
        
        cursor.execute("""
            INSERT OR REPLACE INTO conversations (id, data, updated_at, metadata)
            VALUES (?, ?, CURRENT_TIMESTAMP, ?)
        """, (conversation.conversation_id, data, metadata_json))
        
        self.conn.commit()
        logger.info(f"Saved conversation {conversation.conversation_id}")
    
    def load_conversation(self, conversation_id: str) -> Optional[ConversationMemory]:
        """Load conversation from database"""
        cursor = self.conn.cursor()
        
        cursor.execute("""
            SELECT data FROM conversations WHERE id = ?
        """, (conversation_id,))
        
        row = cursor.fetchone()
        if row:
            try:
                return ConversationSerializer.from_json(row["data"])
            except Exception as e:
                logger.error(f"Failed to load conversation {conversation_id}: {e}")
                return None
        
        return None
    
    def list_conversations(self) -> List[Dict[str, Any]]:
        """List all conversations with metadata"""
        cursor = self.conn.cursor()
        
        cursor.execute("""
            SELECT id, created_at, updated_at, metadata
            FROM conversations
            ORDER BY updated_at DESC
        """)
        
        conversations = []
        for row in cursor.fetchall():
            conv_info = {
                "id": row["id"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"]
            }
            
            if row["metadata"]:
                try:
                    conv_info["metadata"] = json.loads(row["metadata"])
                except:
                    pass
            
            conversations.append(conv_info)
        
        return conversations
    
    def delete_conversation(self, conversation_id: str) -> bool:
        """Delete conversation from database"""
        cursor = self.conn.cursor()
        
        cursor.execute("""
            DELETE FROM conversations WHERE id = ?
        """, (conversation_id,))
        
        self.conn.commit()
        
        return cursor.rowcount > 0
    
    def save_memory_store(self, store: MemoryStore):
        """Save entire memory store to database"""
        cursor = self.conn.cursor()
        
        # Clear existing memories
        cursor.execute("DELETE FROM memories")
        
        # Insert all memories
        for record in store.memories.values():
            tags_json = json.dumps(list(record.tags))
            metadata_json = json.dumps(record.metadata)
            
            cursor.execute("""
                INSERT INTO memories (
                    id, type, content, source, confidence,
                    tags, metadata, created_at, accessed_at,
                    access_count, ttl
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                record.id,
                record.type.value,
                record.content,
                record.source,
                record.confidence,
                tags_json,
                metadata_json,
                record.created_at.isoformat(),
                record.accessed_at.isoformat(),
                record.access_count,
                record.ttl
            ))
        
        self.conn.commit()
        logger.info(f"Saved {len(store.memories)} memories to database")
    
    def load_memory_store(self, store: MemoryStore):
        """Load memory store from database"""
        cursor = self.conn.cursor()
        
        cursor.execute("""
            SELECT * FROM memories
        """)
        
        store.clear()
        
        for row in cursor.fetchall():
            # Reconstruct memory record
            record_data = {
                "id": row["id"],
                "type": row["type"],
                "content": row["content"],
                "source": row["source"],
                "confidence": row["confidence"],
                "tags": json.loads(row["tags"]) if row["tags"] else [],
                "metadata": json.loads(row["metadata"]) if row["metadata"] else {},
                "created_at": row["created_at"],
                "accessed_at": row["accessed_at"],
                "access_count": row["access_count"],
                "ttl": row["ttl"]
            }
            
            record = MemoryRecord.from_dict(record_data)
            store.memories[record.id] = record
            store._index_record(record)
        
        logger.info(f"Loaded {len(store.memories)} memories from database")
    
    def save_vector_memory(self, vector_memory: VectorMemory):
        """Save vector memory to database"""
        cursor = self.conn.cursor()
        
        # Clear existing
        cursor.execute("DELETE FROM vector_memories")
        
        # Save each item
        for item in vector_memory.store.items.values():
            embedding_blob = pickle.dumps(item.embedding.vector)
            metadata_json = json.dumps(item.metadata)
            category = item.metadata.get("category")
            
            cursor.execute("""
                INSERT INTO vector_memories (
                    id, content, embedding, dimension,
                    model, category, metadata, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                item.id,
                item.content,
                embedding_blob,
                item.embedding.dimension,
                item.embedding.model,
                category,
                metadata_json,
                item.timestamp.isoformat()
            ))
        
        self.conn.commit()
        logger.info(f"Saved {len(vector_memory.store.items)} vector memories")
    
    def load_vector_memory(self, vector_memory: VectorMemory):
        """Load vector memory from database"""
        cursor = self.conn.cursor()
        
        cursor.execute("""
            SELECT * FROM vector_memories
        """)
        
        vector_memory.clear()
        
        for row in cursor.fetchall():
            # Reconstruct vector memory item
            from .vector_memory import VectorMemoryItem, Embedding
            
            embedding = Embedding(
                vector=pickle.loads(row["embedding"]),
                dimension=row["dimension"],
                model=row["model"] or "unknown"
            )
            
            item = VectorMemoryItem(
                id=row["id"],
                content=row["content"],
                embedding=embedding,
                metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                timestamp=datetime.fromisoformat(row["created_at"])
            )
            
            vector_memory.store.add(item)
            
            # Restore category index
            if row["category"]:
                if row["category"] not in vector_memory.categories:
                    vector_memory.categories[row["category"]] = []
                vector_memory.categories[row["category"]].append(item.id)
        
        logger.info(f"Loaded {len(vector_memory.store.items)} vector memories")
    
    def cleanup_old_memories(self, days: int = 30):
        """Remove memories older than specified days"""
        cursor = self.conn.cursor()
        
        cutoff = datetime.utcnow().timestamp() - (days * 86400)
        
        cursor.execute("""
            DELETE FROM memories
            WHERE datetime(created_at) < datetime(?, 'unixepoch')
        """, (cutoff,))
        
        cursor.execute("""
            DELETE FROM vector_memories
            WHERE datetime(created_at) < datetime(?, 'unixepoch')
        """, (cutoff,))
        
        self.conn.commit()
        
        logger.info(f"Cleaned up memories older than {days} days")
    
    def close(self):
        """Close database connection"""
        self.conn.close()


class MemoryPersistence:
    """
    High-level persistence interface for all memory types
    """
    
    def __init__(self, storage_dir: str = "./memory_storage"):
        """
        Initialize persistence layer
        
        Args:
            storage_dir: Directory for storing memory files
        """
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize database
        db_path = self.storage_dir / "memory.db"
        self.db = MemoryDatabase(str(db_path))
    
    def save_all(
        self,
        conversations: Optional[Dict[str, ConversationMemory]] = None,
        memory_store: Optional[MemoryStore] = None,
        vector_memory: Optional[VectorMemory] = None
    ):
        """Save all memory types"""
        # Save conversations
        if conversations:
            for conv_id, conv in conversations.items():
                self.db.save_conversation(conv)
        
        # Save memory store
        if memory_store:
            self.db.save_memory_store(memory_store)
        
        # Save vector memory
        if vector_memory:
            self.db.save_vector_memory(vector_memory)
        
        logger.info("Saved all memory components")
    
    def load_all(self) -> Dict[str, Any]:
        """Load all memory types"""
        result = {
            "conversations": {},
            "memory_store": None,
            "vector_memory": None
        }
        
        # Load conversations
        for conv_info in self.db.list_conversations():
            conv = self.db.load_conversation(conv_info["id"])
            if conv:
                result["conversations"][conv.conversation_id] = conv
        
        # Load memory store
        memory_store = MemoryStore()
        self.db.load_memory_store(memory_store)
        if memory_store.memories:
            result["memory_store"] = memory_store
        
        # Load vector memory
        vector_memory = VectorMemory()
        self.db.load_vector_memory(vector_memory)
        if vector_memory.store.items:
            result["vector_memory"] = vector_memory
        
        logger.info("Loaded all memory components")
        
        return result
    
    def export_to_file(self, filename: str = "memory_export.json"):
        """Export all memories to a file"""
        export_path = self.storage_dir / filename
        
        # Gather all data
        data = {
            "exported_at": datetime.utcnow().isoformat(),
            "conversations": [],
            "memories": [],
            "vector_memories": []
        }
        
        # Export conversations
        for conv_info in self.db.list_conversations():
            conv = self.db.load_conversation(conv_info["id"])
            if conv:
                data["conversations"].append(conv.export())
        
        # Export memory store
        memory_store = MemoryStore()
        self.db.load_memory_store(memory_store)
        if memory_store.memories:
            data["memories"] = [r.to_dict() for r in memory_store.memories.values()]
        
        # Export vector memory
        vector_memory = VectorMemory()
        self.db.load_vector_memory(vector_memory)
        if vector_memory.store.items:
            data["vector_memories"] = vector_memory.export()
        
        # Write to file
        with open(export_path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        
        logger.info(f"Exported memories to {export_path}")
        
        return str(export_path)
    
    def import_from_file(self, filename: str):
        """Import memories from a file"""
        import_path = self.storage_dir / filename
        
        if not import_path.exists():
            raise FileNotFoundError(f"Import file not found: {import_path}")
        
        with open(import_path, "r") as f:
            data = json.load(f)
        
        # Import conversations
        for conv_data in data.get("conversations", []):
            conv = ConversationMemory.import_from(conv_data)
            self.db.save_conversation(conv)
        
        # Import memory store
        if data.get("memories"):
            memory_store = MemoryStore()
            for record_data in data["memories"]:
                record = MemoryRecord.from_dict(record_data)
                memory_store.memories[record.id] = record
                memory_store._index_record(record)
            self.db.save_memory_store(memory_store)
        
        # Import vector memory
        if data.get("vector_memories"):
            vector_memory = VectorMemory()
            vector_memory.import_from(data["vector_memories"])
            self.db.save_vector_memory(vector_memory)
        
        logger.info(f"Imported memories from {import_path}")
    
    def cleanup(self, days: int = 30):
        """Clean up old memories"""
        self.db.cleanup_old_memories(days)
    
    def close(self):
        """Close persistence layer"""
        self.db.close()