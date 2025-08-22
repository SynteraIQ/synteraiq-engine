"""
Mock agents and data for testing workflows.
"""
from typing import Dict, Any, List
from uuid import uuid4
from datetime import datetime, timezone
import random
import asyncio

from flow.agents.base import (
    BaseStepAgent, 
    StepConfig as Step, 
    StepResult,
    ExecutionContext as AgentContext
)

# Create compatibility aliases
AgentResult = StepResult
BaseAgent = BaseStepAgent


class MockStepAgent(BaseStepAgent):
    """
    Configurable mock step agent for testing.
    
    Can be configured to succeed, fail, or behave in specific ways.
    """
    
    def __init__(self, name: str = "MockAgent", config: Dict[str, Any] = None):
        super().__init__(name)
        self.config = config or {}
        self.execution_count = 0
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute mock step with configurable behavior."""
        self.execution_count += 1
        
        # Simulate processing delay
        delay_ms = self.config.get("delay_ms", 100)
        await asyncio.sleep(delay_ms / 1000)
        
        # Check if should fail
        if self.config.get("fail", False):
            raise Exception(self.config.get("error_message", "Mock failure"))
        
        # Check if should fail randomly
        if self.config.get("fail_randomly", False):
            if random.random() < self.config.get("failure_rate", 0.5):
                raise Exception("Random mock failure")
        
        # Return configured output
        output = self.config.get("output", {})
        if not output:
            output = {
                "mock_result": f"Success from {self.name}",
                "execution_count": self.execution_count,
                "step_id": step.id,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
        
        return output


class MockApprovalAgent(BaseStepAgent):
    """Mock approval agent with configurable approval logic."""
    
    def __init__(self, auto_approve: bool = True, approval_rate: float = 0.8):
        super().__init__("MockApprovalAgent")
        self.auto_approve = auto_approve
        self.approval_rate = approval_rate
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute mock approval."""
        await asyncio.sleep(0.1)  # Simulate processing
        
        if self.auto_approve:
            approved = True
            comments = "Auto-approved for testing"
        else:
            approved = random.random() < self.approval_rate
            comments = "Approved" if approved else "Rejected"
        
        return {
            "approved": approved,
            "approver": step.inputs.get("approver", "mock@example.com"),
            "comments": comments,
            "approval_time": datetime.now(timezone.utc).isoformat()
        }


class MockValidationAgent(BaseStepAgent):
    """Mock validation agent with configurable rules."""
    
    def __init__(self, validation_rules: Dict[str, Any] = None):
        super().__init__("MockValidationAgent")
        self.validation_rules = validation_rules or {}
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute mock validation."""
        await asyncio.sleep(0.05)  # Simulate processing
        
        errors = []
        warnings = []
        
        # Check required fields
        required_fields = step.inputs.get("required_fields", [])
        for field in required_fields:
            if field not in context:
                errors.append(f"Missing required field: {field}")
        
        # Apply custom validation rules
        for field, rule in self.validation_rules.items():
            if field in context:
                value = context[field]
                if "min" in rule and value < rule["min"]:
                    errors.append(f"{field} below minimum: {value} < {rule['min']}")
                if "max" in rule and value > rule["max"]:
                    errors.append(f"{field} above maximum: {value} > {rule['max']}")
        
        return {
            "is_valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "validation_time": datetime.now(timezone.utc).isoformat()
        }


class MockLLMAgent(BaseStepAgent):
    """Mock LLM agent for testing AI-powered steps."""
    
    def __init__(self, model: str = "mock-gpt-4"):
        super().__init__("MockLLMAgent")
        self.model = model
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute mock LLM extraction/generation."""
        await asyncio.sleep(0.2)  # Simulate API call
        
        # Mock extraction based on step configuration
        extract_fields = step.inputs.get("extract_fields", [])
        extracted_data = {}
        
        for field in extract_fields:
            # Generate mock data based on field name
            if "amount" in field.lower():
                extracted_data[field] = random.randint(10000, 1000000)
            elif "department" in field.lower():
                extracted_data[field] = random.choice(["Engineering", "Sales", "Marketing", "IT"])
            elif "date" in field.lower():
                extracted_data[field] = datetime.now(timezone.utc).isoformat()
            else:
                extracted_data[field] = f"Extracted value for {field}"
        
        return {
            "extracted_fields": extracted_data,
            "confidence_scores": {field: random.uniform(0.7, 0.99) for field in extract_fields},
            "model_used": self.model,
            "tokens_used": random.randint(100, 500),
            "extraction_time": datetime.now(timezone.utc).isoformat()
        }


def create_mock_workflow_data() -> Dict[str, Any]:
    """Create mock workflow data for testing."""
    return {
        "workflow_id": str(uuid4()),
        "workflow_run_id": str(uuid4()),
        "name": "Mock Test Workflow",
        "status": "pending",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "steps": [
            {
                "id": "validate",
                "name": "Validate Input",
                "type": "validation",
                "status": "pending"
            },
            {
                "id": "approve",
                "name": "Manager Approval",
                "type": "approval",
                "status": "pending"
            },
            {
                "id": "process",
                "name": "Process Request",
                "type": "processing",
                "status": "pending"
            }
        ],
        "context": {
            "amount": 50000,
            "department": "Engineering",
            "requester": "test@example.com",
            "justification": "Equipment upgrade"
        }
    }


def create_mock_context(
    workflow_run_id: str = None,
    step_id: str = None,
    inputs: Dict[str, Any] = None
) -> AgentContext:
    """Create a mock AgentContext for testing."""
    return AgentContext(
        workflow_run_id=workflow_run_id or uuid4(),
        step_id=step_id,
        inputs=inputs or {},
        context={
            "mock_data": "test",
            "timestamp": datetime.now(timezone.utc).isoformat()
        },
        user_id=uuid4(),
        account_id=uuid4(),
        tenant_id=uuid4()
    )


def create_mock_step_results(count: int = 3, all_success: bool = True) -> List[StepResult]:
    """Create mock step results for testing."""
    results = []
    
    for i in range(count):
        if all_success or random.random() > 0.2:
            status = "success"
            error = None
        else:
            status = "error"
            error = f"Mock error for step {i}"
        
        result = StepResult(
            step_id=f"step-{i}",
            status=status,
            output={"mock": f"result-{i}"},
            error=error,
            duration_ms=random.uniform(50, 500)
        )
        results.append(result)
    
    return results


class MockWorkflowRunner:
    """Mock workflow runner for integration testing."""
    
    def __init__(self):
        self.executed_steps = []
        self.execution_log = []
    
    async def run_workflow(
        self,
        workflow: Dict[str, Any],
        context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Run a mock workflow execution."""
        start_time = datetime.now(timezone.utc)
        
        # Initialize context
        if context is None:
            context = {}
        
        context["_execution"] = {
            "workflow_id": workflow.get("id", str(uuid4())),
            "workflow_run_id": str(uuid4()),
            "started_at": start_time.isoformat(),
            "status": "running",
            "step_results": []
        }
        
        # Execute each step
        for step in workflow.get("steps", []):
            step_result = await self.execute_mock_step(step, context)
            context["_execution"]["step_results"].append(step_result)
            
            if step_result["status"] == "error":
                context["_execution"]["status"] = "failed"
                break
        else:
            context["_execution"]["status"] = "completed"
        
        # Finalize execution
        end_time = datetime.now(timezone.utc)
        context["_execution"]["completed_at"] = end_time.isoformat()
        context["_execution"]["duration_ms"] = (end_time - start_time).total_seconds() * 1000
        
        return context
    
    async def execute_mock_step(
        self,
        step: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute a mock step."""
        # Simulate processing
        await asyncio.sleep(0.05)
        
        # Record execution
        self.executed_steps.append(step["id"])
        self.execution_log.append({
            "step_id": step["id"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "context_size": len(str(context))
        })
        
        # Return mock result
        return {
            "step_id": step["id"],
            "status": "success",
            "output": {"mock": f"Result for {step['id']}"},
            "duration_ms": random.uniform(10, 100)
        }


# Pre-configured mock agents for common use cases
MOCK_AGENTS = {
    "always_success": MockStepAgent("AlwaysSuccess", {"output": {"result": "success"}}),
    "always_fail": MockStepAgent("AlwaysFail", {"fail": True}),
    "slow_agent": MockStepAgent("SlowAgent", {"delay_ms": 500}),
    "random_fail": MockStepAgent("RandomFail", {"fail_randomly": True, "failure_rate": 0.3}),
    "auto_approve": MockApprovalAgent(auto_approve=True),
    "manual_approve": MockApprovalAgent(auto_approve=False, approval_rate=0.7),
    "strict_validation": MockValidationAgent({"amount": {"min": 1000, "max": 100000}}),
    "llm_extractor": MockLLMAgent("mock-gpt-4")
}