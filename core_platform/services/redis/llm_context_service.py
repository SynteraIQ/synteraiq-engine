"""
LLM Context Service with Redis Caching

High-performance context management for LLM agents with:
- Fast context retrieval using Redis
- Context-aware message history (last 5 req/res pairs)
- Intelligent context compression
- Conversation state caching
- Performance optimization for agents
"""

import json
import hashlib
from typing import Dict, List, Optional, Any, Tuple, Union
from datetime import datetime, timedelta
from uuid import UUID
import asyncio
from dataclasses import dataclass
from enum import Enum

from .base_redis_client import BaseRedisClient
from .config import get_key_config
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class MessageRole(Enum):
    """Message roles in conversation"""
    SYSTEM = "system"
    USER = "user" 
    ASSISTANT = "assistant"
    FUNCTION = "function"
    TOOL = "tool"


@dataclass
class ContextMessage:
    """Lightweight message for context storage"""
    role: str
    content: str
    timestamp: str
    message_id: str
    tokens: Optional[int] = None
    metadata: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp,
            "message_id": self.message_id,
            "tokens": self.tokens,
            "metadata": self.metadata or {}
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ContextMessage":
        """Create from dictionary"""
        return cls(
            role=data["role"],
            content=data["content"],
            timestamp=data["timestamp"],
            message_id=data["message_id"],
            tokens=data.get("tokens"),
            metadata=data.get("metadata")
        )


@dataclass
class ConversationContext:
    """Fast conversation context for LLM calls"""
    conversation_id: str
    messages: List[ContextMessage]
    system_prompt: Optional[str] = None
    last_updated: Optional[str] = None
    total_tokens: int = 0
    metadata: Optional[Dict[str, Any]] = None
    
    @property
    def message_count(self) -> int:
        """Get the number of messages in the conversation"""
        return len(self.messages)
    
    def __getitem__(self, key: str):
        """Allow dictionary-style access for backward compatibility"""
        if key == "message_count":
            return self.message_count
        elif key == "messages":
            return [msg.to_dict() for msg in self.messages]
        elif hasattr(self, key):
            return getattr(self, key)
        else:
            raise KeyError(f"'{key}' not found in ConversationContext")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for caching"""
        return {
            "conversation_id": self.conversation_id,
            "messages": [msg.to_dict() for msg in self.messages],
            "system_prompt": self.system_prompt,
            "last_updated": self.last_updated,
            "total_tokens": self.total_tokens,
            "metadata": self.metadata or {}
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ConversationContext":
        """Create from dictionary"""
        return cls(
            conversation_id=data["conversation_id"],
            messages=[ContextMessage.from_dict(msg) for msg in data.get("messages", [])],
            system_prompt=data.get("system_prompt"),
            last_updated=data.get("last_updated"),
            total_tokens=data.get("total_tokens", 0),
            metadata=data.get("metadata")
        )


class LLMContextService:
    """
    High-performance LLM context service with Redis caching
    
    Features:
    - Fast context retrieval (< 5ms)
    - Context-aware message history (configurable, default 5 pairs)
    - Intelligent context compression
    - Response caching with content-based keys
    - Performance monitoring
    """
    
    def __init__(self, redis_client: Optional[BaseRedisClient] = None):
        self.redis = redis_client or BaseRedisClient()
        self.key_config = get_key_config()
        
        # Configuration
        self.max_context_pairs = 5  # Number of req/res pairs to keep
        self.max_context_tokens = 4000  # Max tokens in context
        self.context_ttl = 3600  # 1 hour TTL for contexts
        self.response_ttl = 7200  # 2 hours TTL for responses
        
        # Performance tracking
        self._cache_hits = 0
        self._cache_misses = 0
        self._context_builds = 0
    
    async def initialize(self) -> bool:
        """Initialize the service"""
        return await self.redis.initialize()
    
    async def close(self) -> None:
        """Close the service"""
        await self.redis.close()
    
    def _get_conversation_key(self, conversation_id: str) -> str:
        """Generate conversation context cache key"""
        return self.key_config.get_key("llm", "context", conversation_id)
    
    def _get_response_key(self, prompt_hash: str, model: str, params_hash: str) -> str:
        """Generate response cache key"""
        return self.key_config.get_key("llm", "response", model, prompt_hash, params_hash)
    
    def _hash_content(self, content: str) -> str:
        """Generate hash for content"""
        return hashlib.md5(content.encode()).hexdigest()[:16]
    
    def _estimate_tokens(self, text: str) -> int:
        """Rough token estimation (1 token ≈ 4 characters)"""
        return len(text) // 4
    
    async def get_conversation_context(
        self,
        conversation_id: str,
        include_system_prompt: bool = True
    ) -> Optional[ConversationContext]:
        """
        Get cached conversation context
        
        Args:
            conversation_id: Conversation identifier
            include_system_prompt: Whether to include system prompt
            
        Returns:
            Conversation context or None if not cached
        """
        try:
            cache_key = self._get_conversation_key(conversation_id)
            cached_data = await self.redis.get(cache_key)
            
            if cached_data:
                context = ConversationContext.from_dict(cached_data)
                self._cache_hits += 1
                
                logger.debug(f"Context cache hit: {conversation_id}")
                return context
            
            self._cache_misses += 1
            return None
            
        except Exception as e:
            logger.error(f"Error getting conversation context {conversation_id}: {e}")
            return None
    
    async def update_conversation_context(
        self,
        conversation_id: str,
        user_message: str,
        assistant_response: str,
        system_prompt: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Update conversation context with new message pair
        
        Args:
            conversation_id: Conversation identifier
            user_message: User's message
            assistant_response: Assistant's response
            system_prompt: Optional system prompt
            metadata: Optional metadata
            
        Returns:
            True if successful
        """
        try:
            logger.info(f"💾 LLMContextService: Updating conversation context for {conversation_id}")
            logger.info(f"   User: {user_message[:100]}{'...' if len(user_message) > 100 else ''}")
            logger.info(f"   Assistant: {assistant_response[:100]}{'...' if len(assistant_response) > 100 else ''}")
            
            # Get existing context or create new
            context = await self.get_conversation_context(conversation_id)
            
            if not context:
                context = ConversationContext(
                    conversation_id=conversation_id,
                    messages=[],
                    system_prompt=system_prompt,
                    metadata=metadata or {}
                )
            
            # Update system prompt if provided
            if system_prompt:
                context.system_prompt = system_prompt
            
            # Create new messages
            timestamp = datetime.utcnow().isoformat()
            
            user_msg = ContextMessage(
                role=MessageRole.USER.value,
                content=user_message,
                timestamp=timestamp,
                message_id=f"user_{self._hash_content(user_message)}_{timestamp}",
                tokens=self._estimate_tokens(user_message)
            )
            
            assistant_msg = ContextMessage(
                role=MessageRole.ASSISTANT.value,
                content=assistant_response,
                timestamp=timestamp,
                message_id=f"assistant_{self._hash_content(assistant_response)}_{timestamp}",
                tokens=self._estimate_tokens(assistant_response)
            )
            
            # Add messages to context
            context.messages.extend([user_msg, assistant_msg])
            
            # Trim context to maintain size limits
            self._trim_context(context)
            
            # Update metadata
            context.last_updated = timestamp
            context.total_tokens = sum(msg.tokens or 0 for msg in context.messages)
            
            # Cache the updated context
            cache_key = self._get_conversation_key(conversation_id)
            success = await self.redis.set(cache_key, context.to_dict(), ttl=self.context_ttl)
            
            if success:
                logger.info(f"✅ LLMContextService: Context saved to Redis")
                logger.info(f"   📍 Key: {cache_key}")
                logger.info(f"   📊 Total messages: {len(context.messages)}")
                logger.info(f"   🏷️  Total tokens: {context.total_tokens}")
                logger.info(f"   ⏰ TTL: {self.context_ttl}s")
            else:
                logger.error(f"❌ LLMContextService: Failed to save context to Redis for {conversation_id}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error updating conversation context {conversation_id}: {e}")
            return False
    
    def _trim_context(self, context: ConversationContext) -> None:
        """
        Trim context to maintain performance
        
        Keeps the most recent N request/response pairs while respecting token limits.
        """
        # Sort messages by timestamp (newest first)
        context.messages.sort(key=lambda m: m.timestamp, reverse=True)
        
        # Group into request/response pairs
        pairs = []
        current_pair = []
        
        for msg in context.messages:
            if msg.role == MessageRole.USER.value:
                if current_pair:
                    pairs.append(current_pair)
                current_pair = [msg]
            elif msg.role == MessageRole.ASSISTANT.value and current_pair:
                current_pair.append(msg)
                pairs.append(current_pair)
                current_pair = []
        
        # Add any remaining unpaired message
        if current_pair:
            pairs.append(current_pair)
        
        # Keep only the most recent pairs
        recent_pairs = pairs[:self.max_context_pairs]
        
        # Flatten back to messages
        trimmed_messages = []
        total_tokens = 0
        
        for pair in recent_pairs:
            pair_tokens = sum(msg.tokens or 0 for msg in pair)
            
            # Check token limit
            if total_tokens + pair_tokens > self.max_context_tokens:
                break
                
            trimmed_messages.extend(pair)
            total_tokens += pair_tokens
        
        # Sort back to chronological order
        trimmed_messages.sort(key=lambda m: m.timestamp)
        context.messages = trimmed_messages
    
    async def get_llm_context(
        self,
        conversation_id: str,
        additional_context: Optional[str] = None,
        max_tokens: Optional[int] = None
    ) -> List[Dict[str, str]]:
        """
        Get formatted context for LLM API call
        
        Args:
            conversation_id: Conversation identifier
            additional_context: Additional context to include
            max_tokens: Override max tokens
            
        Returns:
            List of messages formatted for LLM API
        """
        try:
            context = await self.get_conversation_context(conversation_id)
            
            if not context:
                # Return minimal context
                messages = []
                if additional_context:
                    messages.append({"role": "system", "content": additional_context})
                return messages
            
            messages = []
            token_limit = max_tokens or self.max_context_tokens
            current_tokens = 0
            
            # Add system prompt if available
            if context.system_prompt:
                messages.append({"role": "system", "content": context.system_prompt})
                current_tokens += self._estimate_tokens(context.system_prompt)
            
            # Add additional context
            if additional_context:
                additional_content = f"\nAdditional context: {additional_context}"
                if messages and messages[-1]["role"] == "system":
                    messages[-1]["content"] += additional_content
                else:
                    messages.append({"role": "system", "content": additional_context})
                current_tokens += self._estimate_tokens(additional_context)
            
            # Add conversation messages (they should already be trimmed)
            for msg in context.messages:
                msg_tokens = msg.tokens or self._estimate_tokens(msg.content)
                
                if current_tokens + msg_tokens > token_limit:
                    break
                
                messages.append({
                    "role": msg.role,
                    "content": msg.content
                })
                current_tokens += msg_tokens
            
            self._context_builds += 1
            logger.info(f"🔗 LLMContextService: Built context for {conversation_id}")
            logger.info(f"   📊 {len(messages)} messages, {current_tokens} tokens")
            
            return messages
            
        except Exception as e:
            logger.error(f"Error building LLM context {conversation_id}: {e}")
            return []
    
    async def cache_response(
        self,
        prompt: str,
        response: str,
        model: str,
        params: Optional[Dict[str, Any]] = None,
        conversation_id: Optional[str] = None
    ) -> bool:
        """
        Cache LLM response
        
        Args:
            prompt: The input prompt
            response: LLM response
            model: Model used
            params: Model parameters
            conversation_id: Optional conversation ID
            
        Returns:
            True if cached successfully
        """
        try:
            params = params or {}
            prompt_hash = self._hash_content(prompt)
            params_hash = self._hash_content(json.dumps(params, sort_keys=True))
            
            cache_key = self._get_response_key(prompt_hash, model, params_hash)
            
            cache_data = {
                "response": response,
                "model": model,
                "params": params,
                "conversation_id": conversation_id,
                "cached_at": datetime.utcnow().isoformat(),
                "prompt_hash": prompt_hash
            }
            
            success = await self.redis.set(cache_key, cache_data, ttl=self.response_ttl)
            
            if success:
                logger.debug(f"Response cached: {model} - {prompt_hash}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error caching response: {e}")
            return False
    
    async def get_cached_response(
        self,
        prompt: str,
        model: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """
        Get cached LLM response
        
        Args:
            prompt: The input prompt
            model: Model to use
            params: Model parameters
            
        Returns:
            Cached response or None
        """
        try:
            params = params or {}
            prompt_hash = self._hash_content(prompt)
            params_hash = self._hash_content(json.dumps(params, sort_keys=True))
            
            cache_key = self._get_response_key(prompt_hash, model, params_hash)
            cached_data = await self.redis.get(cache_key)
            
            if cached_data:
                self._cache_hits += 1
                logger.debug(f"Response cache hit: {model} - {prompt_hash}")
                return cached_data.get("response")
            
            self._cache_misses += 1
            return None
            
        except Exception as e:
            logger.error(f"Error getting cached response: {e}")
            return None
    
    async def invalidate_conversation(self, conversation_id: str) -> bool:
        """
        Invalidate conversation context
        
        Args:
            conversation_id: Conversation to invalidate
            
        Returns:
            True if successful
        """
        try:
            cache_key = self._get_conversation_key(conversation_id)
            return await self.redis.delete(cache_key) > 0
            
        except Exception as e:
            logger.error(f"Error invalidating conversation {conversation_id}: {e}")
            return False
    
    async def get_conversation_stats(self, conversation_id: str) -> Dict[str, Any]:
        """
        Get conversation statistics
        
        Args:
            conversation_id: Conversation identifier
            
        Returns:
            Statistics dictionary
        """
        try:
            context = await self.get_conversation_context(conversation_id)
            
            if not context:
                return {"error": "Conversation not found"}
            
            # Count messages by role
            role_counts = {}
            for msg in context.messages:
                role = msg.role
                role_counts[role] = role_counts.get(role, 0) + 1
            
            # Calculate message pairs
            user_messages = role_counts.get(MessageRole.USER.value, 0)
            assistant_messages = role_counts.get(MessageRole.ASSISTANT.value, 0)
            pairs = min(user_messages, assistant_messages)
            
            return {
                "conversation_id": conversation_id,
                "total_messages": len(context.messages),
                "message_pairs": pairs,
                "total_tokens": context.total_tokens,
                "last_updated": context.last_updated,
                "messages_by_role": role_counts,
                "has_system_prompt": bool(context.system_prompt)
            }
            
        except Exception as e:
            logger.error(f"Error getting conversation stats {conversation_id}: {e}")
            return {"error": str(e)}
    
    async def list_conversations(self, limit: int = 50) -> List[str]:
        """
        List active conversations
        
        Args:
            limit: Maximum number to return
            
        Returns:
            List of conversation IDs
        """
        try:
            pattern = self.key_config.get_key("llm", "context", "*")
            keys = await self.redis.scan_keys(pattern, count=limit)
            
            # Extract conversation IDs from keys
            conversations = []
            prefix = self.key_config.get_key("llm", "context", "")
            
            for key in keys:
                if key.startswith(prefix):
                    conv_id = key[len(prefix):]
                    conversations.append(conv_id)
            
            return conversations[:limit]
            
        except Exception as e:
            logger.error(f"Error listing conversations: {e}")
            return []
    
    def get_service_stats(self) -> Dict[str, Any]:
        """Get service performance statistics"""
        total_requests = self._cache_hits + self._cache_misses
        hit_rate = (self._cache_hits / total_requests * 100) if total_requests > 0 else 0
        
        return {
            "cache_hits": self._cache_hits,
            "cache_misses": self._cache_misses,
            "hit_rate_percent": round(hit_rate, 2),
            "context_builds": self._context_builds,
            "total_requests": total_requests,
            "configuration": {
                "max_context_pairs": self.max_context_pairs,
                "max_context_tokens": self.max_context_tokens,
                "context_ttl": self.context_ttl,
                "response_ttl": self.response_ttl
            }
        }
    
    async def clear_all_conversations(self) -> int:
        """
        Clear all conversation contexts (use with caution!)
        
        Returns:
            Number of conversations cleared
        """
        try:
            pattern = self.key_config.get_key("llm", "context", "*")
            keys = await self.redis.scan_keys(pattern)
            
            if keys:
                deleted = await self.redis.delete(*keys)
                logger.warning(f"Cleared {deleted} conversation contexts")
                return deleted
            
            return 0
            
        except Exception as e:
            logger.error(f"Error clearing conversations: {e}")
            return 0


# Export the service
__all__ = ["LLMContextService", "ContextMessage", "ConversationContext", "MessageRole"]
