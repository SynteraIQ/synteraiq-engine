"""
Enhanced LLM Client with Intelligent Routing and Advanced Features
"""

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
        self.memory_manager = MemoryManager()
        self.cost_tracker = CostTracker()
        self.performance_monitor = PerformanceMonitor()
        self.output_parser = OutputParser()
        self._cache: Dict[str, Any] = {}
        self._setup_providers()
        
    def _setup_providers(self):
        """Setup configured providers"""
        # Setup Claude if configured
        claude_key = self.config.get("claude_api_key")
        if not claude_key:
            import os
            claude_key = os.getenv("CLAUDE_API_KEY")
        
        if claude_key:
            claude_config = self.config.get("claude_config", {})
            self.providers["claude"] = ClaudeProvider(claude_key, claude_config)
            logger.info("Initialized Claude provider")
        
        # Setup OpenAI if configured
        openai_key = self.config.get("openai_api_key")
        if not openai_key:
            import os
            openai_key = os.getenv("OPENAI_API_KEY")
        
        if openai_key:
            openai_config = self.config.get("openai_config", {})
            self.providers["openai"] = OpenAIProvider(openai_key, openai_config)
            logger.info("Initialized OpenAI provider")
        
        # Setup router if multiple providers
        if len(self.providers) > 1:
            self.router = IntelligentRouter(self.providers)
            logger.info("Initialized intelligent router")
        elif not self.providers:
            raise ValueError("No LLM providers configured")
    
    async def execute(self, request: LLMExecutorRequest) -> Dict[str, Any]:
        """
        Main entry point for orchestrator's LLMExecutor
        
        Args:
            request: LLMExecutor request
            
        Returns:
            Dictionary with results and metadata
        """
        start_time = time.time()
        
        try:
            # Check cache if enabled
            if request.cache_enabled:
                cache_key = self._get_cache_key(request)
                if cache_key in self._cache:
                    logger.info(f"Cache hit for {request.task_type}")
                    return self._cache[cache_key]
            
            # Build prompt from template if specified
            if request.template_name:
                prompt = self._build_from_template(
                    request.template_name,
                    request.template_vars or {}
                )
            else:
                prompt = request.prompt
            
            if not prompt:
                raise ValueError("No prompt or template provided")
            
            # Get or create conversation memory
            memory = None
            if request.conversation_id:
                memory = self.memory_manager.get_or_create(request.conversation_id)
            
            # Route to appropriate provider and model
            provider, model = self._route_request(request, prompt)
            
            # Add system prompt based on task type
            system_prompt = self._get_system_prompt(request.task_type)
            
            # Build messages with memory context
            messages = []
            if memory:
                messages = memory.get_context(system_prompt)
                messages.append({"role": "user", "content": prompt})
            else:
                if system_prompt:
                    messages.append({"role": "system", "content": system_prompt})
                messages.append({"role": "user", "content": prompt})
            
            # Execute LLM request
            llm_request = LLMRequest(
                messages=[{"role": m["role"], "content": m["content"]} for m in messages],
                model=model,
                temperature=self._get_temperature(request.task_type),
                max_tokens=self._get_max_tokens(request.task_type),
            )
            
            response = await provider.complete(llm_request)
            
            # Parse output if format specified
            parsed_result = None
            if request.output_format:
                parse_result = self.output_parser.parse(
                    response.content,
                    request.output_format,
                    request.schema
                )
                if parse_result.success:
                    parsed_result = parse_result.data
            
            # Track costs and performance
            latency_ms = int((time.time() - start_time) * 1000)
            
            usage_record = self.cost_tracker.track(
                model=model,
                provider=provider.__class__.__name__.replace("Provider", "").lower(),
                input_tokens=response.input_tokens or 0,
                output_tokens=response.output_tokens or 0,
                latency_ms=latency_ms,
                task_type=request.task_type,
                conversation_id=request.conversation_id,
                user_id=request.user_id,
                cached=False
            )
            
            self.performance_monitor.record_latency(model, latency_ms)
            
            # Update conversation memory
            if memory:
                memory.add_message(MessageRole.ASSISTANT, response.content)
            
            # Build result
            result = {
                "success": True,
                "content": response.content,
                "parsed": parsed_result,
                "model": model,
                "provider": provider.__class__.__name__,
                "tokens": {
                    "input": response.input_tokens,
                    "output": response.output_tokens,
                    "total": (response.input_tokens or 0) + (response.output_tokens or 0)
                },
                "cost": usage_record.cost,
                "latency_ms": latency_ms,
                "cached": False
            }
            
            # Cache result
            if request.cache_enabled:
                self._cache[cache_key] = result
            
            return result
            
        except Exception as e:
            logger.error(f"LLM execution failed: {e}")
            
            # Track error
            if request.user_id:
                self.cost_tracker.track(
                    model="unknown",
                    provider="unknown",
                    input_tokens=0,
                    output_tokens=0,
                    latency_ms=int((time.time() - start_time) * 1000),
                    task_type=request.task_type,
                    user_id=request.user_id,
                    error=str(e)
                )
            
            return {
                "success": False,
                "error": str(e),
                "content": None,
                "parsed": None
            }
    
    def _route_request(
        self,
        request: LLMExecutorRequest,
        prompt: str
    ) -> Tuple[BaseLLMProvider, str]:
        """Route request to optimal provider and model"""
        if not self.router:
            # Single provider, use default model selection
            provider = next(iter(self.providers.values()))
            model_size = self._select_model_size(request.task_type)
            model = provider.get_model_for_size(model_size)
            return provider, model
        
        # Convert task type to router task type
        router_task_map = {
            "extraction": RouterTaskType.EXTRACTION,
            "analysis": RouterTaskType.ANALYSIS,
            "generation": RouterTaskType.GENERATION,
            "classification": RouterTaskType.CLASSIFICATION,
            "summarization": RouterTaskType.SUMMARIZATION,
            "validation": RouterTaskType.VALIDATION,
            "conversation": RouterTaskType.CONVERSATION,
            "reasoning": RouterTaskType.REASONING,
        }
        
        router_task = router_task_map.get(
            request.task_type.lower(),
            RouterTaskType.GENERATION
        )
        
        # Build routing criteria
        criteria = RoutingCriteria(
            task_type=router_task,
            context_length=len(prompt),
            required_accuracy=0.9 if "analysis" in request.task_type else 0.8,
            max_latency_ms=request.max_latency_ms,
            max_cost_usd=request.max_cost,
            structured_output=request.output_format == OutputFormat.JSON
        )
        
        return self.router.route(criteria)
    
    def _build_from_template(
        self,
        template_name: str,
        variables: Dict[str, Any]
    ) -> str:
        """Build prompt from template"""
        try:
            template = FinOpsPrompts.get_template(template_name)
            return template.format(**variables)
        except Exception as e:
            logger.error(f"Failed to build from template {template_name}: {e}")
            raise
    
    def _get_system_prompt(self, task_type: str) -> Optional[str]:
        """Get system prompt for task type"""
        prompts = {
            "extraction": FinOpsPrompts.SYSTEM_PROMPTS["data_extractor"],
            "analysis": FinOpsPrompts.SYSTEM_PROMPTS["proposal_analyst"],
            "generation": FinOpsPrompts.SYSTEM_PROMPTS["finance_expert"],
            "validation": FinOpsPrompts.SYSTEM_PROMPTS["data_extractor"],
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
            "generation": 0.7,
            "conversation": 0.7,
            "reasoning": 0.5,
        }
        return temperatures.get(task_type.lower(), 0.5)
    
    def _get_max_tokens(self, task_type: str) -> int:
        """Get max tokens for task type"""
        max_tokens = {
            "extraction": 200,
            "classification": 50,
            "validation": 200,
            "summarization": 500,
            "analysis": 1000,
            "generation": 1000,
            "conversation": 500,
            "reasoning": 1500,
        }
        return max_tokens.get(task_type.lower(), 500)
    
    def _select_model_size(self, task_type: str) -> ModelSize:
        """Select model size for task type"""
        size_map = {
            "extraction": ModelSize.SMALL,
            "classification": ModelSize.SMALL,
            "validation": ModelSize.SMALL,
            "summarization": ModelSize.MEDIUM,
            "generation": ModelSize.MEDIUM,
            "analysis": ModelSize.LARGE,
            "conversation": ModelSize.MEDIUM,
            "reasoning": ModelSize.LARGE,
        }
        return size_map.get(task_type.lower(), ModelSize.MEDIUM)
    
    def _get_cache_key(self, request: LLMExecutorRequest) -> str:
        """Generate cache key for request"""
        import hashlib
        
        key_data = {
            "task_type": request.task_type,
            "prompt": request.prompt,
            "template_name": request.template_name,
            "template_vars": request.template_vars,
            "output_format": request.output_format.value if request.output_format else None,
        }
        
        key_str = json.dumps(key_data, sort_keys=True, default=str)
        return hashlib.md5(key_str.encode()).hexdigest()
    
    async def execute_chain(
        self,
        chain_name: str,
        initial_vars: Dict[str, Any],
        user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute a prompt chain
        
        Args:
            chain_name: Name of the chain (e.g., "capex_approval")
            initial_vars: Initial variables for the chain
            user_id: Optional user ID for tracking
            
        Returns:
            List of results from each step
        """
        # Get chain
        if chain_name == "capex_approval":
            chain = FinOpsChains.capex_approval_chain()
        elif chain_name == "budget_planning":
            chain = FinOpsChains.budget_planning_chain()
        else:
            raise ValueError(f"Unknown chain: {chain_name}")
        
        results = []
        current_vars = initial_vars.copy()
        
        # Execute each step
        for i, step in enumerate(chain.steps):
            # Format prompt with current variables
            prompt = chain.format_step(i, **current_vars)
            
            # Execute step
            request = LLMExecutorRequest(
                task_type=step.category.value,
                prompt=prompt,
                user_id=user_id,
                output_format=OutputFormat.JSON if step.output_format == "json" else None
            )
            
            result = await self.execute(request)
            results.append(result)
            
            # Save result for next step
            if result["success"]:
                chain.save_step_result(i, result.get("parsed") or result["content"])
                # Update variables with parsed result if available
                if result.get("parsed") and isinstance(result["parsed"], dict):
                    current_vars.update(result["parsed"])
        
        return results
    
    def get_metrics(self, user_id: Optional[str] = None) -> Dict[str, Any]:
        """Get usage metrics"""
        return {
            "costs": self.cost_tracker.get_metrics(user_id=user_id),
            "routing": self.router.get_routing_stats() if self.router else {},
            "memory": self.memory_manager.get_stats(),
            "cache_size": len(self._cache),
        }
    
    def clear_cache(self):
        """Clear response cache"""
        self._cache.clear()
    
    def set_budget_limit(self, user_id: str, limit: float):
        """Set budget limit for user"""
        self.cost_tracker.set_budget_limit(user_id, limit)
    
    def export_conversation(self, conversation_id: str) -> Optional[str]:
        """Export conversation as JSON"""
        return self.memory_manager.export_conversation(conversation_id)


# Backward compatibility - keep simple LLMClient
class LLMClient(EnhancedLLMClient):
    """Simple LLMClient for backward compatibility"""
    
    async def complete(
        self,
        prompt: str,
        model_size: Optional[ModelSize] = None,
        **kwargs
    ) -> LLMResponse:
        """Simple completion interface for backward compatibility"""
        request = LLMExecutorRequest(
            task_type="generation",
            prompt=prompt,
            cache_enabled=kwargs.get("cache", True)
        )
        
        result = await self.execute(request)
        
        # Convert to LLMResponse for compatibility
        return LLMResponse(
            content=result.get("content", ""),
            input_tokens=result.get("tokens", {}).get("input"),
            output_tokens=result.get("tokens", {}).get("output"),
            model=result.get("model"),
            cost=result.get("cost"),
            metadata={"latency_ms": result.get("latency_ms")}
        )
    
    async def extract(
        self,
        text: str,
        field: str,
        examples: Optional[List[Dict[str, str]]] = None,
        model_size: ModelSize = ModelSize.SMALL
    ) -> Tuple[Optional[str], float]:
        """Extract field for backward compatibility"""
        prompt = f"Extract {field} from: {text}"
        
        request = LLMExecutorRequest(
            task_type="extraction",
            prompt=prompt,
            output_format=OutputFormat.TEXT
        )
        
        result = await self.execute(request)
        
        if result["success"] and result["content"]:
            return result["content"].strip(), 0.85
        return None, 0.0