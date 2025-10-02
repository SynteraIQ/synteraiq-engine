"""
Retry and compensation logic for workflow steps.

Minimal implementation for handling retries and rollbacks.
"""
from typing import Dict, Any, Optional, Callable, List
from dataclasses import dataclass
from enum import Enum
import asyncio
import logging
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)


class BackoffStrategy(str, Enum):
    """Backoff strategies for retries."""
    LINEAR = "linear"
    EXPONENTIAL = "exponential"
    CONSTANT = "constant"


@dataclass
class RetryConfig:
    """Configuration for retry logic."""
    max_attempts: int = 3
    backoff: BackoffStrategy = BackoffStrategy.EXPONENTIAL
    initial_delay_ms: int = 1000
    max_delay_ms: int = 60000
    retry_on: List[str] = None  # Specific error types to retry
    
    def should_retry(self, error: Exception, attempt: int) -> bool:
        """Check if we should retry based on error and attempt."""
        if attempt >= self.max_attempts:
            return False
        
        if self.retry_on:
            error_type = type(error).__name__
            return error_type in self.retry_on
        
        return True  # Retry all errors by default
    
    def get_delay_ms(self, attempt: int) -> int:
        """Calculate delay for next retry attempt."""
        if self.backoff == BackoffStrategy.CONSTANT:
            return self.initial_delay_ms
        elif self.backoff == BackoffStrategy.LINEAR:
            delay = self.initial_delay_ms * attempt
        else:  # EXPONENTIAL
            delay = self.initial_delay_ms * (2 ** (attempt - 1))
        
        return min(delay, self.max_delay_ms)


@dataclass
class CompensationConfig:
    """Configuration for compensation (rollback) logic."""
    uses: str  # Agent type for compensation
    inputs: Dict[str, Any] = None
    timeout_ms: int = 30000
    
    async def execute(self, original_result: Any) -> bool:
        """Execute compensation logic."""
        logger.info(f"[MOCK] Executing compensation with agent: {self.uses}")
        # In production, this would call the compensation agent
        await asyncio.sleep(0.1)  # Simulate work
        return True


class RetryManager:
    """Manages retry logic for workflow steps."""
    
    def __init__(self):
        self.retry_history: Dict[str, List[Dict]] = {}
    
    async def execute_with_retry(
        self,
        func: Callable,
        config: RetryConfig,
        step_id: str,
        *args,
        **kwargs
    ) -> Any:
        """
        Execute a function with retry logic.
        
        Args:
            func: Async function to execute
            config: Retry configuration
            step_id: Step identifier for tracking
            *args, **kwargs: Arguments for the function
            
        Returns:
            Function result
            
        Raises:
            Last exception if all retries fail
        """
        attempt = 0
        last_error = None
        
        if step_id not in self.retry_history:
            self.retry_history[step_id] = []
        
        while attempt < config.max_attempts:
            attempt += 1
            
            try:
                logger.info(f"Executing {step_id}, attempt {attempt}/{config.max_attempts}")
                result = await func(*args, **kwargs)
                
                self.retry_history[step_id].append({
                    "attempt": attempt,
                    "success": True,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })
                
                return result
                
            except Exception as e:
                last_error = e
                logger.warning(f"Attempt {attempt} failed for {step_id}: {str(e)}")
                
                self.retry_history[step_id].append({
                    "attempt": attempt,
                    "success": False,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })
                
                if not config.should_retry(e, attempt):
                    logger.error(f"Not retrying {step_id}: {str(e)}")
                    raise
                
                if attempt < config.max_attempts:
                    delay_ms = config.get_delay_ms(attempt)
                    logger.info(f"Retrying {step_id} after {delay_ms}ms")
                    await asyncio.sleep(delay_ms / 1000.0)
        
        logger.error(f"All retry attempts failed for {step_id}")
        raise last_error
    
    def get_retry_count(self, step_id: str) -> int:
        """Get number of retries for a step."""
        if step_id in self.retry_history:
            return len(self.retry_history[step_id]) - 1  # Subtract initial attempt
        return 0
    
    def get_retry_history(self, step_id: str) -> List[Dict]:
        """Get complete retry history for a step."""
        return self.retry_history.get(step_id, [])


class CompensationManager:
    """Manages compensation (rollback) logic for workflow steps."""
    
    def __init__(self):
        self.compensation_stack: List[Dict] = []
        self.compensated: List[str] = []
    
    def register_compensation(
        self,
        step_id: str,
        config: CompensationConfig,
        original_result: Any
    ):
        """Register a compensation action for a step."""
        self.compensation_stack.append({
            "step_id": step_id,
            "config": config,
            "original_result": original_result,
            "registered_at": datetime.now(timezone.utc).isoformat()
        })
    
    async def compensate_all(self) -> List[Dict]:
        """
        Execute all compensations in reverse order.
        
        Returns:
            List of compensation results
        """
        results = []
        
        # Execute in reverse order (LIFO)
        while self.compensation_stack:
            compensation = self.compensation_stack.pop()
            step_id = compensation["step_id"]
            
            try:
                logger.info(f"Compensating step: {step_id}")
                success = await compensation["config"].execute(
                    compensation["original_result"]
                )
                
                results.append({
                    "step_id": step_id,
                    "success": success,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })
                
                self.compensated.append(step_id)
                
            except Exception as e:
                logger.error(f"Compensation failed for {step_id}: {str(e)}")
                results.append({
                    "step_id": step_id,
                    "success": False,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })
        
        return results
    
    async def compensate_step(self, step_id: str) -> bool:
        """
        Compensate a specific step.
        
        Args:
            step_id: Step to compensate
            
        Returns:
            True if compensation successful
        """
        # Find the compensation for this step
        compensation = next(
            (c for c in self.compensation_stack if c["step_id"] == step_id),
            None
        )
        
        if not compensation:
            logger.warning(f"No compensation registered for step: {step_id}")
            return False
        
        try:
            success = await compensation["config"].execute(
                compensation["original_result"]
            )
            
            if success:
                self.compensated.append(step_id)
                self.compensation_stack.remove(compensation)
            
            return success
            
        except Exception as e:
            logger.error(f"Compensation failed for {step_id}: {str(e)}")
            return False


# Helper functions
def parse_retry_config(step_definition: Dict[str, Any]) -> Optional[RetryConfig]:
    """Parse retry configuration from step definition."""
    retry_dict = step_definition.get("retry")
    if not retry_dict:
        return None
    
    return RetryConfig(
        max_attempts=retry_dict.get("max_attempts", 3),
        backoff=BackoffStrategy(retry_dict.get("backoff", "exponential")),
        initial_delay_ms=retry_dict.get("initial_delay_ms", 1000),
        max_delay_ms=retry_dict.get("max_delay_ms", 60000),
        retry_on=retry_dict.get("retry_on")
    )


def parse_compensation_config(step_definition: Dict[str, Any]) -> Optional[CompensationConfig]:
    """Parse compensation configuration from step definition."""
    comp_dict = step_definition.get("compensate")
    if not comp_dict:
        return None
    
    return CompensationConfig(
        uses=comp_dict.get("uses"),
        inputs=comp_dict.get("inputs", {}),
        timeout_ms=comp_dict.get("timeout_ms", 30000)
    )


# Predefined Retry Policies

class RetryPolicies:
    """Collection of predefined retry policies for common scenarios."""
    
    @staticmethod
    def fast_retry() -> RetryConfig:
        """
        Fast retry policy for transient errors.
        
        - 3 attempts total
        - 1 second initial delay
        - Exponential backoff (1s, 2s, 4s)
        - Maximum 5 second delay
        
        Use for: API calls, database queries, network requests
        """
        return RetryConfig(
            max_attempts=3,
            backoff=BackoffStrategy.EXPONENTIAL,
            initial_delay_ms=1000,  # 1 second
            max_delay_ms=5000  # 5 seconds max
        )
    
    @staticmethod
    def approval_timeout() -> RetryConfig:
        """
        Retry policy for approval workflows with long timeouts.
        
        - 24 attempts (one per hour for 24 hours)
        - 1 hour constant delay between attempts
        - Designed for human approval processes
        
        Use for: Manual approvals, human-in-the-loop tasks
        """
        return RetryConfig(
            max_attempts=24,  # 24 hours total
            backoff=BackoffStrategy.CONSTANT,
            initial_delay_ms=3600000,  # 1 hour in milliseconds
            max_delay_ms=3600000  # Keep constant at 1 hour
        )
    
    @staticmethod
    def network_resilient() -> RetryConfig:
        """
        Retry policy for network-related failures.
        
        - 5 attempts
        - Exponential backoff starting at 2 seconds
        - Maximum 30 second delay
        
        Use for: External API calls, webhook deliveries
        """
        return RetryConfig(
            max_attempts=5,
            backoff=BackoffStrategy.EXPONENTIAL,
            initial_delay_ms=2000,  # 2 seconds
            max_delay_ms=30000,  # 30 seconds max
            retry_on=["ConnectionError", "TimeoutError", "HTTPError"]
        )
    
    @staticmethod
    def database_retry() -> RetryConfig:
        """
        Retry policy for database operations.
        
        - 3 attempts
        - Linear backoff starting at 500ms
        - Maximum 2 second delay
        
        Use for: Database transactions, lock conflicts
        """
        return RetryConfig(
            max_attempts=3,
            backoff=BackoffStrategy.LINEAR,
            initial_delay_ms=500,  # 500ms
            max_delay_ms=2000,  # 2 seconds max
            retry_on=["DatabaseError", "LockError", "TransactionError"]
        )
    
    @staticmethod
    def no_retry() -> RetryConfig:
        """
        Policy that disables retries.
        
        Use for: Critical operations that should not be retried
        """
        return RetryConfig(
            max_attempts=1,
            backoff=BackoffStrategy.CONSTANT,
            initial_delay_ms=0,
            max_delay_ms=0
        )
    
    @staticmethod
    def rate_limited() -> RetryConfig:
        """
        Retry policy for rate-limited APIs.
        
        - 10 attempts
        - Exponential backoff with longer delays
        - Maximum 5 minute delay
        
        Use for: APIs with rate limits, quota-based services
        """
        return RetryConfig(
            max_attempts=10,
            backoff=BackoffStrategy.EXPONENTIAL,
            initial_delay_ms=10000,  # 10 seconds
            max_delay_ms=300000,  # 5 minutes max
            retry_on=["RateLimitError", "QuotaExceededError", "TooManyRequestsError"]
        )
    
    @staticmethod
    def long_running() -> RetryConfig:
        """
        Retry policy for long-running operations.
        
        - 3 attempts
        - 5 minute delays between attempts
        - For operations that may take time to complete
        
        Use for: Report generation, batch processing, data migrations
        """
        return RetryConfig(
            max_attempts=3,
            backoff=BackoffStrategy.CONSTANT,
            initial_delay_ms=300000,  # 5 minutes
            max_delay_ms=300000  # Keep constant at 5 minutes
        )
    
    @staticmethod
    def custom(
        max_attempts: int = 3,
        initial_delay_seconds: float = 1.0,
        max_delay_seconds: float = 60.0,
        backoff: str = "exponential",
        retry_on: Optional[List[str]] = None
    ) -> RetryConfig:
        """
        Create a custom retry policy.
        
        Args:
            max_attempts: Maximum number of retry attempts
            initial_delay_seconds: Initial delay in seconds
            max_delay_seconds: Maximum delay in seconds
            backoff: Backoff strategy (linear, exponential, constant)
            retry_on: List of error types to retry
            
        Returns:
            Custom RetryConfig
        """
        return RetryConfig(
            max_attempts=max_attempts,
            backoff=BackoffStrategy(backoff),
            initial_delay_ms=int(initial_delay_seconds * 1000),
            max_delay_ms=int(max_delay_seconds * 1000),
            retry_on=retry_on
        )


class RetryWithTimeout:
    """
    Advanced retry manager with timeout window support.
    
    Useful for approval workflows where retries should stop after a certain time.
    """
    
    def __init__(self, retry_config: RetryConfig, timeout_hours: int = 24):
        self.retry_config = retry_config
        self.timeout_delta = timedelta(hours=timeout_hours)
        self.start_time = None
    
    async def execute_with_timeout(
        self,
        func: Callable,
        step_id: str,
        *args,
        **kwargs
    ) -> Any:
        """
        Execute with retries within a timeout window.
        
        Args:
            func: Function to execute
            step_id: Step identifier
            *args, **kwargs: Function arguments
            
        Returns:
            Function result
            
        Raises:
            TimeoutError if window expires
            Last exception if retries fail
        """
        self.start_time = datetime.now(timezone.utc)
        deadline = self.start_time + self.timeout_delta
        
        manager = RetryManager()
        attempt = 0
        
        while datetime.now(timezone.utc) < deadline:
            attempt += 1
            
            if attempt > self.retry_config.max_attempts:
                raise Exception(f"Max retry attempts ({self.retry_config.max_attempts}) exceeded")
            
            try:
                # Create a modified config for this attempt
                remaining_time = (deadline - datetime.now(timezone.utc)).total_seconds() * 1000
                
                if remaining_time <= 0:
                    raise TimeoutError(f"Retry window expired after {self.timeout_delta}")
                
                # Ensure we don't wait longer than remaining time
                modified_config = RetryConfig(
                    max_attempts=1,  # Single attempt per call
                    backoff=self.retry_config.backoff,
                    initial_delay_ms=min(self.retry_config.get_delay_ms(attempt), int(remaining_time)),
                    max_delay_ms=self.retry_config.max_delay_ms,
                    retry_on=self.retry_config.retry_on
                )
                
                return await manager.execute_with_retry(
                    func,
                    modified_config,
                    step_id,
                    *args,
                    **kwargs
                )
                
            except Exception as e:
                logger.warning(f"Attempt {attempt} failed: {str(e)}")
                
                # Check if we're out of time
                if datetime.now(timezone.utc) >= deadline:
                    raise TimeoutError(f"Retry window expired after {self.timeout_delta}")
                
                # Wait before next attempt
                delay_ms = self.retry_config.get_delay_ms(attempt)
                await asyncio.sleep(delay_ms / 1000.0)
        
        raise TimeoutError(f"Retry window of {self.timeout_hours} hours expired")


# Convenience functions for common retry scenarios

async def retry_fast(func: Callable, step_id: str, *args, **kwargs) -> Any:
    """Quick retry for transient errors (3 attempts, 1s delays)."""
    manager = RetryManager()
    return await manager.execute_with_retry(
        func,
        RetryPolicies.fast_retry(),
        step_id,
        *args,
        **kwargs
    )


async def retry_with_approval_timeout(
    func: Callable,
    step_id: str,
    timeout_hours: int = 24,
    retry_interval_hours: int = 1,
    *args,
    **kwargs
) -> Any:
    """
    Retry for approval workflows with configurable timeout.
    
    Args:
        func: Approval check function
        step_id: Step identifier
        timeout_hours: Total timeout window in hours (default: 24)
        retry_interval_hours: Hours between retry attempts (default: 1)
        *args, **kwargs: Function arguments
        
    Returns:
        Approval result
    """
    config = RetryConfig(
        max_attempts=timeout_hours // retry_interval_hours,
        backoff=BackoffStrategy.CONSTANT,
        initial_delay_ms=retry_interval_hours * 3600 * 1000,
        max_delay_ms=retry_interval_hours * 3600 * 1000
    )
    
    retry_manager = RetryWithTimeout(config, timeout_hours)
    return await retry_manager.execute_with_timeout(
        func,
        step_id,
        *args,
        **kwargs
    )