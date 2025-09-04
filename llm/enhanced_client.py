"""
Enhanced LLM Client with Redis Context Caching

This client extends the existing LLM client with Redis-based context caching
for improved performance and context awareness.
"""

import asyncio
import time
from typing import Dict, Any, Optional, List, Union
from datetime import datetime
import logging

# Import existing LLM components
from .client import EnhancedLLMClient, LLMExecutorRequest, TaskType
from .base import LLMRequest, LLMResponse, LLMMessage

# Import Redis context service
from core_platform.services.redis.llm_context_service import (
    LLMContextService, 
    ConversationContext,
    MessageRole
)
from core_platform.services.redis import BaseRedisClient

logger = logging.getLogger(__name__)


class ContextAwareLLMClient:
    """
    Context-aware LLM client with Redis caching
    
    Features:
    - Fast context retrieval from Redis
    - Automatic context management (last 5 req/res pairs)
    - Response caching for identical requests
    - Performance monitoring
    - Backward compatibility with existing client
    """
    
    def __init__(self, redis_client: Optional[BaseRedisClient] = None):
        # Initialize existing client
        self.llm_client = EnhancedLLMClient()
        
        # Initialize Redis context service
        self.context_service = LLMContextService(redis_client)
        
        # Performance tracking
        self._context_enabled_calls = 0
        self._cached_responses = 0
        self._total_calls = 0
        
        # Configuration
        self.enable_context_caching = True
        self.enable_response_caching = True
        self.default_context_pairs = 5
        
    async def initialize(self) -> bool:
        """Initialize the enhanced client"""
        try:
            success = await self.context_service.initialize()
            if success:
                logger.info("ContextAwareLLMClient initialized successfully")
            else:
                logger.warning("Redis context service failed to initialize, continuing without caching")
            return success
        except Exception as e:
            logger.error(f"Failed to initialize ContextAwareLLMClient: {e}")
            return False
    
    async def close(self) -> None:
        """Close the client"""
        await self.context_service.close()
    
    async def execute_with_context(
        self,
        request: LLMExecutorRequest,
        conversation_id: Optional[str] = None,
        system_prompt: Optional[str] = None,
        include_context: bool = True,
        max_context_pairs: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Execute LLM request with context awareness
        
        Args:
            request: LLM executor request
            conversation_id: Conversation identifier for context
            system_prompt: System prompt to include
            include_context: Whether to include conversation context
            max_context_pairs: Override max context pairs
            
        Returns:
            LLM response with metadata
        """
        self._total_calls += 1
        start_time = time.time()
        
        try:
            logger.info(f"🎯 ContextAwareLLMClient: Starting execution for conversation {conversation_id}")
            logger.info(f"   Include context: {include_context}, Max pairs: {max_context_pairs or self.default_context_pairs}")
            
            # Build prompt with context if enabled
            if include_context and conversation_id and self.enable_context_caching:
                prompt = await self._build_contextual_prompt(
                    request, 
                    conversation_id, 
                    system_prompt,
                    max_context_pairs or self.default_context_pairs
                )
                self._context_enabled_calls += 1
            else:
                prompt = request.prompt or ""
                if system_prompt:
                    prompt = f"{system_prompt}\n\n{prompt}"
            
            # Check response cache
            cached_response = None
            if self.enable_response_caching and conversation_id:
                cached_response = await self.context_service.get_cached_response(
                    prompt=prompt,
                    model=getattr(request, 'model', None) or "default",
                    params=request.template_vars or {}
                )
            
            if cached_response:
                self._cached_responses += 1
                execution_time = time.time() - start_time
                
                logger.debug(f"Cache hit for conversation {conversation_id}")
                
                return {
                    "success": True,
                    "output": cached_response,
                    "cached": True,
                    "execution_time": execution_time,
                    "conversation_id": conversation_id,
                    "tokens_used": len(cached_response) // 4  # Rough estimate
                }
            
            # Execute with original client
            updated_request = LLMExecutorRequest(
                task_type=request.task_type,
                prompt=prompt,
                template_name=request.template_name,
                template_vars=request.template_vars,
                user_id=request.user_id,
                output_format=request.output_format,
                stream=getattr(request, 'stream', False),
                max_cost=getattr(request, 'max_cost', None),
                max_latency_ms=getattr(request, 'max_latency_ms', None)
            )
            
            result = await self.llm_client.execute(updated_request)
            execution_time = time.time() - start_time
            
            # Extract response text
            response_text = ""
            if result.get("success"):
                if isinstance(result.get("output"), str):
                    response_text = result["output"]
                elif isinstance(result.get("output"), dict):
                    response_text = result["output"].get("text", str(result["output"]))
                else:
                    response_text = str(result.get("output", ""))
                
                # Additional extraction attempts if still empty
                if not response_text:
                    # Try other possible keys
                    for key in ["content", "response", "message", "text"]:
                        if key in result:
                            response_text = str(result[key])
                            break
                    
                    # If still empty, use the full result as text
                    if not response_text and result.get("output"):
                        response_text = str(result["output"])
                
                logger.info(f"📄 ContextAwareLLMClient: Extracted response text (length: {len(response_text)})")
                if response_text:
                    logger.info(f"   Response preview: {response_text[:150]}{'...' if len(response_text) > 150 else ''}")
            
            # Update context and cache response
            logger.info(f"🔍 ContextAwareLLMClient: Checking context save conditions")
            logger.info(f"   conversation_id: {conversation_id}")
            logger.info(f"   response_text length: {len(response_text) if response_text else 0}")
            logger.info(f"   include_context: {include_context}")
            logger.info(f"   result success: {result.get('success', False)}")
            
            if conversation_id and response_text and include_context:
                logger.info(f"💾 ContextAwareLLMClient: Saving context for conversation {conversation_id}")
                logger.info(f"   User message: {(request.prompt or '')[:100]}{'...' if len(request.prompt or '') > 100 else ''}")
                logger.info(f"   Assistant response: {response_text[:100]}{'...' if len(response_text) > 100 else ''}")
                
                await self._update_conversation_context(
                    conversation_id=conversation_id,
                    user_message=request.prompt or "",
                    assistant_response=response_text,
                    system_prompt=system_prompt
                )
                
                # Cache the response
                if self.enable_response_caching:
                    await self.context_service.cache_response(
                        prompt=prompt,
                        response=response_text,
                        model=getattr(request, 'model', None) or "default",
                        params=request.template_vars or {},
                        conversation_id=conversation_id
                    )
            else:
                logger.info(f"⚠️  ContextAwareLLMClient: Context NOT saved")
                if not conversation_id:
                    logger.info(f"     Reason: No conversation_id provided")
                if not response_text:
                    logger.info(f"     Reason: No response text (length: {len(response_text) if response_text else 0})")
                if not include_context:
                    logger.info(f"     Reason: include_context is False")
            
            # Add metadata to result
            result.update({
                "cached": False,
                "execution_time": execution_time,
                "conversation_id": conversation_id,
                "context_enabled": include_context and conversation_id is not None
            })
            
            return result
            
        except Exception as e:
            logger.error(f"Error in execute_with_context: {e}")
            execution_time = time.time() - start_time
            
            return {
                "success": False,
                "error": str(e),
                "execution_time": execution_time,
                "conversation_id": conversation_id
            }
    
    async def _build_contextual_prompt(
        self,
        request: LLMExecutorRequest,
        conversation_id: str,
        system_prompt: Optional[str] = None,
        max_pairs: int = 5
    ) -> str:
        """
        Build prompt with conversation context
        
        Args:
            request: Original request
            conversation_id: Conversation identifier
            system_prompt: System prompt
            max_pairs: Maximum context pairs to include
            
        Returns:
            Contextual prompt
        """
        try:
            # Get conversation context
            logger.info(f"🔍 ContextAwareLLMClient: Retrieving context for conversation {conversation_id}")
            context_messages = await self.context_service.get_llm_context(
                conversation_id=conversation_id,
                additional_context=system_prompt
            )
            
            # Log retrieved context
            if not context_messages:
                logger.info(f"   📋 No previous context found for conversation {conversation_id}")
                base_prompt = request.prompt or ""
                if system_prompt:
                    return f"{system_prompt}\n\n{base_prompt}"
                return base_prompt
            else:
                logger.info(f"   📋 Retrieved {len(context_messages)} context messages for conversation {conversation_id}")
                for i, msg in enumerate(context_messages[-6:]):  # Log last 6 messages
                    role = msg.get("role", "unknown")
                    content = msg.get("content", "")[:80] + "..." if len(msg.get("content", "")) > 80 else msg.get("content", "")
                    logger.info(f"     {i+1}. [{role}] {content}")
            
            # Build contextual prompt
            prompt_parts = []
            
            # Add system messages first
            for msg in context_messages:
                if msg["role"] == "system":
                    prompt_parts.append(f"System: {msg['content']}")
            
            # Add conversation history (limited pairs)
            conversation_messages = [msg for msg in context_messages if msg["role"] in ["user", "assistant"]]
            
            # Take only the most recent pairs
            recent_messages = conversation_messages[-(max_pairs * 2):]
            
            if recent_messages:
                prompt_parts.append("\nPrevious conversation:")
                for msg in recent_messages:
                    role_label = "Human" if msg["role"] == "user" else "Assistant"
                    prompt_parts.append(f"{role_label}: {msg['content']}")
            
            # Add current request
            prompt_parts.append(f"\nHuman: {request.prompt}")
            prompt_parts.append("Assistant:")
            
            return "\n".join(prompt_parts)
            
        except Exception as e:
            logger.error(f"Error building contextual prompt: {e}")
            # Fallback to original prompt
            base_prompt = request.prompt or ""
            if system_prompt:
                return f"{system_prompt}\n\n{base_prompt}"
            return base_prompt
    
    async def _update_conversation_context(
        self,
        conversation_id: str,
        user_message: str,
        assistant_response: str,
        system_prompt: Optional[str] = None
    ) -> None:
        """Update conversation context in Redis"""
        try:
            await self.context_service.update_conversation_context(
                conversation_id=conversation_id,
                user_message=user_message,
                assistant_response=assistant_response,
                system_prompt=system_prompt
            )
        except Exception as e:
            logger.error(f"Error updating conversation context: {e}")
    
    async def get_conversation_context(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        """
        Get conversation context and statistics
        
        Args:
            conversation_id: Conversation identifier
            
        Returns:
            Context information or None
        """
        try:
            context = await self.context_service.get_conversation_context(conversation_id)
            if context:
                return {
                    "conversation_id": context.conversation_id,
                    "message_count": len(context.messages),
                    "total_tokens": context.total_tokens,
                    "last_updated": context.last_updated,
                    "has_system_prompt": bool(context.system_prompt),
                    "messages": [msg.to_dict() for msg in context.messages[-10:]]  # Last 10 messages
                }
            return None
        except Exception as e:
            logger.error(f"Error getting conversation context: {e}")
            return None
    
    async def clear_conversation(self, conversation_id: str) -> bool:
        """
        Clear conversation context
        
        Args:
            conversation_id: Conversation to clear
            
        Returns:
            True if successful
        """
        try:
            return await self.context_service.invalidate_conversation(conversation_id)
        except Exception as e:
            logger.error(f"Error clearing conversation: {e}")
            return False
    
    async def list_active_conversations(self, limit: int = 50) -> List[str]:
        """
        List active conversations
        
        Args:
            limit: Maximum number to return
            
        Returns:
            List of conversation IDs
        """
        try:
            return await self.context_service.list_conversations(limit)
        except Exception as e:
            logger.error(f"Error listing conversations: {e}")
            return []
    
    def configure_context(
        self,
        max_pairs: int = 5,
        enable_response_caching: bool = True,
        enable_context_caching: bool = True
    ) -> None:
        """
        Configure context behavior
        
        Args:
            max_pairs: Maximum request/response pairs to keep in context
            enable_response_caching: Whether to cache responses
            enable_context_caching: Whether to use context caching
        """
        self.default_context_pairs = max_pairs
        self.enable_response_caching = enable_response_caching
        self.enable_context_caching = enable_context_caching
        
        # Update context service configuration
        self.context_service.max_context_pairs = max_pairs
        
        logger.info(f"Context configuration updated: pairs={max_pairs}, "
                   f"response_cache={enable_response_caching}, "
                   f"context_cache={enable_context_caching}")
    
    def get_performance_stats(self) -> Dict[str, Any]:
        """Get performance statistics"""
        context_usage_rate = (self._context_enabled_calls / self._total_calls * 100) if self._total_calls > 0 else 0
        cache_hit_rate = (self._cached_responses / self._total_calls * 100) if self._total_calls > 0 else 0
        
        return {
            "total_calls": self._total_calls,
            "context_enabled_calls": self._context_enabled_calls,
            "cached_responses": self._cached_responses,
            "context_usage_rate_percent": round(context_usage_rate, 2),
            "cache_hit_rate_percent": round(cache_hit_rate, 2),
            "configuration": {
                "default_context_pairs": self.default_context_pairs,
                "response_caching_enabled": self.enable_response_caching,
                "context_caching_enabled": self.enable_context_caching
            },
            "context_service_stats": self.context_service.get_service_stats()
        }
    
    # Backward compatibility methods
    async def execute(self, request: LLMExecutorRequest) -> Dict[str, Any]:
        """
        Execute request with default settings (backward compatibility)
        
        Args:
            request: LLM executor request
            
        Returns:
            LLM response
        """
        # For backward compatibility, don't use context by default
        return await self.execute_with_context(request, include_context=False)
    
    async def execute_chain(
        self,
        chain_name: str,
        initial_vars: Dict[str, Any],
        user_id: Optional[str] = None,
        conversation_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute prompt chain with context awareness
        
        Args:
            chain_name: Chain to execute
            initial_vars: Initial variables
            user_id: User identifier
            conversation_id: Conversation identifier for context
            
        Returns:
            List of chain step results
        """
        try:
            # Use original client for chain execution
            # Context awareness is automatically handled if conversation_id is passed to individual steps
            return await self.llm_client.execute_chain(chain_name, initial_vars, user_id)
        except Exception as e:
            logger.error(f"Error executing chain {chain_name}: {e}")
            return [{"success": False, "error": str(e)}]


# Factory function for easy initialization
async def create_context_aware_client(redis_client: Optional[BaseRedisClient] = None) -> ContextAwareLLMClient:
    """
    Create and initialize a context-aware LLM client
    
    Args:
        redis_client: Optional Redis client
        
    Returns:
        Initialized ContextAwareLLMClient
    """
    client = ContextAwareLLMClient(redis_client)
    await client.initialize()
    return client


# Export the enhanced client
__all__ = ["ContextAwareLLMClient", "create_context_aware_client"]
