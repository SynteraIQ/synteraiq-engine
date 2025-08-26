"""
Enhanced LLM Client with Streaming and Improved Features
"""

import hashlib
import json
import logging
import time
from typing import Dict, Any, Optional, List, Union, Tuple
from dataclasses import dataclass
from enum import Enum

from .base import (
    BaseLLMProvider,
    LLMRequest,
    LLMResponse,
    LLMMessage,
    ModelSize,
    LLMError,
)
from .providers.claude import ClaudeProvider
from .providers.openai import OpenAIProvider
from .router import IntelligentRouter, RoutingCriteria, TaskType as RouterTaskType
from .prompts import FinOpsPrompts, PromptChain, FinOpsChains
from .memory import MemoryManager, MessageRole
from .metrics import CostTracker, PerformanceMonitor
from .parser import OutputParser, OutputFormat

logger = logging.getLogger(__name__)


class TaskType(Enum):
    """Types of tasks for automatic model selection"""
    EXTRACTION = "extraction"      # Extract specific data
    GENERATION = "generation"      # Generate new content
    ANALYSIS = "analysis"          # Analyze and reason
    CLASSIFICATION = "classification"  # Classify/categorize
    SUMMARIZATION = "summarization"    # Summarize content
    VALIDATION = "validation"      # Validate data
    REASONING = "reasoning"        # Multi-step reasoning
    CONVERSATION = "conversation"  # Interactive conversation


@dataclass
class LLMExecutorRequest:
    """Request from orchestrator's LLMExecutor"""
    task_type: str
    prompt: Optional[str] = None
    template_name: Optional[str] = None
    template_vars: Optional[Dict[str, Any]] = None
    context: Optional[Dict[str, Any]] = None
    conversation_id: Optional[str] = None
    user_id: Optional[str] = None
    output_format: Optional[OutputFormat] = None
    schema: Optional[Dict[str, Any]] = None
    max_cost: Optional[float] = None
    max_latency_ms: Optional[int] = None
    cache_enabled: bool = True
    stream: bool = False  # Enable streaming responses
    compliance_hint: Optional[str] = None  # For compliance routing


class EnhancedLLMClient:
    """
    Enhanced LLM Client with intelligent routing and advanced features
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize enhanced LLM client
        
        Args:
            config: Configuration dictionary
        """
        self.config = config or {}
        self.providers: Dict[str, BaseLLMProvider] = {}
        self.router: Optional[IntelligentRouter] = None
        self.memory_managers: Dict[str, MemoryManager] = {}  # Store per conversation
        self.cost_tracker = CostTracker()
        self.performance_monitor = PerformanceMonitor()
        self.output_parser = OutputParser()
        self._cache: Dict[str, Any] = {}
        self._setup_providers()
    
    def _get_or_create_memory(self, conversation_id: str) -> MemoryManager:
        """Get or create a memory manager for a conversation"""
        if conversation_id not in self.memory_managers:
            self.memory_managers[conversation_id] = MemoryManager(conversation_id)
        return self.memory_managers[conversation_id]
    
    def _setup_providers(self):
        """Setup configured providers"""
        import os
        
        # Setup Claude if configured
        claude_key = self.config.get("claude_api_key") or os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
        if claude_key:
            claude_config = self.config.get("claude_config", {})
            self.providers["claude"] = ClaudeProvider(claude_key, claude_config)
            logger.info("Initialized Claude provider")
        
        # Setup OpenAI if configured
        openai_key = self.config.get("openai_api_key") or os.getenv("OPENAI_API_KEY")
        if openai_key:
            openai_config = self.config.get("openai_config", {})
            self.providers["openai"] = OpenAIProvider(openai_key, openai_config)
            logger.info("Initialized OpenAI provider")
        
        if not self.providers:
            raise ValueError("No LLM providers configured. Set CLAUDE_API_KEY or OPENAI_API_KEY")
        
        # Initialize router with all providers
        self.router = IntelligentRouter(
            self.providers,
            cache_ttl=self.config.get("cache_ttl", 300),
            cache_size=self.config.get("cache_size", 256),
            enable_dedup=self.config.get("enable_dedup", True)
        )
    
    async def execute(self, request: LLMExecutorRequest) -> Dict[str, Any]:
        """
        Main entry point for orchestrator's LLMExecutor with streaming support
        
        Args:
            request: LLMExecutor request
            
        Returns:
            Dictionary with results and metadata
        """
        start_time = time.time()
        cache_key = self._get_cache_key(request)
        
        # Log LLM request being processed
        logger.info(
            "🎯 LLM CLIENT PROCESSING REQUEST",
            extra={
                "task_type": request.task_type,
                "has_prompt": bool(request.prompt),
                "template_name": request.template_name,
                "output_format": str(request.output_format) if request.output_format else None,
                "conversation_id": request.conversation_id,
                "user_id": request.user_id,
                "cache_enabled": request.cache_enabled,
                "llm_request": True
            }
        )
        
        try:
            # Build prompt from template if specified
            prompt = request.prompt
            if request.template_name:
                prompt = self._build_from_template(
                    request.template_name,
                    request.template_vars or {}
                )
            
            if not prompt:
                raise ValueError("No prompt or template provided")
            
            # Build messages with memory context
            system_prompt = self._get_system_prompt(request.task_type)
            messages: List[LLMMessage] = []
            
            if request.conversation_id:
                memory = self._get_or_create_memory(request.conversation_id)
                # Get memory context and normalize to LLMMessage
                for msg in memory.get_context(system_prompt):
                    messages.append(LLMMessage(
                        role=msg["role"],
                        content=msg["content"]
                    ))
                # Add current user message
                messages.append(LLMMessage(role="user", content=prompt))
                memory.add_message(MessageRole.USER, prompt)
            else:
                if system_prompt:
                    messages.append(LLMMessage(role="system", content=system_prompt))
                messages.append(LLMMessage(role="user", content=prompt))
            
            # Check cache (skip for streaming)
            if request.cache_enabled and not request.stream and cache_key in self._cache:
                logger.info(
                    "💾 CACHE HIT - No LLM API call needed",
                    extra={
                        "task_type": request.task_type,
                        "cache_key": cache_key[:16] + "...",
                        "user_id": request.user_id,
                        "llm_request": True,
                        "cached": True
                    }
                )
                cached = self._cache[cache_key]
                return {**cached, "cached": True}
            
            # Calculate context length for routing
            total_chars = sum(len(m.content) for m in messages)
            
            # Build routing criteria
            criteria = RoutingCriteria(
                task_type=self._to_router_task(request.task_type),
                context_length=total_chars,
                required_accuracy=0.9 if request.task_type in ["analysis", "reasoning"] else 0.8,
                max_latency_ms=request.max_latency_ms,
                max_cost_usd=request.max_cost,
                structured_output=(request.output_format == OutputFormat.JSON),
                streaming_required=request.stream,
                compliance_hint=request.compliance_hint or "any"
            )
            
            # Build LLM request
            # Use max_tokens and temperature from context if provided, otherwise use defaults
            max_tokens = self._get_max_tokens(request.task_type)
            if request.context and "max_tokens" in request.context:
                max_tokens = request.context["max_tokens"]
            
            temperature = self._get_temperature(request.task_type)    
            if request.context and "temperature" in request.context:
                temperature = request.context["temperature"]
                
            llm_request = LLMRequest(
                messages=messages,
                model=None,  # Router will select
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"} if request.output_format == OutputFormat.JSON else None,
                stream=request.stream,
                user_id=request.user_id,
                request_id=request.conversation_id,
                metadata={
                    "task_type": request.task_type,
                    "user_id": request.user_id
                }
            )
            
            # Execute via router
            if request.stream:
                # Handle streaming response
                text_parts: List[str] = []
                async for chunk in self.router.stream(criteria, llm_request):
                    text_parts.append(chunk)
                    # Could yield chunks here for real-time streaming
                
                # Build synthetic response for downstream processing
                response = LLMResponse(
                    content="".join(text_parts),
                    model="stream",
                    provider="router",
                    usage={"prompt": 0, "completion": 0}
                )
            else:
                # Regular execution with all router features
                response = await self.router.chat(criteria, llm_request)
            
            # Parse output if format specified
            parsed_result = None
            if request.output_format:
                # Try to get from metadata first (router may have parsed)
                if "json" in response.metadata:
                    parsed_result = response.metadata["json"]
                else:
                    parse_result = self.output_parser.parse(
                        response.content,
                        request.output_format,
                        request.schema
                    )
                    if parse_result.success:
                        parsed_result = parse_result.data
            
            # Calculate metrics
            latency_ms = int((time.time() - start_time) * 1000)
            prompt_tokens = response.usage.get("prompt", 0)
            completion_tokens = response.usage.get("completion", 0)
            total_tokens = response.total_tokens
            
            # Track costs and performance
            self.performance_monitor.record_latency(response.model, latency_ms)
            
            usage_record = self.cost_tracker.track(
                model=response.model,
                provider=response.provider,
                input_tokens=prompt_tokens,
                output_tokens=completion_tokens,
                latency_ms=latency_ms,
                task_type=request.task_type,
                conversation_id=request.conversation_id,
                user_id=request.user_id,
                cached=getattr(response, "cached", False)
            )
            
            # Update conversation memory with assistant response
            if request.conversation_id:
                memory = self._get_or_create_memory(request.conversation_id)
                memory.add_message(MessageRole.ASSISTANT, response.content)
            
            # Build result
            result = {
                "success": True,
                "content": response.content,
                "parsed": parsed_result,
                "model": response.model,
                "provider": response.provider,
                "tokens": {
                    "input": prompt_tokens,
                    "output": completion_tokens,
                    "total": total_tokens
                },
                "cost": response.cost_usd or usage_record.cost,
                "latency_ms": latency_ms,
                "cached": getattr(response, "cached", False),
                "self_healed": response.metadata.get("self_healed", False)
            }
            
            # Log successful LLM completion
            logger.info(
                "🎉 LLM REQUEST COMPLETED SUCCESSFULLY",
                extra={
                    "task_type": request.task_type,
                    "provider": response.provider,
                    "model": response.model,
                    "input_tokens": prompt_tokens,
                    "output_tokens": completion_tokens,
                    "total_tokens": total_tokens,
                    "cost_usd": response.cost_usd or usage_record.cost,
                    "latency_ms": latency_ms,
                    "cached": getattr(response, "cached", False),
                    "user_id": request.user_id,
                    "llm_request": True
                }
            )
            
            # Cache successful result (skip for streaming)
            if request.cache_enabled and not request.stream and not result["cached"]:
                self._cache[cache_key] = result
            
            return result
            
        except Exception as e:
            logger.error(f"LLM execution failed: {e}")
            latency_ms = int((time.time() - start_time) * 1000)
            
            # Track error
            self.cost_tracker.track(
                model="unknown",
                provider="unknown",
                input_tokens=0,
                output_tokens=0,
                latency_ms=latency_ms,
                task_type=request.task_type,
                conversation_id=request.conversation_id,
                user_id=request.user_id,
                error=str(e)
            )
            
            return {
                "success": False,
                "error": str(e),
                "content": None,
                "parsed": None,
                "cached": False,
                "latency_ms": latency_ms
            }
    
    def _to_router_task(self, task_type: str) -> RouterTaskType:
        """Convert task type to router task type"""
        mapping = {
            "extraction": RouterTaskType.EXTRACTION,
            "analysis": RouterTaskType.ANALYSIS,
            "generation": RouterTaskType.GENERATION,
            "classification": RouterTaskType.CLASSIFICATION,
            "summarization": RouterTaskType.SUMMARIZATION,
            "validation": RouterTaskType.VALIDATION,
            "conversation": RouterTaskType.CONVERSATION,
            "reasoning": RouterTaskType.REASONING,
        }
        return mapping.get(task_type.lower(), RouterTaskType.GENERATION)
    
    def _get_cache_key(self, request: LLMExecutorRequest) -> str:
        """Generate cache key using SHA256"""
        payload = {
            "task_type": request.task_type,
            "prompt": request.prompt,
            "template_name": request.template_name,
            "template_vars": request.template_vars,
            "output_format": request.output_format.value if request.output_format else None,
            "stream": request.stream,
            "compliance_hint": request.compliance_hint,
        }
        # Use SHA256 for better security
        payload_str = json.dumps(payload, sort_keys=True, default=str)
        return hashlib.sha256(payload_str.encode()).hexdigest()
    
    def _build_from_template(self, template_name: str, variables: Dict[str, Any]) -> str:
        """Build prompt from template"""
        # This would use the actual template system
        template = FinOpsPrompts.get_template(template_name)
        return template.format(**variables)
    
    def _get_system_prompt(self, task_type: str) -> Optional[str]:
        """Get system prompt for task type"""
        prompts = {
            "extraction": "You are a data extraction specialist. Extract information accurately and concisely.",
            "analysis": "You are an expert analyst. Provide thorough analysis with supporting evidence.",
            "generation": "You are a creative content generator. Produce high-quality, relevant content.",
            "classification": "You are a classification expert. Categorize items accurately.",
            "summarization": "You are a summarization specialist. Create concise, informative summaries.",
            "validation": "You are a validation expert. Verify data accuracy and consistency.",
            "reasoning": "You are a reasoning specialist. Use step-by-step logic to solve problems.",
            "conversation": "You are a helpful assistant. Engage in natural, informative conversation.",
        }
        return prompts.get(task_type.lower())
    
    def _get_temperature(self, task_type: str) -> float:
        """Get temperature for task type"""
        temperatures = {
            "extraction": 0.1,
            "classification": 0.1,
            "validation": 0.1,
            "analysis": 0.3,
            "summarization": 0.3,
            "reasoning": 0.5,
            "generation": 0.7,
            "conversation": 0.7,
        }
        return temperatures.get(task_type.lower(), 0.5)
    
    def _get_max_tokens(self, task_type: str) -> int:
        """Get max tokens for task type"""
        max_tokens = {
            "extraction": 2000,  # Increased for JSON extraction
            "classification": 50,
            "validation": 200,
            "summarization": 500,
            "conversation": 500,
            "analysis": 1000,
            "generation": 1000,
            "reasoning": 1500,
        }
        return max_tokens.get(task_type.lower(), 500)
    
    async def execute_chain(
        self,
        chain_name: str,
        initial_vars: Dict[str, Any],
        user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Execute a prompt chain"""
        # Get the chain
        if chain_name == "capex_approval":
            chain = FinOpsChains.capex_approval_chain()
        elif chain_name == "budget_planning":
            chain = FinOpsChains.budget_planning_chain()
        else:
            raise ValueError(f"Unknown chain: {chain_name}")
        
        results = []
        variables = dict(initial_vars)
        
        # Execute each step
        for i, step in enumerate(chain.steps):
            # Format prompt for this step
            prompt = chain.format_step(i, **variables)
            
            # Execute step
            request = LLMExecutorRequest(
                task_type=step.category.value,
                prompt=prompt,
                user_id=user_id,
                output_format=OutputFormat.JSON if step.output_format == "json" else None,
            )
            
            result = await self.execute(request)
            results.append(result)
            
            # Update variables with parsed result
            if result.get("success") and isinstance(result.get("parsed"), dict):
                chain.save_step_result(i, result["parsed"])
                variables.update(result["parsed"])
        
        return results
    
    def get_metrics(self, user_id: Optional[str] = None) -> Dict[str, Any]:
        """Get comprehensive metrics"""
        return {
            "costs": self.cost_tracker.get_metrics(user_id=user_id),
            "routing": self.router.get_routing_stats() if self.router else {},
            "memory": {"conversations": len(self.memory_managers)},
            "cache": {
                "size": len(self._cache),
                "hit_rate": self.router.cache.hit_rate if self.router else 0.0
            },
            "performance": self.performance_monitor.get_performance_summary()
        }
    
    def clear_cache(self):
        """Clear all caches"""
        self._cache.clear()
        if self.router:
            self.router.cache._data.clear()
    
    def set_budget_limit(self, user_id: str, limit: float):
        """Set budget limit for user"""
        self.cost_tracker.set_budget_limit(user_id, limit)
    
    def export_conversation(self, conversation_id: str) -> Optional[str]:
        """Export conversation history"""
        if conversation_id in self.memory_managers:
            return self.memory_managers[conversation_id].export_conversation(conversation_id)
        return None
    
    async def start(self):
        """Start background tasks"""
        if self.router:
            await self.router.start()
    
    async def stop(self):
        """Stop background tasks"""
        if self.router:
            await self.router.stop()


# Backwards compatible LLMClient
class LLMClient(EnhancedLLMClient):
    """Backwards compatible LLM client"""
    
    async def complete(
        self,
        prompt: str,
        model_size: Optional[ModelSize] = None,
        **kwargs
    ) -> LLMResponse:
        """Legacy complete method"""
        request = LLMExecutorRequest(
            task_type="generation",
            prompt=prompt,
            cache_enabled=kwargs.get("cache", True)
        )
        
        result = await self.execute(request)
        
        return LLMResponse(
            content=result.get("content", ""),
            model=result.get("model", "unknown"),
            provider=result.get("provider", "unknown"),
            usage={
                "prompt": result.get("tokens", {}).get("input", 0),
                "completion": result.get("tokens", {}).get("output", 0)
            },
            response_time=result.get("latency_ms", 0) / 1000.0,
            metadata={"cached": result.get("cached", False)},
            cost_usd=result.get("cost", 0.0)
        )
    
    async def extract(
        self,
        text: str,
        field: str,
        examples: Optional[List[Dict[str, str]]] = None,
        model_size: ModelSize = ModelSize.SMALL
    ) -> Tuple[Optional[str], float]:
        """Legacy extract method"""
        prompt = f"Extract {field} from: {text}"
        
        request = LLMExecutorRequest(
            task_type="extraction",
            prompt=prompt,
            output_format=OutputFormat.TEXT
        )
        
        result = await self.execute(request)
        
        if result.get("success") and result.get("content"):
            return result["content"].strip(), 0.85
        
        return None, 0.0


def create_llm_client(
    enable_routing: bool = True,
    enable_cache: bool = True,
    preset: Optional[str] = None,
    **config
) -> EnhancedLLMClient:
    """
    Factory function to create LLM client
    
    Args:
        enable_routing: Enable intelligent routing
        enable_cache: Enable response caching
        preset: Configuration preset (development/production)
        **config: Additional configuration
        
    Returns:
        Configured LLM client
    """
    # Apply preset if specified
    if preset == "development":
        config.update({
            "cache_ttl": 60,
            "cache_size": 100,
            "enable_dedup": False
        })
    elif preset == "production":
        config.update({
            "cache_ttl": 300,
            "cache_size": 500,
            "enable_dedup": True
        })
    
    # Override with specific flags
    if not enable_cache:
        config["cache_size"] = 0
    
    return EnhancedLLMClient(config)