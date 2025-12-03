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
from .client_manager import get_shared_redis_client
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
    active_filters: Optional[Dict[str, Any]] = None  # For conversational filter refinement
    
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
        result = {
            "conversation_id": self.conversation_id,
            "messages": [msg.to_dict() for msg in self.messages],
            "system_prompt": self.system_prompt,
            "last_updated": self.last_updated,
            "total_tokens": self.total_tokens,
            "metadata": self.metadata or {},
            "active_filters": self.active_filters or {}
        }
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ConversationContext":
        """Create from dictionary"""
        return cls(
            conversation_id=data["conversation_id"],
            messages=[ContextMessage.from_dict(msg) for msg in data.get("messages", [])],
            system_prompt=data.get("system_prompt"),
            last_updated=data.get("last_updated"),
            total_tokens=data.get("total_tokens", 0),
            metadata=data.get("metadata"),
            active_filters=data.get("active_filters")
        )


class LLMContextService:
    """
    High-performance LLM context service with Redis caching
    
    Features:
    - Fast context retrieval (< 5ms)
    - Context-aware message history (configurable, default 5 pairs)
    - Intelligent context compression
    - Response caching with content-based keys
    - Tool result caching for function calls
    - Agent creation caching for faster instantiation
    - Performance monitoring
    """
    
    def __init__(self, redis_client: Optional[BaseRedisClient] = None):
        self.redis = redis_client
        self._uses_shared_client = False
        self.key_config = get_key_config()
        
        # Configuration
        self.max_context_pairs = 10  # Number of req/res pairs to keep (increased from 5 to 10 for better context)
        self.max_context_tokens = 8000  # Max tokens in context (increased from 4000 to accommodate more history)
        self.context_ttl = 3600  # 1 hour TTL for contexts
        self.response_ttl = 7200  # 2 hours TTL for responses
        self.tool_result_ttl = 1800  # 30 minutes TTL for tool results
        self.agent_cache_ttl = 3600  # 1 hour TTL for agent instances
        self.agent_config_ttl = 7200  # 2 hours TTL for agent configurations
        
        # Performance tracking
        self._cache_hits = 0
        self._cache_misses = 0
        self._context_builds = 0
        self._tool_cache_hits = 0
        self._tool_cache_misses = 0
        self._agent_cache_hits = 0
        self._agent_cache_misses = 0
    
    async def initialize(self) -> bool:
        """Initialize the service"""
        if self.redis is None:
            try:
                self.redis = await get_shared_redis_client()
                self._uses_shared_client = True
                return True
            except Exception as exc:
                logger.error(f"Failed to initialize shared Redis client: {exc}")
                return False
        
        if not self.redis._initialized:  # type: ignore[attr-defined]
            return await self.redis.initialize()
        
        return True
    
    async def close(self) -> None:
        """Close the service"""
        if not self.redis:
            return
        
        if self._uses_shared_client:
            return
        
        await self.redis.close()
    
    def _get_conversation_key(self, conversation_id: str) -> str:
        """Generate conversation context cache key"""
        return self.key_config.get_key("llm", "context", conversation_id)
    
    def _get_response_key(self, prompt_hash: str, model: str, params_hash: str) -> str:
        """Generate response cache key"""
        return self.key_config.get_key("llm", "response", model, prompt_hash, params_hash)
    
    def _get_tool_result_key(self, tool_name: str, args_hash: str) -> str:
        """Generate tool result cache key"""
        return self.key_config.get_key("llm", "tool", tool_name, args_hash)
    
    def _get_agent_instance_key(self, agent_name: str, config_hash: str) -> str:
        """Generate agent instance cache key"""
        return self.key_config.get_key("llm", "agent", "instance", agent_name, config_hash)
    
    def _get_agent_config_key(self, agent_name: str, config_hash: str) -> str:
        """Generate agent configuration cache key"""
        return self.key_config.get_key("llm", "agent", "config", agent_name, config_hash)
    
    def _get_agent_metadata_key(self, agent_name: str) -> str:
        """Generate agent metadata cache key"""
        return self.key_config.get_key("llm", "agent", "metadata", agent_name)
    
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
    
    async def update_active_filters(
        self,
        conversation_id: str,
        entity_type: str,
        filters: Dict[str, Any]
    ) -> bool:
        """
        Update active filters for conversational refinement.
        
        Args:
            conversation_id: Conversation identifier
            entity_type: Entity type (users, proposals, etc.)
            filters: Active filters for this entity
            
        Returns:
            True if successful
        """
        try:
            context = await self.get_conversation_context(conversation_id)
            if not context:
                context = ConversationContext(
                    conversation_id=conversation_id,
                    messages=[],
                    active_filters={"entity_type": entity_type, "filters": filters}
                )
            else:
                if not context.active_filters:
                    context.active_filters = {}
                context.active_filters["entity_type"] = entity_type
                context.active_filters["filters"] = filters
            
            # Save updated context
            key = self.key_config.get_key("conversation", "context", conversation_id)
            await self.redis.set(key, context.to_dict(), ttl=self.ttl)
            
            logger.info(f"Updated active filters for {conversation_id}: entity={entity_type}, filters={filters}")
            return True
        except Exception as e:
            logger.error(f"Error updating active filters for {conversation_id}: {e}")
            return False
    
    async def get_active_filters(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        """
        Get active filters from conversation context.
        
        Args:
            conversation_id: Conversation identifier
            
        Returns:
            Active filters dict with entity_type and filters, or None
        """
        try:
            context = await self.get_conversation_context(conversation_id)
            return context.active_filters if context else None
        except Exception as e:
            logger.error(f"Error getting active filters for {conversation_id}: {e}")
            return None
    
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
    
    # ============================================================================
    # TOOL RESULT CACHING METHODS
    # ============================================================================
    
    async def get_cached_tool_result(
        self,
        tool_name: str,
        tool_args: Dict[str, Any]
    ) -> Optional[Any]:
        """
        Get cached tool result
        
        Args:
            tool_name: Name of the tool/function
            tool_args: Tool arguments dictionary
            
        Returns:
            Cached result if found, None otherwise
        """
        try:
            # Generate cache key from tool name and args
            args_json = json.dumps(tool_args, sort_keys=True)
            args_hash = self._hash_content(args_json)
            cache_key = self._get_tool_result_key(tool_name, args_hash)
            
            # Get from cache
            cached_data = await self.redis.get(cache_key)
            
            if cached_data:
                self._tool_cache_hits += 1
                logger.info(f"🔧 Tool cache HIT: {tool_name}")
                logger.debug(f"   Cache key: {cache_key}")
                logger.debug(f"   Args: {tool_args}")
                return cached_data.get("result")
            
            self._tool_cache_misses += 1
            logger.debug(f"🔧 Tool cache MISS: {tool_name}")
            return None
            
        except Exception as e:
            logger.error(f"Error getting cached tool result for {tool_name}: {e}")
            self._tool_cache_misses += 1
            return None
    
    async def cache_tool_result(
        self,
        tool_name: str,
        tool_args: Dict[str, Any],
        result: Any,
        ttl: Optional[int] = None
    ) -> bool:
        """
        Cache tool result
        
        Args:
            tool_name: Name of the tool/function
            tool_args: Tool arguments dictionary
            result: Tool execution result
            ttl: Optional TTL override (uses default if not provided)
            
        Returns:
            True if cached successfully
        """
        try:
            # Generate cache key
            args_json = json.dumps(tool_args, sort_keys=True)
            args_hash = self._hash_content(args_json)
            cache_key = self._get_tool_result_key(tool_name, args_hash)
            
            # Prepare cache data
            cache_data = {
                "tool_name": tool_name,
                "args": tool_args,
                "args_hash": args_hash,
                "result": result,
                "cached_at": datetime.utcnow().isoformat(),
                "cache_version": "1.0"
            }
            
            # Use provided TTL or default
            cache_ttl = ttl or self.tool_result_ttl
            
            # Cache the result
            success = await self.redis.set(cache_key, cache_data, ttl=cache_ttl)
            
            if success:
                logger.info(f"💾 Tool result cached: {tool_name}")
                logger.debug(f"   Cache key: {cache_key}")
                logger.debug(f"   TTL: {cache_ttl}s")
                logger.debug(f"   Args: {tool_args}")
                logger.debug(f"   Result type: {type(result).__name__}")
            else:
                logger.error(f"❌ Failed to cache tool result: {tool_name}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error caching tool result for {tool_name}: {e}")
            return False
    
    async def invalidate_tool_cache(
        self,
        tool_name: Optional[str] = None,
        tool_args: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Invalidate tool cache entries
        
        Args:
            tool_name: Specific tool name to invalidate (all tools if None)
            tool_args: Specific tool args to invalidate (all args if None)
            
        Returns:
            Number of cache entries invalidated
        """
        try:
            if tool_name and tool_args:
                # Invalidate specific tool call
                args_json = json.dumps(tool_args, sort_keys=True)
                args_hash = self._hash_content(args_json)
                cache_key = self._get_tool_result_key(tool_name, args_hash)
                
                deleted = await self.redis.delete(cache_key)
                if deleted:
                    logger.info(f"🗑️ Invalidated tool cache: {tool_name} with specific args")
                
                return deleted
                
            elif tool_name:
                # Invalidate all cache entries for a specific tool
                pattern = self.key_config.get_key("llm", "tool", tool_name, "*")
                keys = await self.redis.scan_keys(pattern)
                
                if keys:
                    deleted = await self.redis.delete(*keys)
                    logger.info(f"🗑️ Invalidated {deleted} cache entries for tool: {tool_name}")
                    return deleted
                
                return 0
                
            else:
                # Invalidate all tool cache entries
                pattern = self.key_config.get_key("llm", "tool", "*")
                keys = await self.redis.scan_keys(pattern)
                
                if keys:
                    deleted = await self.redis.delete(*keys)
                    logger.info(f"🗑️ Invalidated {deleted} tool cache entries (all tools)")
                    return deleted
                
                return 0
                
        except Exception as e:
            logger.error(f"Error invalidating tool cache: {e}")
            return 0
    
    def get_tool_cache_stats(self) -> Dict[str, Any]:
        """Get tool cache statistics"""
        total_tool_requests = self._tool_cache_hits + self._tool_cache_misses
        tool_hit_rate = (self._tool_cache_hits / total_tool_requests * 100) if total_tool_requests > 0 else 0
        
        return {
            "tool_cache_hits": self._tool_cache_hits,
            "tool_cache_misses": self._tool_cache_misses,
            "tool_hit_rate_percent": round(tool_hit_rate, 2),
            "total_tool_requests": total_tool_requests
        }
    
    # ============================================================================
    # AGENT CREATION CACHING METHODS
    # ============================================================================
    
    async def get_cached_agent_instance(
        self,
        agent_name: str,
        agent_config: Optional[Dict[str, Any]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Get cached agent instance data
        
        Args:
            agent_name: Name/type of the agent
            agent_config: Agent configuration dictionary
            
        Returns:
            Cached agent instance data if found, None otherwise
        """
        try:
            # Generate cache key from agent name and config
            config_json = json.dumps(agent_config or {}, sort_keys=True)
            config_hash = self._hash_content(config_json)
            cache_key = self._get_agent_instance_key(agent_name, config_hash)
            
            # Get from cache
            cached_data = await self.redis.get(cache_key)
            
            if cached_data:
                self._agent_cache_hits += 1
                logger.info(f"🤖 Agent cache HIT: {agent_name}")
                logger.debug(f"   Cache key: {cache_key}")
                logger.debug(f"   Config hash: {config_hash}")
                return cached_data
            
            self._agent_cache_misses += 1
            logger.debug(f"🤖 Agent cache MISS: {agent_name}")
            return None
            
        except Exception as e:
            logger.error(f"Error getting cached agent instance for {agent_name}: {e}")
            self._agent_cache_misses += 1
            return None
    
    async def cache_agent_instance(
        self,
        agent_name: str,
        agent_config: Optional[Dict[str, Any]] = None,
        instance_data: Optional[Dict[str, Any]] = None,
        agent_class: Optional[str] = None,
        initialization_time: Optional[float] = None,
        ttl: Optional[int] = None
    ) -> bool:
        """
        Cache agent instance data for faster re-creation
        
        Args:
            agent_name: Name/type of the agent
            agent_config: Agent configuration dictionary
            instance_data: Serializable instance data (state, settings, etc.)
            agent_class: Full class path for the agent
            initialization_time: Time taken for initialization
            ttl: Optional TTL override (uses default if not provided)
            
        Returns:
            True if cached successfully
        """
        try:
            # Generate cache key
            config_json = json.dumps(agent_config or {}, sort_keys=True)
            config_hash = self._hash_content(config_json)
            cache_key = self._get_agent_instance_key(agent_name, config_hash)
            
            # Prepare cache data
            cache_data = {
                "agent_name": agent_name,
                "agent_class": agent_class,
                "config": agent_config or {},
                "config_hash": config_hash,
                "instance_data": instance_data or {},
                "initialization_time": initialization_time,
                "cached_at": datetime.utcnow().isoformat(),
                "cache_version": "1.0"
            }
            
            # Use provided TTL or default
            cache_ttl = ttl or self.agent_cache_ttl
            
            # Cache the agent data
            success = await self.redis.set(cache_key, cache_data, ttl=cache_ttl)
            
            if success:
                logger.info(f"💾 Agent instance cached: {agent_name}")
                logger.debug(f"   Cache key: {cache_key}")
                logger.debug(f"   TTL: {cache_ttl}s")
                logger.debug(f"   Config hash: {config_hash}")
                if initialization_time:
                    logger.debug(f"   Init time: {initialization_time:.3f}s")
            else:
                logger.error(f"❌ Failed to cache agent instance: {agent_name}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error caching agent instance for {agent_name}: {e}")
            return False
    
    async def get_cached_agent_config(
        self,
        agent_name: str,
        config_signature: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get cached agent configuration
        
        Args:
            agent_name: Name/type of the agent
            config_signature: Unique signature for the configuration
            
        Returns:
            Cached configuration if found, None otherwise
        """
        try:
            config_hash = self._hash_content(config_signature)
            cache_key = self._get_agent_config_key(agent_name, config_hash)
            
            cached_config = await self.redis.get(cache_key)
            
            if cached_config:
                logger.info(f"⚙️ Agent config cache HIT: {agent_name}")
                return cached_config.get("config")
            
            logger.debug(f"⚙️ Agent config cache MISS: {agent_name}")
            return None
            
        except Exception as e:
            logger.error(f"Error getting cached agent config for {agent_name}: {e}")
            return None
    
    async def cache_agent_config(
        self,
        agent_name: str,
        config_signature: str,
        config: Dict[str, Any],
        ttl: Optional[int] = None
    ) -> bool:
        """
        Cache agent configuration
        
        Args:
            agent_name: Name/type of the agent
            config_signature: Unique signature for the configuration
            config: Configuration dictionary to cache
            ttl: Optional TTL override
            
        Returns:
            True if cached successfully
        """
        try:
            config_hash = self._hash_content(config_signature)
            cache_key = self._get_agent_config_key(agent_name, config_hash)
            
            cache_data = {
                "agent_name": agent_name,
                "config": config,
                "config_signature": config_signature,
                "config_hash": config_hash,
                "cached_at": datetime.utcnow().isoformat()
            }
            
            cache_ttl = ttl or self.agent_config_ttl
            success = await self.redis.set(cache_key, cache_data, ttl=cache_ttl)
            
            if success:
                logger.info(f"💾 Agent config cached: {agent_name}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error caching agent config for {agent_name}: {e}")
            return False
    
    async def get_cached_agent_metadata(
        self,
        agent_name: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get cached agent metadata (capabilities, requirements, etc.)
        
        Args:
            agent_name: Name/type of the agent
            
        Returns:
            Cached metadata if found, None otherwise
        """
        try:
            cache_key = self._get_agent_metadata_key(agent_name)
            cached_metadata = await self.redis.get(cache_key)
            
            if cached_metadata:
                logger.debug(f"📋 Agent metadata cache HIT: {agent_name}")
                return cached_metadata
            
            logger.debug(f"📋 Agent metadata cache MISS: {agent_name}")
            return None
            
        except Exception as e:
            logger.error(f"Error getting cached agent metadata for {agent_name}: {e}")
            return None
    
    async def cache_agent_metadata(
        self,
        agent_name: str,
        metadata: Dict[str, Any],
        ttl: Optional[int] = None
    ) -> bool:
        """
        Cache agent metadata
        
        Args:
            agent_name: Name/type of the agent
            metadata: Metadata dictionary (capabilities, requirements, etc.)
            ttl: Optional TTL override
            
        Returns:
            True if cached successfully
        """
        try:
            cache_key = self._get_agent_metadata_key(agent_name)
            
            cache_data = {
                "agent_name": agent_name,
                "metadata": metadata,
                "cached_at": datetime.utcnow().isoformat()
            }
            
            cache_ttl = ttl or self.agent_config_ttl  # Use config TTL for metadata
            success = await self.redis.set(cache_key, cache_data, ttl=cache_ttl)
            
            if success:
                logger.debug(f"💾 Agent metadata cached: {agent_name}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error caching agent metadata for {agent_name}: {e}")
            return False
    
    async def invalidate_agent_cache(
        self,
        agent_name: Optional[str] = None,
        agent_config: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Invalidate agent cache entries
        
        Args:
            agent_name: Specific agent name to invalidate (all agents if None)
            agent_config: Specific agent config to invalidate (all configs if None)
            
        Returns:
            Number of cache entries invalidated
        """
        try:
            if agent_name and agent_config:
                # Invalidate specific agent instance
                config_json = json.dumps(agent_config, sort_keys=True)
                config_hash = self._hash_content(config_json)
                
                keys_to_delete = [
                    self._get_agent_instance_key(agent_name, config_hash),
                    self._get_agent_config_key(agent_name, config_hash)
                ]
                
                deleted = 0
                for key in keys_to_delete:
                    deleted += await self.redis.delete(key)
                
                if deleted > 0:
                    logger.info(f"🗑️ Invalidated {deleted} agent cache entries for {agent_name}")
                
                return deleted
                
            elif agent_name:
                # Invalidate all cache entries for a specific agent
                patterns = [
                    self.key_config.get_key("llm", "agent", "instance", agent_name, "*"),
                    self.key_config.get_key("llm", "agent", "config", agent_name, "*"),
                    self._get_agent_metadata_key(agent_name)
                ]
                
                deleted = 0
                for pattern in patterns:
                    keys = await self.redis.scan_keys(pattern)
                    if keys:
                        deleted += await self.redis.delete(*keys)
                
                if deleted > 0:
                    logger.info(f"🗑️ Invalidated {deleted} cache entries for agent: {agent_name}")
                
                return deleted
                
            else:
                # Invalidate all agent cache entries
                pattern = self.key_config.get_key("llm", "agent", "*")
                keys = await self.redis.scan_keys(pattern)
                
                if keys:
                    deleted = await self.redis.delete(*keys)
                    logger.info(f"🗑️ Invalidated {deleted} agent cache entries (all agents)")
                    return deleted
                
                return 0
                
        except Exception as e:
            logger.error(f"Error invalidating agent cache: {e}")
            return 0
    
    def get_agent_cache_stats(self) -> Dict[str, Any]:
        """Get agent cache statistics"""
        total_agent_requests = self._agent_cache_hits + self._agent_cache_misses
        agent_hit_rate = (self._agent_cache_hits / total_agent_requests * 100) if total_agent_requests > 0 else 0
        
        return {
            "agent_cache_hits": self._agent_cache_hits,
            "agent_cache_misses": self._agent_cache_misses,
            "agent_hit_rate_percent": round(agent_hit_rate, 2),
            "total_agent_requests": total_agent_requests
        }
    
    def get_service_stats(self) -> Dict[str, Any]:
        """Get service performance statistics"""
        total_requests = self._cache_hits + self._cache_misses
        hit_rate = (self._cache_hits / total_requests * 100) if total_requests > 0 else 0
        
        # Tool cache stats
        tool_stats = self.get_tool_cache_stats()
        
        # Agent cache stats
        agent_stats = self.get_agent_cache_stats()
        
        return {
            "cache_hits": self._cache_hits,
            "cache_misses": self._cache_misses,
            "hit_rate_percent": round(hit_rate, 2),
            "context_builds": self._context_builds,
            "total_requests": total_requests,
            "tool_cache": tool_stats,
            "agent_cache": agent_stats,
            "configuration": {
                "max_context_pairs": self.max_context_pairs,
                "max_context_tokens": self.max_context_tokens,
                "context_ttl": self.context_ttl,
                "response_ttl": self.response_ttl,
                "tool_result_ttl": self.tool_result_ttl,
                "agent_cache_ttl": self.agent_cache_ttl,
                "agent_config_ttl": self.agent_config_ttl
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
