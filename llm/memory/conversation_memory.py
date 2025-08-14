"""
Conversation Memory Management

Manages conversation history with intelligent trimming and summarization.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from enum import Enum
import json
import hashlib


class MessageRole(Enum):
    """Message roles in conversation"""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    FUNCTION = "function"
    TOOL = "tool"


@dataclass
class Message:
    """Single message in conversation"""
    role: MessageRole
    content: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    metadata: Optional[Dict[str, Any]] = None
    tokens: Optional[int] = None
    embedding: Optional[List[float]] = None  # For semantic search
    message_id: Optional[str] = None
    
    def __post_init__(self):
        """Generate message ID if not provided"""
        if not self.message_id:
            content_hash = hashlib.md5(
                f"{self.role.value}:{self.content}:{self.timestamp.isoformat()}".encode()
            ).hexdigest()[:12]
            self.message_id = f"msg_{content_hash}"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API calls"""
        return {
            "role": self.role.value,
            "content": self.content,
            "message_id": self.message_id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "metadata": self.metadata
        }
    
    def estimate_tokens(self) -> int:
        """Estimate token count"""
        if self.tokens:
            return self.tokens
        # Rough estimate: 1 token per 4 characters
        self.tokens = len(self.content) // 4
        return self.tokens
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Message":
        """Create from dictionary"""
        return cls(
            role=MessageRole(data["role"]),
            content=data["content"],
            timestamp=datetime.fromisoformat(data["timestamp"]) if data.get("timestamp") else datetime.utcnow(),
            metadata=data.get("metadata"),
            tokens=data.get("tokens"),
            message_id=data.get("message_id")
        )


@dataclass
class ConversationSummary:
    """Summary of conversation segment"""
    start_message_id: str
    end_message_id: str
    message_count: int
    summary_text: str
    key_points: List[str]
    created_at: datetime = field(default_factory=datetime.utcnow)
    tokens_saved: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "start_message_id": self.start_message_id,
            "end_message_id": self.end_message_id,
            "message_count": self.message_count,
            "summary_text": self.summary_text,
            "key_points": self.key_points,
            "created_at": self.created_at.isoformat(),
            "tokens_saved": self.tokens_saved
        }


class ConversationMemory:
    """
    Manages conversation history with intelligent memory management
    """
    
    def __init__(
        self,
        conversation_id: str,
        max_messages: int = 50,
        max_tokens: int = 8000,
        auto_summarize: bool = True,
        summarize_threshold: int = 20  # Summarize after N messages
    ):
        self.conversation_id = conversation_id
        self.max_messages = max_messages
        self.max_tokens = max_tokens
        self.auto_summarize = auto_summarize
        self.summarize_threshold = summarize_threshold
        
        self.messages: List[Message] = []
        self.summaries: List[ConversationSummary] = []
        self.metadata: Dict[str, Any] = {
            "created_at": datetime.utcnow().isoformat(),
            "total_messages": 0,
            "total_tokens": 0
        }
        
        # Track important messages (pinned)
        self.pinned_messages: List[str] = []
        
    def add_message(
        self,
        role: MessageRole,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        pin: bool = False
    ) -> Message:
        """Add a message to conversation"""
        message = Message(
            role=role,
            content=content,
            metadata=metadata
        )
        
        self.messages.append(message)
        
        if pin:
            self.pinned_messages.append(message.message_id)
        
        # Update metadata
        self.metadata["total_messages"] += 1
        self.metadata["total_tokens"] += message.estimate_tokens()
        self.metadata["last_updated"] = datetime.utcnow().isoformat()
        
        # Check if we need to trim or summarize
        self._manage_memory()
        
        return message
    
    def get_context(
        self,
        system_prompt: Optional[str] = None,
        include_summaries: bool = True,
        max_tokens: Optional[int] = None
    ) -> List[Dict[str, str]]:
        """
        Get conversation context for LLM
        
        Args:
            system_prompt: Optional system prompt to include
            include_summaries: Whether to include conversation summaries
            max_tokens: Override max tokens for this context
            
        Returns:
            List of message dictionaries for LLM
        """
        context = []
        token_limit = max_tokens or self.max_tokens
        current_tokens = 0
        
        # Add system prompt
        if system_prompt:
            context.append({"role": "system", "content": system_prompt})
            current_tokens += len(system_prompt) // 4
        
        # Add summaries if available
        if include_summaries and self.summaries:
            summary_text = self._format_summaries()
            if summary_text:
                context.append({
                    "role": "system",
                    "content": f"Previous conversation summary:\n{summary_text}"
                })
                current_tokens += len(summary_text) // 4
        
        # Add pinned messages first
        for msg_id in self.pinned_messages:
            msg = self._get_message_by_id(msg_id)
            if msg and current_tokens + msg.estimate_tokens() < token_limit:
                context.append(msg.to_dict())
                current_tokens += msg.estimate_tokens()
        
        # Add recent messages (in reverse to prioritize latest)
        for msg in reversed(self.messages):
            if msg.message_id in self.pinned_messages:
                continue  # Already added
                
            msg_tokens = msg.estimate_tokens()
            if current_tokens + msg_tokens >= token_limit:
                break
                
            # Insert at appropriate position (after system/summary but before user messages)
            insert_pos = len([m for m in context if m.get("role") in ["system"]])
            context.insert(insert_pos, msg.to_dict())
            current_tokens += msg_tokens
        
        return context
    
    def _manage_memory(self):
        """Manage memory by trimming or summarizing old messages"""
        # Check message count
        if len(self.messages) > self.max_messages:
            if self.auto_summarize and len(self.messages) >= self.summarize_threshold:
                self._summarize_old_messages()
            else:
                self._trim_messages()
        
        # Check token count
        total_tokens = sum(m.estimate_tokens() for m in self.messages)
        if total_tokens > self.max_tokens:
            if self.auto_summarize:
                self._summarize_old_messages()
            else:
                self._trim_by_tokens()
    
    def _trim_messages(self):
        """Trim oldest non-pinned messages"""
        while len(self.messages) > self.max_messages:
            # Find oldest non-pinned message
            for i, msg in enumerate(self.messages):
                if msg.message_id not in self.pinned_messages:
                    self.messages.pop(i)
                    break
            else:
                # All messages are pinned, remove oldest anyway
                removed = self.messages.pop(0)
                if removed.message_id in self.pinned_messages:
                    self.pinned_messages.remove(removed.message_id)
    
    def _trim_by_tokens(self):
        """Trim messages to stay within token limit"""
        total_tokens = sum(m.estimate_tokens() for m in self.messages)
        
        while total_tokens > self.max_tokens and self.messages:
            # Remove oldest non-pinned message
            for i, msg in enumerate(self.messages):
                if msg.message_id not in self.pinned_messages:
                    removed = self.messages.pop(i)
                    total_tokens -= removed.estimate_tokens()
                    break
            else:
                # All pinned, remove oldest
                removed = self.messages.pop(0)
                total_tokens -= removed.estimate_tokens()
                if removed.message_id in self.pinned_messages:
                    self.pinned_messages.remove(removed.message_id)
    
    def _summarize_old_messages(self):
        """Summarize old messages (placeholder for LLM summarization)"""
        if len(self.messages) < self.summarize_threshold:
            return
        
        # Take first N messages to summarize
        messages_to_summarize = self.messages[:self.summarize_threshold]
        
        # Create summary (in production, use LLM)
        summary = self._create_summary(messages_to_summarize)
        
        if summary:
            self.summaries.append(summary)
            
            # Remove summarized messages (except pinned)
            self.messages = [
                m for m in self.messages[self.summarize_threshold:]
            ] + [
                m for m in messages_to_summarize
                if m.message_id in self.pinned_messages
            ]
    
    def _create_summary(self, messages: List[Message]) -> ConversationSummary:
        """Create summary of messages (placeholder for LLM)"""
        # In production, this would use LLM to generate summary
        key_points = []
        
        # Extract key points from messages
        for msg in messages:
            if msg.role == MessageRole.USER:
                # User questions/requests are key
                key_points.append(f"User: {msg.content[:100]}...")
            elif msg.role == MessageRole.ASSISTANT and len(key_points) < 5:
                # Include some assistant responses
                key_points.append(f"Assistant: {msg.content[:100]}...")
        
        summary_text = f"Conversation segment with {len(messages)} messages. "
        summary_text += f"Topics discussed: {', '.join(key_points[:3])}"
        
        tokens_saved = sum(m.estimate_tokens() for m in messages) - len(summary_text) // 4
        
        return ConversationSummary(
            start_message_id=messages[0].message_id,
            end_message_id=messages[-1].message_id,
            message_count=len(messages),
            summary_text=summary_text,
            key_points=key_points[:5],
            tokens_saved=tokens_saved
        )
    
    def _format_summaries(self) -> str:
        """Format summaries for context"""
        if not self.summaries:
            return ""
        
        summary_parts = []
        for summary in self.summaries[-3:]:  # Last 3 summaries
            summary_parts.append(summary.summary_text)
            if summary.key_points:
                summary_parts.append("Key points: " + "; ".join(summary.key_points[:3]))
        
        return "\n".join(summary_parts)
    
    def _get_message_by_id(self, message_id: str) -> Optional[Message]:
        """Get message by ID"""
        for msg in self.messages:
            if msg.message_id == message_id:
                return msg
        return None
    
    def search_messages(
        self,
        query: str,
        limit: int = 10,
        role_filter: Optional[MessageRole] = None
    ) -> List[Message]:
        """Search messages by content"""
        results = []
        query_lower = query.lower()
        
        for msg in self.messages:
            if role_filter and msg.role != role_filter:
                continue
                
            if query_lower in msg.content.lower():
                results.append(msg)
                if len(results) >= limit:
                    break
        
        return results
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get conversation statistics"""
        role_counts = {}
        for msg in self.messages:
            role = msg.role.value
            role_counts[role] = role_counts.get(role, 0) + 1
        
        return {
            "conversation_id": self.conversation_id,
            "total_messages": len(self.messages),
            "total_summaries": len(self.summaries),
            "total_tokens": sum(m.estimate_tokens() for m in self.messages),
            "tokens_saved": sum(s.tokens_saved for s in self.summaries),
            "message_by_role": role_counts,
            "pinned_messages": len(self.pinned_messages),
            "created_at": self.metadata.get("created_at"),
            "last_updated": self.metadata.get("last_updated")
        }
    
    def export(self) -> Dict[str, Any]:
        """Export conversation for persistence"""
        return {
            "conversation_id": self.conversation_id,
            "messages": [m.to_dict() for m in self.messages],
            "summaries": [s.to_dict() for s in self.summaries],
            "pinned_messages": self.pinned_messages,
            "metadata": self.metadata,
            "config": {
                "max_messages": self.max_messages,
                "max_tokens": self.max_tokens,
                "auto_summarize": self.auto_summarize,
                "summarize_threshold": self.summarize_threshold
            }
        }
    
    @classmethod
    def import_from(cls, data: Dict[str, Any]) -> "ConversationMemory":
        """Import conversation from exported data"""
        config = data.get("config", {})
        
        memory = cls(
            conversation_id=data["conversation_id"],
            max_messages=config.get("max_messages", 50),
            max_tokens=config.get("max_tokens", 8000),
            auto_summarize=config.get("auto_summarize", True),
            summarize_threshold=config.get("summarize_threshold", 20)
        )
        
        # Import messages
        for msg_data in data.get("messages", []):
            msg = Message.from_dict(msg_data)
            memory.messages.append(msg)
        
        # Import summaries
        for summary_data in data.get("summaries", []):
            summary = ConversationSummary(
                start_message_id=summary_data["start_message_id"],
                end_message_id=summary_data["end_message_id"],
                message_count=summary_data["message_count"],
                summary_text=summary_data["summary_text"],
                key_points=summary_data["key_points"],
                created_at=datetime.fromisoformat(summary_data["created_at"]),
                tokens_saved=summary_data.get("tokens_saved", 0)
            )
            memory.summaries.append(summary)
        
        memory.pinned_messages = data.get("pinned_messages", [])
        memory.metadata = data.get("metadata", {})
        
        return memory
    
    def clear(self, keep_summaries: bool = False):
        """Clear conversation memory"""
        self.messages.clear()
        self.pinned_messages.clear()
        
        if not keep_summaries:
            self.summaries.clear()
        
        self.metadata["total_messages"] = 0
        self.metadata["total_tokens"] = 0
        self.metadata["cleared_at"] = datetime.utcnow().isoformat()