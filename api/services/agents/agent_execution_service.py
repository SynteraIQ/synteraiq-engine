"""
Agent Execution Service - Handles agent execution details and monitoring
"""

from typing import Dict, List, Any, Optional
from datetime import datetime
import asyncio
import logging
from dataclasses import dataclass

from agents import AgentRequest, AgentResponse, get_orchestrator
from api.entities.core import User

logger = logging.getLogger(__name__)


@dataclass
class ExecutionMetrics:
    """Metrics for agent execution"""
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_seconds: Optional[float] = None
    memory_usage_mb: Optional[float] = None
    cpu_usage_percent: Optional[float] = None


class AgentExecutionService:
    """Service for handling detailed agent execution and monitoring"""
    
    def __init__(self):
        self.execution_history: List[Dict[str, Any]] = []
        self.active_executions: Dict[str, ExecutionMetrics] = {}
    
    async def execute_with_monitoring(
        self,
        agent_name: str,
        request: AgentRequest,
        user: User,
        timeout_seconds: int = 300
    ) -> Dict[str, Any]:
        """Execute agent with monitoring and timeout"""
        execution_id = f"{agent_name}_{user.id}_{datetime.now().timestamp()}"
        
        # Start monitoring
        metrics = ExecutionMetrics(start_time=datetime.now())
        self.active_executions[execution_id] = metrics
        
        try:
            # Execute with timeout
            orchestrator = get_orchestrator()
            response = await asyncio.wait_for(
                orchestrator.process_request(agent_name, request),
                timeout=timeout_seconds
            )
            
            # Update metrics
            metrics.end_time = datetime.now()
            metrics.duration_seconds = (metrics.end_time - metrics.start_time).total_seconds()
            
            # Create execution result
            result = {
                "execution_id": execution_id,
                "agent_name": agent_name,
                "task_type": request.task_type,
                "success": response.error is None,
                "response": {
                    "result": response.result,
                    "confidence": response.confidence,
                    "reasoning": response.reasoning,
                    "error": response.error
                },
                "metrics": {
                    "start_time": metrics.start_time.isoformat(),
                    "end_time": metrics.end_time.isoformat(),
                    "duration_seconds": metrics.duration_seconds
                },
                "user_id": str(user.id)
            }
            
            # Add to history
            self.execution_history.append(result)
            
            return result
            
        except asyncio.TimeoutError:
            metrics.end_time = datetime.now()
            metrics.duration_seconds = timeout_seconds
            
            return {
                "execution_id": execution_id,
                "agent_name": agent_name,
                "task_type": request.task_type,
                "success": False,
                "error": f"Execution timeout after {timeout_seconds} seconds",
                "metrics": {
                    "start_time": metrics.start_time.isoformat(),
                    "end_time": metrics.end_time.isoformat(),
                    "duration_seconds": metrics.duration_seconds
                }
            }
        finally:
            # Clean up active execution
            self.active_executions.pop(execution_id, None)
    
    async def execute_batch(
        self,
        executions: List[Dict[str, Any]],
        user: User,
        max_concurrent: int = 5
    ) -> List[Dict[str, Any]]:
        """Execute multiple agents concurrently"""
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def execute_single(execution: Dict[str, Any]) -> Dict[str, Any]:
            async with semaphore:
                request = AgentRequest(
                    context=execution.get("context", ""),
                    task_type=execution["task_type"],
                    parameters=execution.get("parameters", {})
                )
                
                return await self.execute_with_monitoring(
                    agent_name=execution["agent_name"],
                    request=request,
                    user=user,
                    timeout_seconds=execution.get("timeout", 300)
                )
        
        # Execute all in parallel
        tasks = [execute_single(exec_config) for exec_config in executions]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle exceptions
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append({
                    "agent_name": executions[i]["agent_name"],
                    "success": False,
                    "error": str(result)
                })
            else:
                processed_results.append(result)
        
        return processed_results
    
    def get_execution_history(
        self,
        user_id: Optional[str] = None,
        agent_name: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get execution history with optional filters"""
        history = self.execution_history
        
        # Apply filters
        if user_id:
            history = [h for h in history if h.get("user_id") == user_id]
        
        if agent_name:
            history = [h for h in history if h.get("agent_name") == agent_name]
        
        # Sort by most recent and limit
        history = sorted(
            history,
            key=lambda x: x.get("metrics", {}).get("start_time", ""),
            reverse=True
        )[:limit]
        
        return history
    
    def get_active_executions(self) -> Dict[str, Any]:
        """Get currently active executions"""
        active = []
        for exec_id, metrics in self.active_executions.items():
            duration = (datetime.now() - metrics.start_time).total_seconds()
            active.append({
                "execution_id": exec_id,
                "start_time": metrics.start_time.isoformat(),
                "duration_seconds": duration
            })
        
        return {
            "active_count": len(active),
            "executions": active
        }
    
    def get_execution_stats(self) -> Dict[str, Any]:
        """Get execution statistics"""
        if not self.execution_history:
            return {
                "total_executions": 0,
                "success_rate": 0,
                "average_duration": 0,
                "agents_used": []
            }
        
        total = len(self.execution_history)
        successful = sum(1 for h in self.execution_history if h.get("success", False))
        
        durations = [
            h.get("metrics", {}).get("duration_seconds", 0)
            for h in self.execution_history
            if h.get("metrics", {}).get("duration_seconds")
        ]
        
        avg_duration = sum(durations) / len(durations) if durations else 0
        
        agents_used = list(set(h.get("agent_name", "") for h in self.execution_history))
        
        return {
            "total_executions": total,
            "successful_executions": successful,
            "success_rate": successful / total if total > 0 else 0,
            "average_duration_seconds": avg_duration,
            "agents_used": agents_used,
            "active_executions": len(self.active_executions)
        }