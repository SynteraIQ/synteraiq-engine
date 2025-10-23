from typing import Dict, Any, Optional
from datetime import datetime


class ChatMessage:
    """Represents a single chat message."""
    
    def __init__(self, role: str, content: str, timestamp: Optional[datetime] = None):
        """
        Initialize a chat message.
        
        Args:
            role: The role of the message sender ('user', 'assistant', 'system')
            content: The message content
            timestamp: When the message was created (defaults to now)
        """
        self.role = role
        self.content = content
        self.timestamp = timestamp or datetime.now()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert message to dictionary format."""
        return {
            'role': self.role,
            'content': self.content,
            'timestamp': self.timestamp.isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ChatMessage':
        """Create message from dictionary format."""
        return cls(
            role=data['role'],
            content=data['content'],
            timestamp=datetime.fromisoformat(data['timestamp']) if data.get('timestamp') else None
        )
    
    def __repr__(self) -> str:
        """String representation of the message."""
        return f"ChatMessage(role='{self.role}', content='{self.content[:50]}...', timestamp={self.timestamp})"
    
    def __str__(self) -> str:
        """Human-readable string representation."""
        return f"[{self.role}] {self.content}"
