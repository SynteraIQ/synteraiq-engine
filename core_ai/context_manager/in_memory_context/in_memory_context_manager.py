from typing import List, Dict, Optional
from collections import defaultdict
import threading

from core_ai.context_manager.base_context_manager import BaseContextManager
from core_ai.model.chat import ChatMessage


class InMemoryContextManager(BaseContextManager):
    """In-memory implementation of context manager using RAM for chat history storage."""
    
    def __init__(self):
        """Initialize the in-memory context manager."""
        self._sessions: Dict[str, List[ChatMessage]] = defaultdict(list)
        self._lock = threading.RLock()  # Reentrant lock for thread safety
    
    def store_message(self, session_id: str, message: ChatMessage) -> None:
        """Store a chat message for a given session."""
        with self._lock:
            if not isinstance(message, ChatMessage):
                raise TypeError("message must be an instance of ChatMessage")
            
            self._sessions[session_id].append(message)
    
    def get_chat_history(self, session_id: str, limit: Optional[int] = None) -> List[ChatMessage]:
        """Retrieve chat history for a session, optionally limited to recent messages."""
        with self._lock:
            messages = self._sessions.get(session_id, [])
            
            if limit is not None and limit > 0:
                return messages[-limit:]  # Return last N messages
            
            return messages.copy()  # Return copy to prevent external modification
    
    def clear_session(self, session_id: str) -> None:
        """Clear all messages for a session."""
        with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
    
    def delete_message(self, session_id: str, message_index: int) -> None:
        """Delete a specific message from a session by index."""
        with self._lock:
            if session_id not in self._sessions:
                raise KeyError(f"Session '{session_id}' does not exist")
            
            messages = self._sessions[session_id]
            
            # Handle negative indexing
            if message_index < 0:
                message_index = len(messages) + message_index
            
            if 0 <= message_index < len(messages):
                del messages[message_index]
            else:
                raise IndexError(f"Message index {message_index} is out of range for session '{session_id}'")
    
    def get_session_ids(self) -> List[str]:
        """Get list of all active session IDs."""
        with self._lock:
            return list(self._sessions.keys())
    
    def session_exists(self, session_id: str) -> bool:
        """Check if a session exists."""
        with self._lock:
            return session_id in self._sessions
    
    def get_session_count(self) -> int:
        """Get the number of active sessions."""
        with self._lock:
            return len(self._sessions)
    
    def get_message_count(self, session_id: str) -> int:
        """Get the number of messages in a session."""
        with self._lock:
            return len(self._sessions.get(session_id, []))
    
    def clear_all_sessions(self) -> None:
        """Clear all sessions (useful for testing or maintenance)."""
        with self._lock:
            self._sessions.clear()
    
    def get_session_info(self, session_id: str) -> Dict[str, any]:
        """Get information about a session."""
        with self._lock:
            if session_id not in self._sessions:
                return {}
            
            messages = self._sessions[session_id]
            if not messages:
                return {
                    'session_id': session_id,
                    'message_count': 0,
                    'first_message_time': None,
                    'last_message_time': None
                }
            
            return {
                'session_id': session_id,
                'message_count': len(messages),
                'first_message_time': messages[0].timestamp,
                'last_message_time': messages[-1].timestamp
            }
