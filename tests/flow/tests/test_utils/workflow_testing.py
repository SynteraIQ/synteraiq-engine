"""
Workflow testing framework.

Minimal implementation for testing workflows without running actual agents.
"""
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4
import asyncio
import logging

from flow.agents.base import ExecutionContext as AgentContext, StepResult as AgentResult, BaseStepAgent as BaseAgent
from flow.core.registry import agent_registry as _registry

def get_registry():
    """Compatibility wrapper for old framework.registry usage."""
    return _registry

logger = logging.getLogger(__name__)


@dataclass
class WorkflowTestEvent:
    """Event captured during test execution."""
    timestamp: datetime
    event_type: str  # "step_start", "step_complete", "error", etc.
    step_id: Optional[str] = None
    group_id: Optional[str] = None
    data: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "timestamp": self.timestamp.isoformat(),
            "event_type": self.event_type,
            "step_id": self.step_id,
            "group_id": self.group_id,
            "data": self.data
        }


class MockAgent(BaseAgent):
    """Mock agent for testing."""
    
    def __init__(self, name: str, result: AgentResult = None, delay_ms: int = 0):
        super().__init__(name)
        self.result = result or AgentResult(success=True, data={"mock": True})
        self.delay_ms = delay_ms
        self.call_count = 0
        self.call_history = []
    
    async def execute(self, context: AgentContext) -> AgentResult:
        """Execute mock agent logic."""
        self.call_count += 1
        self.call_history.append({
            "context": context.dict(),
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
        
        if self.delay_ms > 0:
            await asyncio.sleep(self.delay_ms / 1000.0)
        
        return self.result


class WorkflowTestFramework:
    """Test framework for workflow execution."""
    
    def __init__(self):
        self.events: List[WorkflowTestEvent] = []
        self.mock_agents: Dict[str, MockAgent] = {}
        self.original_agents: Dict[str, Any] = {}
    
    def mock_agent(self, agent_type: str, result: AgentResult = None, delay_ms: int = 0) -> MockAgent:
        """Create and register a mock agent."""
        mock = MockAgent(f"mock_{agent_type}", result, delay_ms)
        self.mock_agents[agent_type] = mock
        
        # Store original agent if exists
        registry = get_registry()
        original = registry._agents.get(agent_type)
        if original:
            self.original_agents[agent_type] = original
        
        # Register mock
        registry.register(agent_type, type(mock))
        
        return mock
    
    def restore_agents(self):
        """Restore original agents after testing."""
        registry = get_registry()
        for agent_type, original in self.original_agents.items():
            registry._agents[agent_type] = original
    
    def record_event(self, event_type: str, **kwargs):
        """Record a test event."""
        event = WorkflowTestEvent(
            timestamp=datetime.now(timezone.utc),
            event_type=event_type,
            **kwargs
        )
        self.events.append(event)
    
    async def mock_run(
        self,
        workflow: Dict[str, Any],
        context: Dict[str, Any] = None,
        mock_agents_config: Dict[str, Dict] = None
    ) -> Dict[str, Any]:
        """
        Run workflow with mocked agents.
        
        Args:
            workflow: Workflow definition
            context: Initial context
            mock_agents_config: Configuration for mock agents
                Example: {"approval": {"success": False, "delay_ms": 100}}
        
        Returns:
            Execution result with events
        """
        # Setup mock agents
        if mock_agents_config:
            for agent_type, config in mock_agents_config.items():
                result = AgentResult(
                    success=config.get("success", True),
                    data=config.get("data", {}),
                    error=config.get("error")
                )
                self.mock_agent(agent_type, result, config.get("delay_ms", 0))
        
        # Execute workflow (simplified)
        self.record_event("workflow_start", data={"workflow_id": workflow.get("id")})
        
        try:
            result = await self._execute_workflow(workflow, context or {})
            self.record_event("workflow_complete", data={"result": result})
            return {
                "success": True,
                "result": result,
                "events": [e.to_dict() for e in self.events],
                "mock_calls": {
                    agent_type: {
                        "call_count": mock.call_count,
                        "history": mock.call_history
                    }
                    for agent_type, mock in self.mock_agents.items()
                }
            }
        except Exception as e:
            self.record_event("workflow_error", data={"error": str(e)})
            return {
                "success": False,
                "error": str(e),
                "events": [e.to_dict() for e in self.events]
            }
        finally:
            self.restore_agents()
    
    async def _execute_workflow(self, workflow: Dict, context: Dict) -> Dict:
        """Simplified workflow execution for testing."""
        results = {}
        
        for group_id in workflow.get("flow", []):
            group = next((g for g in workflow["groups"] if g["id"] == group_id), None)
            if not group:
                continue
            
            self.record_event("group_start", group_id=group_id)
            
            # Execute steps in group
            group_results = []
            for step_id in group.get("steps", []):
                step = next((s for s in workflow["steps"] if s["id"] == step_id), None)
                if not step:
                    continue
                
                self.record_event("step_start", step_id=step_id)
                
                # Get mock agent
                agent_type = step.get("uses", "default")
                mock = self.mock_agents.get(agent_type)
                
                if mock:
                    # Create context
                    agent_context = AgentContext(
                        workflow_run_id=uuid4(),
                        step_id=step_id,
                        inputs=step.get("inputs", {}),
                        context=context
                    )
                    
                    # Execute
                    result = await mock.execute(agent_context)
                    group_results.append(result)
                    
                    self.record_event(
                        "step_complete",
                        step_id=step_id,
                        data={"success": result.success}
                    )
                else:
                    self.record_event(
                        "step_skip",
                        step_id=step_id,
                        data={"reason": "no_mock_agent"}
                    )
            
            results[group_id] = group_results
            self.record_event("group_complete", group_id=group_id)
        
        return results
    
    def assert_execution_path(self, expected_path: List[str]):
        """Assert workflow followed expected execution path."""
        actual_path = [
            e.step_id for e in self.events
            if e.event_type == "step_complete" and e.step_id
        ]
        assert actual_path == expected_path, f"Expected path {expected_path}, got {actual_path}"
    
    def assert_step_called(self, step_id: str, times: int = 1):
        """Assert a step was called specific number of times."""
        calls = sum(
            1 for e in self.events
            if e.event_type == "step_complete" and e.step_id == step_id
        )
        assert calls == times, f"Expected {step_id} called {times} times, got {calls}"
    
    def get_step_results(self, step_id: str) -> List[Dict]:
        """Get all results for a specific step."""
        return [
            e.data for e in self.events
            if e.event_type == "step_complete" and e.step_id == step_id
        ]