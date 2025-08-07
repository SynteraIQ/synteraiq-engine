"""
Retry and compensation logic for workflow steps.

Minimal implementation for handling retries and rollbacks.
"""
from typing import Dict, Any, Optional, Callable, List
from dataclasses import dataclass
from enum import Enum
import asyncio
import logging
from datetime import datetime, timezone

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