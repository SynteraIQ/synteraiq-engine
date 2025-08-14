"""
Intelligent LLM Router - Routes requests to optimal provider based on task requirements
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
import logging

from .base import BaseLLMProvider
from .config import ModelConfig


class TaskType(Enum):
    """Types of tasks for routing decisions"""
    EXTRACTION = "extraction"          # Structured data extraction
    ANALYSIS = "analysis"              # Complex analysis & reasoning
    GENERATION = "generation"          # Content generation
    CLASSIFICATION = "classification"  # Classification tasks
    SUMMARIZATION = "summarization"    # Document summarization
    VALIDATION = "validation"          # Data validation
    CONVERSATION = "conversation"      # Conversational AI
    REASONING = "reasoning"            # Multi-step reasoning


@dataclass
class RoutingCriteria:
    """Criteria for routing decisions"""
    task_type: TaskType
    context_length: int
    required_accuracy: float = 0.9
    max_latency_ms: Optional[int] = None
    max_cost_usd: Optional[float] = None
    structured_output: bool = False
    streaming_required: bool = False
    

@dataclass
class ProviderCapability:
    """Provider capabilities for routing decisions"""
    provider_name: str
    model_name: str
    max_context: int
    cost_per_1k_input: float
    cost_per_1k_output: float
    avg_latency_ms: int
    accuracy_score: float  # 0-1 score for task type
    supports_streaming: bool
    supports_json_mode: bool
    supports_function_calling: bool


class IntelligentRouter:
    """Routes LLM requests to optimal provider based on requirements"""
    
    # Provider capabilities matrix
    PROVIDER_CAPABILITIES = {
        "claude-3-5-sonnet-20241022": ProviderCapability(
            provider_name="claude",
            model_name="claude-3-5-sonnet-20241022",
            max_context=200000,
            cost_per_1k_input=0.003,
            cost_per_1k_output=0.015,
            avg_latency_ms=2000,
            accuracy_score=0.95,
            supports_streaming=True,
            supports_json_mode=False,
            supports_function_calling=True
        ),
        "claude-3-5-haiku-20241022": ProviderCapability(
            provider_name="claude",
            model_name="claude-3-5-haiku-20241022",
            max_context=200000,
            cost_per_1k_input=0.0008,
            cost_per_1k_output=0.004,
            avg_latency_ms=800,
            accuracy_score=0.85,
            supports_streaming=True,
            supports_json_mode=False,
            supports_function_calling=True
        ),
        "gpt-4o": ProviderCapability(
            provider_name="openai",
            model_name="gpt-4o",
            max_context=128000,
            cost_per_1k_input=0.0025,
            cost_per_1k_output=0.01,
            avg_latency_ms=1500,
            accuracy_score=0.93,
            supports_streaming=True,
            supports_json_mode=True,
            supports_function_calling=True
        ),
        "gpt-4o-mini": ProviderCapability(
            provider_name="openai",
            model_name="gpt-4o-mini",
            max_context=128000,
            cost_per_1k_input=0.00015,
            cost_per_1k_output=0.0006,
            avg_latency_ms=500,
            accuracy_score=0.80,
            supports_streaming=True,
            supports_json_mode=True,
            supports_function_calling=True
        ),
    }
    
    # Task-specific model preferences
    TASK_PREFERENCES = {
        TaskType.EXTRACTION: ["gpt-4o", "claude-3-5-sonnet-20241022"],  # JSON mode preferred
        TaskType.ANALYSIS: ["claude-3-5-sonnet-20241022", "gpt-4o"],    # Best reasoning
        TaskType.GENERATION: ["claude-3-5-sonnet-20241022", "gpt-4o"],   # Creative tasks
        TaskType.CLASSIFICATION: ["gpt-4o-mini", "claude-3-5-haiku-20241022"],  # Fast & cheap
        TaskType.SUMMARIZATION: ["claude-3-5-haiku-20241022", "gpt-4o-mini"],   # Fast & good
        TaskType.VALIDATION: ["gpt-4o-mini", "claude-3-5-haiku-20241022"],      # Fast & cheap
        TaskType.CONVERSATION: ["claude-3-5-sonnet-20241022", "gpt-4o"],        # High quality
        TaskType.REASONING: ["claude-3-5-sonnet-20241022", "gpt-4o"],           # Complex reasoning
    }
    
    def __init__(self, providers: Dict[str, BaseLLMProvider]):
        self.providers = providers
        self.logger = logging.getLogger(__name__)
        self._routing_history: List[Dict[str, Any]] = []
        
    def route(
        self,
        criteria: RoutingCriteria,
        fallback_model: Optional[str] = None
    ) -> Tuple[BaseLLMProvider, str]:
        """
        Route request to optimal provider and model
        
        Returns:
            Tuple of (provider, model_name)
        """
        candidates = self._get_candidates(criteria)
        
        if not candidates:
            # Use fallback or default
            if fallback_model and fallback_model in self.PROVIDER_CAPABILITIES:
                cap = self.PROVIDER_CAPABILITIES[fallback_model]
                provider = self.providers.get(cap.provider_name)
                if provider:
                    return provider, fallback_model
            # Final fallback
            return self._get_default_provider()
        
        # Score and rank candidates
        scored = [(self._score_candidate(c, criteria), c) for c in candidates]
        scored.sort(reverse=True, key=lambda x: x[0])
        
        # Select best candidate
        best_score, best_candidate = scored[0]
        provider = self.providers[best_candidate.provider_name]
        
        # Log routing decision
        self._log_routing(criteria, best_candidate, best_score)
        
        return provider, best_candidate.model_name
    
    def _get_candidates(
        self,
        criteria: RoutingCriteria
    ) -> List[ProviderCapability]:
        """Get viable candidates based on hard constraints"""
        candidates = []
        
        # Get preferred models for task type
        preferred = self.TASK_PREFERENCES.get(
            criteria.task_type,
            list(self.PROVIDER_CAPABILITIES.keys())
        )
        
        for model_name in preferred:
            cap = self.PROVIDER_CAPABILITIES.get(model_name)
            if not cap:
                continue
                
            # Check provider availability
            if cap.provider_name not in self.providers:
                continue
                
            # Check hard constraints
            if criteria.context_length > cap.max_context:
                continue
            if criteria.structured_output and not cap.supports_json_mode:
                # Skip if JSON mode required but not supported
                if criteria.task_type == TaskType.EXTRACTION:
                    continue
            if criteria.streaming_required and not cap.supports_streaming:
                continue
            if criteria.max_latency_ms and cap.avg_latency_ms > criteria.max_latency_ms:
                continue
                
            candidates.append(cap)
            
        return candidates
    
    def _score_candidate(
        self,
        candidate: ProviderCapability,
        criteria: RoutingCriteria
    ) -> float:
        """Score a candidate based on criteria"""
        score = 0.0
        
        # Accuracy weight (40%)
        if criteria.required_accuracy > 0:
            accuracy_score = candidate.accuracy_score / criteria.required_accuracy
            score += min(1.0, accuracy_score) * 0.4
        else:
            score += candidate.accuracy_score * 0.4
        
        # Cost efficiency (30%)
        if criteria.max_cost_usd:
            # Estimate tokens (rough)
            est_input_tokens = criteria.context_length / 4
            est_output_tokens = 500  # Rough estimate
            est_cost = (
                (est_input_tokens / 1000) * candidate.cost_per_1k_input +
                (est_output_tokens / 1000) * candidate.cost_per_1k_output
            )
            if est_cost <= criteria.max_cost_usd:
                cost_score = (criteria.max_cost_usd - est_cost) / criteria.max_cost_usd
                score += cost_score * 0.3
        else:
            # Prefer cheaper models when no budget constraint
            max_cost = max(
                c.cost_per_1k_input + c.cost_per_1k_output
                for c in self.PROVIDER_CAPABILITIES.values()
            )
            model_cost = candidate.cost_per_1k_input + candidate.cost_per_1k_output
            score += (1 - model_cost / max_cost) * 0.3
        
        # Latency (20%)
        if criteria.max_latency_ms:
            latency_score = min(
                1.0,
                criteria.max_latency_ms / candidate.avg_latency_ms
            )
            score += latency_score * 0.2
        else:
            # Prefer faster models
            max_latency = max(
                c.avg_latency_ms for c in self.PROVIDER_CAPABILITIES.values()
            )
            score += (1 - candidate.avg_latency_ms / max_latency) * 0.2
        
        # Feature match (10%)
        feature_score = 0.0
        if criteria.structured_output and candidate.supports_json_mode:
            feature_score += 0.5
        if candidate.supports_function_calling:
            feature_score += 0.5
        score += feature_score * 0.1
        
        return score
    
    def _get_default_provider(self) -> Tuple[BaseLLMProvider, str]:
        """Get default provider as final fallback"""
        # Try Claude first
        if "claude" in self.providers:
            return self.providers["claude"], "claude-3-5-haiku-20241022"
        # Then OpenAI
        if "openai" in self.providers:
            return self.providers["openai"], "gpt-4o-mini"
        # Return first available
        if self.providers:
            name = next(iter(self.providers))
            return self.providers[name], "gpt-4o-mini"
        raise ValueError("No LLM providers available")
    
    def _log_routing(
        self,
        criteria: RoutingCriteria,
        selected: ProviderCapability,
        score: float
    ):
        """Log routing decision for analysis"""
        decision = {
            "task_type": criteria.task_type.value,
            "context_length": criteria.context_length,
            "selected_model": selected.model_name,
            "provider": selected.provider_name,
            "score": score,
            "estimated_cost": self._estimate_cost(criteria, selected),
            "estimated_latency_ms": selected.avg_latency_ms,
        }
        
        self._routing_history.append(decision)
        self.logger.info(
            f"Routed {criteria.task_type.value} to {selected.model_name} "
            f"(score: {score:.2f})"
        )
    
    def _estimate_cost(
        self,
        criteria: RoutingCriteria,
        capability: ProviderCapability
    ) -> float:
        """Estimate cost for request"""
        # Rough token estimation
        input_tokens = criteria.context_length / 4
        output_tokens = 500  # Default estimate
        
        # Adjust output estimate by task type
        if criteria.task_type == TaskType.EXTRACTION:
            output_tokens = 200
        elif criteria.task_type == TaskType.GENERATION:
            output_tokens = 1000
        elif criteria.task_type == TaskType.SUMMARIZATION:
            output_tokens = criteria.context_length / 8
        
        return (
            (input_tokens / 1000) * capability.cost_per_1k_input +
            (output_tokens / 1000) * capability.cost_per_1k_output
        )
    
    def get_routing_stats(self) -> Dict[str, Any]:
        """Get routing statistics"""
        if not self._routing_history:
            return {}
        
        stats = {
            "total_requests": len(self._routing_history),
            "by_task_type": {},
            "by_model": {},
            "avg_cost": 0,
            "avg_latency": 0,
        }
        
        for decision in self._routing_history:
            # Task type stats
            task = decision["task_type"]
            if task not in stats["by_task_type"]:
                stats["by_task_type"][task] = 0
            stats["by_task_type"][task] += 1
            
            # Model stats
            model = decision["selected_model"]
            if model not in stats["by_model"]:
                stats["by_model"][model] = 0
            stats["by_model"][model] += 1
            
            # Averages
            stats["avg_cost"] += decision["estimated_cost"]
            stats["avg_latency"] += decision["estimated_latency_ms"]
        
        stats["avg_cost"] /= len(self._routing_history)
        stats["avg_latency"] /= len(self._routing_history)
        
        return stats