from abc import ABC, abstractmethod
from typing import List, Optional

from ..model.chat import ChatMessage


class BaseContextManager(ABC):
    """Abstract base class for context managers that handle chat history."""
    
    @abstractmethod
    def store_message(self, session_id: str, message: ChatMessage) -> None:
        """Store a chat message for a given session."""
        pass
    
    @abstractmethod
    def get_chat_history(self, session_id: str, limit: Optional[int] = None) -> List[ChatMessage]:
        """Retrieve chat history for a session, optionally limited to recent messages."""
        pass
    
    @abstractmethod
    def clear_session(self, session_id: str) -> None:
        """Clear all messages for a session."""
        pass
    
    @abstractmethod
    def delete_message(self, session_id: str, message_index: int) -> None:
        """Delete a specific message from a session by index."""
        pass
    
    @abstractmethod
    def get_session_ids(self) -> List[str]:
        """Get list of all active session IDs."""
        pass
    
    @abstractmethod
    def session_exists(self, session_id: str) -> bool:
        """Check if a session exists."""
        pass
