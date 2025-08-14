"""
Prompt Optimization and A/B Testing

Tracks prompt performance and manages A/B testing for optimization.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from enum import Enum
import random
import statistics
import json


class TestStatus(Enum):
    """A/B test status"""
    DRAFT = "draft"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class MetricType(Enum):
    """Types of metrics to track"""
    SUCCESS_RATE = "success_rate"
    LATENCY = "latency"
    TOKEN_COUNT = "token_count"
    USER_SATISFACTION = "user_satisfaction"
    COST = "cost"
    COMPLETION_RATE = "completion_rate"


@dataclass
class PromptVariant:
    """Single variant in an A/B test"""
    variant_id: str
    name: str
    template_content: str
    system_prompt: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    
    # Tracking
    usage_count: int = 0
    success_count: int = 0
    total_latency_ms: float = 0.0
    total_tokens: int = 0
    total_cost: float = 0.0
    
    # User feedback
    satisfaction_scores: List[float] = field(default_factory=list)
    
    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def success_rate(self) -> float:
        """Calculate success rate"""
        if self.usage_count == 0:
            return 0.0
        return self.success_count / self.usage_count
    
    @property
    def avg_latency_ms(self) -> float:
        """Calculate average latency"""
        if self.usage_count == 0:
            return 0.0
        return self.total_latency_ms / self.usage_count
    
    @property
    def avg_tokens(self) -> int:
        """Calculate average token count"""
        if self.usage_count == 0:
            return 0
        return int(self.total_tokens / self.usage_count)
    
    @property
    def avg_cost(self) -> float:
        """Calculate average cost"""
        if self.usage_count == 0:
            return 0.0
        return self.total_cost / self.usage_count
    
    @property
    def avg_satisfaction(self) -> float:
        """Calculate average satisfaction score"""
        if not self.satisfaction_scores:
            return 0.0
        return statistics.mean(self.satisfaction_scores)
    
    def record_usage(
        self,
        success: bool,
        latency_ms: float,
        tokens: int,
        cost: float,
        satisfaction: Optional[float] = None
    ):
        """Record a usage instance"""
        self.usage_count += 1
        if success:
            self.success_count += 1
        self.total_latency_ms += latency_ms
        self.total_tokens += tokens
        self.total_cost += cost
        
        if satisfaction is not None:
            self.satisfaction_scores.append(satisfaction)
    
    def get_metrics(self) -> Dict[str, float]:
        """Get all metrics"""
        return {
            "usage_count": self.usage_count,
            "success_rate": self.success_rate,
            "avg_latency_ms": self.avg_latency_ms,
            "avg_tokens": self.avg_tokens,
            "avg_cost": self.avg_cost,
            "avg_satisfaction": self.avg_satisfaction
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "variant_id": self.variant_id,
            "name": self.name,
            "template_content": self.template_content,
            "system_prompt": self.system_prompt,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "usage_count": self.usage_count,
            "success_count": self.success_count,
            "total_latency_ms": self.total_latency_ms,
            "total_tokens": self.total_tokens,
            "total_cost": self.total_cost,
            "satisfaction_scores": self.satisfaction_scores,
            "metadata": self.metadata,
            "metrics": self.get_metrics()
        }


@dataclass
class TestResult:
    """Results of an A/B test"""
    winner: Optional[str] = None
    confidence_level: float = 0.0
    p_value: Optional[float] = None
    effect_size: Optional[float] = None
    
    # Metrics comparison
    metrics_comparison: Dict[str, Dict[str, float]] = field(default_factory=dict)
    
    # Statistical significance
    is_significant: bool = False
    significance_threshold: float = 0.05
    
    # Recommendations
    recommendations: List[str] = field(default_factory=list)
    
    def add_recommendation(self, recommendation: str):
        """Add a recommendation"""
        self.recommendations.append(recommendation)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "winner": self.winner,
            "confidence_level": self.confidence_level,
            "p_value": self.p_value,
            "effect_size": self.effect_size,
            "metrics_comparison": self.metrics_comparison,
            "is_significant": self.is_significant,
            "significance_threshold": self.significance_threshold,
            "recommendations": self.recommendations
        }


@dataclass
class OptimizationMetrics:
    """Metrics for prompt optimization tracking"""
    template_name: str
    
    # Performance metrics
    total_usage: int = 0
    total_successes: int = 0
    total_failures: int = 0
    
    # Latency tracking
    latency_samples: List[float] = field(default_factory=list)
    
    # Token usage
    token_samples: List[int] = field(default_factory=list)
    
    # Cost tracking
    total_cost: float = 0.0
    
    # Error tracking
    error_types: Dict[str, int] = field(default_factory=dict)
    
    # Time-based metrics
    hourly_usage: Dict[str, int] = field(default_factory=dict)
    daily_usage: Dict[str, int] = field(default_factory=dict)
    
    def record(
        self,
        success: bool,
        latency_ms: float,
        tokens: int,
        cost: float,
        error_type: Optional[str] = None
    ):
        """Record a usage instance"""
        self.total_usage += 1
        
        if success:
            self.total_successes += 1
        else:
            self.total_failures += 1
            if error_type:
                self.error_types[error_type] = self.error_types.get(error_type, 0) + 1
        
        self.latency_samples.append(latency_ms)
        self.token_samples.append(tokens)
        self.total_cost += cost
        
        # Update time-based metrics
        now = datetime.utcnow()
        hour_key = now.strftime("%Y-%m-%d %H:00")
        day_key = now.strftime("%Y-%m-%d")
        
        self.hourly_usage[hour_key] = self.hourly_usage.get(hour_key, 0) + 1
        self.daily_usage[day_key] = self.daily_usage.get(day_key, 0) + 1
    
    @property
    def success_rate(self) -> float:
        """Calculate success rate"""
        if self.total_usage == 0:
            return 0.0
        return self.total_successes / self.total_usage
    
    @property
    def avg_latency(self) -> float:
        """Calculate average latency"""
        if not self.latency_samples:
            return 0.0
        return statistics.mean(self.latency_samples)
    
    @property
    def p95_latency(self) -> float:
        """Calculate 95th percentile latency"""
        if not self.latency_samples:
            return 0.0
        sorted_samples = sorted(self.latency_samples)
        index = int(len(sorted_samples) * 0.95)
        return sorted_samples[min(index, len(sorted_samples) - 1)]
    
    @property
    def avg_tokens(self) -> float:
        """Calculate average token count"""
        if not self.token_samples:
            return 0.0
        return statistics.mean(self.token_samples)
    
    @property
    def avg_cost(self) -> float:
        """Calculate average cost per request"""
        if self.total_usage == 0:
            return 0.0
        return self.total_cost / self.total_usage
    
    def get_summary(self) -> Dict[str, Any]:
        """Get metrics summary"""
        return {
            "template_name": self.template_name,
            "total_usage": self.total_usage,
            "success_rate": self.success_rate,
            "avg_latency_ms": self.avg_latency,
            "p95_latency_ms": self.p95_latency,
            "avg_tokens": self.avg_tokens,
            "total_cost": self.total_cost,
            "avg_cost": self.avg_cost,
            "top_errors": sorted(
                self.error_types.items(),
                key=lambda x: x[1],
                reverse=True
            )[:5]
        }


class ABTestManager:
    """
    Manages A/B tests for prompt optimization
    """
    
    def __init__(self):
        self.tests: Dict[str, "ABTest"] = {}
        self.active_tests: List[str] = []
    
    def create_test(
        self,
        test_name: str,
        variants: List[PromptVariant],
        traffic_split: Optional[List[float]] = None,
        min_sample_size: int = 100,
        max_duration_days: int = 30
    ) -> "ABTest":
        """Create a new A/B test"""
        test = ABTest(
            test_name=test_name,
            variants=variants,
            traffic_split=traffic_split,
            min_sample_size=min_sample_size,
            max_duration_days=max_duration_days
        )
        
        self.tests[test_name] = test
        return test
    
    def start_test(self, test_name: str) -> bool:
        """Start an A/B test"""
        if test_name not in self.tests:
            return False
        
        test = self.tests[test_name]
        if test.start():
            self.active_tests.append(test_name)
            return True
        return False
    
    def stop_test(self, test_name: str) -> bool:
        """Stop an A/B test"""
        if test_name not in self.tests:
            return False
        
        test = self.tests[test_name]
        test.stop()
        
        if test_name in self.active_tests:
            self.active_tests.remove(test_name)
        
        return True
    
    def get_variant(self, test_name: str) -> Optional[PromptVariant]:
        """Get a variant for testing (handles traffic split)"""
        if test_name not in self.tests:
            return None
        
        test = self.tests[test_name]
        if test.status != TestStatus.RUNNING:
            return None
        
        return test.select_variant()
    
    def record_result(
        self,
        test_name: str,
        variant_id: str,
        success: bool,
        latency_ms: float,
        tokens: int,
        cost: float,
        satisfaction: Optional[float] = None
    ) -> bool:
        """Record test result"""
        if test_name not in self.tests:
            return False
        
        test = self.tests[test_name]
        return test.record_result(
            variant_id,
            success,
            latency_ms,
            tokens,
            cost,
            satisfaction
        )
    
    def analyze_test(self, test_name: str) -> Optional[TestResult]:
        """Analyze test results"""
        if test_name not in self.tests:
            return None
        
        test = self.tests[test_name]
        return test.analyze()
    
    def get_active_tests(self) -> List[str]:
        """Get list of active tests"""
        return self.active_tests.copy()


@dataclass
class ABTest:
    """Single A/B test instance"""
    test_name: str
    variants: List[PromptVariant]
    traffic_split: Optional[List[float]] = None
    min_sample_size: int = 100
    max_duration_days: int = 30
    
    # Status
    status: TestStatus = TestStatus.DRAFT
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    
    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Initialize traffic split if not provided"""
        if not self.traffic_split:
            # Equal split by default
            n = len(self.variants)
            self.traffic_split = [1.0 / n] * n
        
        # Normalize traffic split
        total = sum(self.traffic_split)
        self.traffic_split = [s / total for s in self.traffic_split]
    
    def start(self) -> bool:
        """Start the test"""
        if self.status != TestStatus.DRAFT:
            return False
        
        self.status = TestStatus.RUNNING
        self.started_at = datetime.utcnow()
        return True
    
    def stop(self):
        """Stop the test"""
        if self.status == TestStatus.RUNNING:
            self.status = TestStatus.COMPLETED
            self.ended_at = datetime.utcnow()
    
    def pause(self):
        """Pause the test"""
        if self.status == TestStatus.RUNNING:
            self.status = TestStatus.PAUSED
    
    def resume(self):
        """Resume the test"""
        if self.status == TestStatus.PAUSED:
            self.status = TestStatus.RUNNING
    
    def select_variant(self) -> PromptVariant:
        """Select a variant based on traffic split"""
        r = random.random()
        cumulative = 0.0
        
        for i, split in enumerate(self.traffic_split):
            cumulative += split
            if r <= cumulative:
                return self.variants[i]
        
        # Fallback to last variant
        return self.variants[-1]
    
    def record_result(
        self,
        variant_id: str,
        success: bool,
        latency_ms: float,
        tokens: int,
        cost: float,
        satisfaction: Optional[float] = None
    ) -> bool:
        """Record result for a variant"""
        for variant in self.variants:
            if variant.variant_id == variant_id:
                variant.record_usage(
                    success,
                    latency_ms,
                    tokens,
                    cost,
                    satisfaction
                )
                
                # Check if test should auto-complete
                self._check_completion()
                return True
        
        return False
    
    def _check_completion(self):
        """Check if test should complete"""
        if self.status != TestStatus.RUNNING:
            return
        
        # Check sample size
        min_usage = min(v.usage_count for v in self.variants)
        if min_usage >= self.min_sample_size:
            # Check if we have statistical significance
            result = self.analyze()
            if result and result.is_significant:
                self.stop()
                return
        
        # Check duration
        if self.started_at:
            duration = datetime.utcnow() - self.started_at
            if duration.days >= self.max_duration_days:
                self.stop()
    
    def analyze(self) -> TestResult:
        """Analyze test results"""
        result = TestResult()
        
        if len(self.variants) < 2:
            result.add_recommendation("Need at least 2 variants for comparison")
            return result
        
        # Compare all metrics
        metrics_comparison = {}
        for variant in self.variants:
            metrics_comparison[variant.name] = variant.get_metrics()
        
        result.metrics_comparison = metrics_comparison
        
        # Determine winner based on success rate (simplified)
        # In production, use proper statistical tests
        best_variant = max(self.variants, key=lambda v: v.success_rate)
        
        # Calculate confidence (simplified)
        if best_variant.usage_count >= self.min_sample_size:
            # Simple confidence calculation
            result.winner = best_variant.name
            result.confidence_level = min(0.95, best_variant.usage_count / (self.min_sample_size * 2))
            
            # Check if significant (simplified)
            success_rates = [v.success_rate for v in self.variants]
            if max(success_rates) - min(success_rates) > 0.1:  # 10% difference
                result.is_significant = True
        
        # Add recommendations
        if result.is_significant:
            result.add_recommendation(f"Adopt variant '{result.winner}' as it shows significant improvement")
        else:
            result.add_recommendation("Continue testing to achieve statistical significance")
        
        # Performance recommendations
        for variant in self.variants:
            if variant.avg_latency_ms > 1000:
                result.add_recommendation(f"Variant '{variant.name}' has high latency ({variant.avg_latency_ms:.0f}ms)")
            if variant.avg_cost > 0.01:
                result.add_recommendation(f"Variant '{variant.name}' has high cost (${variant.avg_cost:.4f})")
        
        return result


class PromptOptimizer:
    """
    Main optimizer for prompt improvements
    """
    
    def __init__(self):
        self.metrics: Dict[str, OptimizationMetrics] = {}
        self.test_manager = ABTestManager()
    
    def track(
        self,
        template_name: str,
        success: bool,
        latency_ms: float,
        tokens: int,
        cost: float,
        error_type: Optional[str] = None
    ):
        """Track template performance"""
        if template_name not in self.metrics:
            self.metrics[template_name] = OptimizationMetrics(template_name)
        
        self.metrics[template_name].record(
            success,
            latency_ms,
            tokens,
            cost,
            error_type
        )
    
    def get_optimization_suggestions(
        self,
        template_name: str
    ) -> List[str]:
        """Get optimization suggestions for a template"""
        if template_name not in self.metrics:
            return ["No data available for optimization"]
        
        metrics = self.metrics[template_name]
        suggestions = []
        
        # Performance suggestions
        if metrics.success_rate < 0.8:
            suggestions.append(f"Low success rate ({metrics.success_rate:.1%}). Consider revising prompt clarity.")
        
        if metrics.avg_latency > 2000:
            suggestions.append(f"High latency ({metrics.avg_latency:.0f}ms). Consider simplifying prompt.")
        
        if metrics.avg_tokens > 500:
            suggestions.append(f"High token usage ({metrics.avg_tokens:.0f}). Consider more concise prompting.")
        
        if metrics.avg_cost > 0.01:
            suggestions.append(f"High cost per request (${metrics.avg_cost:.4f}). Consider using smaller models.")
        
        # Error analysis
        if metrics.error_types:
            top_error = max(metrics.error_types.items(), key=lambda x: x[1])
            suggestions.append(f"Most common error: {top_error[0]} ({top_error[1]} occurrences)")
        
        return suggestions if suggestions else ["Template performing well. No immediate optimizations needed."]
    
    def create_optimization_test(
        self,
        template_name: str,
        variants: List[Dict[str, Any]],
        test_name: Optional[str] = None
    ) -> ABTest:
        """Create an A/B test for optimization"""
        if not test_name:
            test_name = f"{template_name}_optimization_{datetime.utcnow().strftime('%Y%m%d')}"
        
        # Create variants
        prompt_variants = []
        for i, variant_data in enumerate(variants):
            variant = PromptVariant(
                variant_id=f"variant_{i}",
                name=variant_data.get("name", f"Variant {i}"),
                template_content=variant_data["content"],
                system_prompt=variant_data.get("system_prompt"),
                temperature=variant_data.get("temperature"),
                max_tokens=variant_data.get("max_tokens")
            )
            prompt_variants.append(variant)
        
        return self.test_manager.create_test(test_name, prompt_variants)