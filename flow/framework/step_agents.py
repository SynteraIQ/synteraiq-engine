"""
Step Agents for workflow execution.

This module provides the base interface and implementations for step agents
that execute individual workflow steps.
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from datetime import datetime, timezone
import asyncio
import logging
import random

logger = logging.getLogger(__name__)


@dataclass
class Step:
    """Represents a workflow step."""
    id: str
    uses: str  # Agent type to use
    inputs: Dict[str, Any]
    name: Optional[str] = None
    
    def __post_init__(self):
        if not self.name:
            self.name = self.id.replace("-", " ").replace("_", " ").title()


@dataclass
class StepResult:
    """Result from step execution."""
    step_id: str
    status: str  # "success", "error", "skipped"
    output: Dict[str, Any]
    error: Optional[str] = None
    duration_ms: float = 0.0
    timestamp: str = None
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()


class BaseStepAgent(ABC):
    """
    Abstract base class for all step agents.
    
    Each agent type implements specific logic for executing a step.
    """
    
    def __init__(self, name: str = None):
        self.name = name or self.__class__.__name__
        self.logger = logging.getLogger(f"{__name__}.{self.name}")
    
    @abstractmethod
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the step logic.
        
        Args:
            step: The step definition
            context: Shared workflow context
            
        Returns:
            Output dictionary to be stored in context
        """
        pass
    
    async def run(self, step: Step, context: Dict[str, Any]) -> StepResult:
        """
        Run the step with error handling and timing.
        
        Args:
            step: The step definition
            context: Shared workflow context
            
        Returns:
            StepResult with execution outcome
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            self.logger.info(f"Executing step '{step.name}' (id: {step.id})")
            
            # Execute the step
            output = await self.execute(step, context)
            
            # Calculate duration
            duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            
            self.logger.info(f"Step '{step.id}' completed successfully in {duration_ms:.2f}ms")
            
            return StepResult(
                step_id=step.id,
                status="success",
                output=output,
                duration_ms=duration_ms
            )
            
        except Exception as e:
            duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            self.logger.error(f"Step '{step.id}' failed: {str(e)}")
            
            return StepResult(
                step_id=step.id,
                status="error",
                output={},
                error=str(e),
                duration_ms=duration_ms
            )


class ApprovalAgent(BaseStepAgent):
    """
    Agent for handling approval steps.
    
    Simulates approval logic with configurable auto-approval or rejection.
    """
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute approval logic."""
        # Extract inputs
        approver = step.inputs.get("approver", "unknown")
        timeout_hours = step.inputs.get("timeout_hours", 24)
        auto_approve = step.inputs.get("auto_approve", True)  # For MVP testing
        
        self.logger.info(f"Requesting approval from {approver} (timeout: {timeout_hours}h)")
        
        # Simulate approval process
        await asyncio.sleep(0.2)  # Simulate processing time
        
        # For MVP, use auto_approve flag or random approval
        if "force_reject" in step.inputs:
            approved = False
            approver_comments = "Rejected based on policy"
        elif auto_approve:
            approved = True
            approver_comments = "Auto-approved for testing"
        else:
            # Random approval for demonstration
            approved = random.choice([True, True, True, False])  # 75% approval rate
            approver_comments = "Approved" if approved else "Rejected - insufficient justification"
        
        return {
            "approved": approved,
            "approver": approver,
            "comments": approver_comments,
            "approval_time": datetime.now(timezone.utc).isoformat(),
            "timeout_hours": timeout_hours
        }


class LLMExtractionAgent(BaseStepAgent):
    """
    Agent for LLM-based data extraction.
    
    Simulates extracting structured data from unstructured text using LLM.
    """
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute LLM extraction logic."""
        # Extract inputs
        source_field = step.inputs.get("source_field", "description")
        extract_fields = step.inputs.get("extract_fields", [])
        model = step.inputs.get("model", "gpt-3.5-turbo")
        
        self.logger.info(f"Extracting {extract_fields} from {source_field} using {model}")
        
        # Get source text from context
        source_text = context.get(source_field, "")
        
        # Simulate LLM processing
        await asyncio.sleep(0.5)  # Simulate API call
        
        # Mock extraction results
        extracted_data = {}
        for field in extract_fields:
            if field == "amount":
                extracted_data[field] = 250000.00
            elif field == "department":
                extracted_data[field] = "Engineering"
            elif field == "justification":
                extracted_data[field] = "Required for Q4 infrastructure upgrade"
            elif field == "risk_level":
                extracted_data[field] = "medium"
            else:
                extracted_data[field] = f"Extracted value for {field}"
        
        return {
            "extracted_fields": extracted_data,
            "confidence_scores": {field: random.uniform(0.85, 0.99) for field in extract_fields},
            "model_used": model,
            "tokens_used": random.randint(100, 500),
            "extraction_time": datetime.now(timezone.utc).isoformat()
        }


class ValidationAgent(BaseStepAgent):
    """
    Agent for data validation steps.
    
    Validates data against specified rules and constraints.
    """
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute validation logic."""
        # Extract inputs
        required_fields = step.inputs.get("required_fields", [])
        validation_rules = step.inputs.get("rules", {})
        
        self.logger.info(f"Validating {len(required_fields)} required fields")
        
        # Simulate validation
        await asyncio.sleep(0.1)
        
        validation_errors = []
        validation_warnings = []
        
        # Check required fields
        for field in required_fields:
            if field not in context or context[field] is None:
                validation_errors.append(f"Required field '{field}' is missing")
        
        # Apply validation rules
        for field, rule in validation_rules.items():
            if field in context:
                value = context[field]
                
                # Example validation rules
                if "min" in rule and value < rule["min"]:
                    validation_errors.append(f"{field} is below minimum ({value} < {rule['min']})")
                if "max" in rule and value > rule["max"]:
                    validation_errors.append(f"{field} exceeds maximum ({value} > {rule['max']})")
                if "pattern" in rule:
                    # Mock pattern validation
                    validation_warnings.append(f"{field} pattern validation not implemented")
        
        is_valid = len(validation_errors) == 0
        
        return {
            "is_valid": is_valid,
            "errors": validation_errors,
            "warnings": validation_warnings,
            "validated_fields": list(context.keys()),
            "validation_time": datetime.now(timezone.utc).isoformat()
        }


class NotificationAgent(BaseStepAgent):
    """
    Agent for sending notifications.
    
    Handles various notification channels (email, slack, etc).
    """
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute notification logic."""
        # Extract inputs
        template = step.inputs.get("template", "default")
        recipients = step.inputs.get("recipients", [])
        channel = step.inputs.get("channel", "email")
        
        self.logger.info(f"Sending {template} notification to {len(recipients)} recipients via {channel}")
        
        # Simulate sending notifications
        await asyncio.sleep(0.15)
        
        # Mock notification results
        sent_notifications = []
        for recipient in recipients:
            sent_notifications.append({
                "recipient": recipient,
                "channel": channel,
                "status": "sent",
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
        
        return {
            "notifications_sent": len(sent_notifications),
            "details": sent_notifications,
            "template": template,
            "channel": channel
        }


class TransformAgent(BaseStepAgent):
    """
    Agent for data transformation steps.
    
    Transforms data from one format to another.
    """
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute transformation logic."""
        # Extract inputs
        transform_type = step.inputs.get("type", "json")
        source_fields = step.inputs.get("source_fields", [])
        target_format = step.inputs.get("target_format", {})
        
        self.logger.info(f"Transforming {len(source_fields)} fields to {transform_type}")
        
        # Simulate transformation
        await asyncio.sleep(0.1)
        
        # Mock transformation
        transformed_data = {}
        for field in source_fields:
            if field in context:
                # Simple transformation examples
                transformed_data[f"{field}_transformed"] = str(context[field]).upper()
        
        return {
            "transformed_data": transformed_data,
            "transform_type": transform_type,
            "fields_processed": len(source_fields),
            "transformation_time": datetime.now(timezone.utc).isoformat()
        }


class DecisionAgent(BaseStepAgent):
    """
    Agent for decision/routing steps.
    
    Makes decisions based on conditions and routes to appropriate next steps.
    """
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute decision logic."""
        # Extract inputs
        conditions = step.inputs.get("conditions", {})
        default_route = step.inputs.get("default_route", "continue")
        
        self.logger.info(f"Evaluating {len(conditions)} conditions")
        
        # Simulate decision evaluation
        await asyncio.sleep(0.05)
        
        # Evaluate conditions (simplified)
        decision = default_route
        condition_results = {}
        
        for condition_name, condition in conditions.items():
            # Mock condition evaluation
            field = condition.get("field")
            operator = condition.get("operator", "eq")
            value = condition.get("value")
            
            if field in context:
                context_value = context[field]
                
                if operator == "eq" and context_value == value:
                    condition_results[condition_name] = True
                    decision = condition.get("route", decision)
                elif operator == "gt" and context_value > value:
                    condition_results[condition_name] = True
                    decision = condition.get("route", decision)
                elif operator == "lt" and context_value < value:
                    condition_results[condition_name] = True
                    decision = condition.get("route", decision)
                else:
                    condition_results[condition_name] = False
        
        return {
            "decision": decision,
            "condition_results": condition_results,
            "evaluated_at": datetime.now(timezone.utc).isoformat()
        }


# Agent Registry
class AgentRegistry:
    """Registry for managing step agents."""
    
    def __init__(self):
        self.agents: Dict[str, BaseStepAgent] = {}
        self._initialize_default_agents()
    
    def _initialize_default_agents(self):
        """Initialize default agents."""
        self.register("approval", ApprovalAgent())
        self.register("llm_extract", LLMExtractionAgent())
        self.register("validation", ValidationAgent())
        self.register("notification", NotificationAgent())
        self.register("transform", TransformAgent())
        self.register("decision", DecisionAgent())
    
    def register(self, agent_type: str, agent: BaseStepAgent):
        """Register an agent."""
        self.agents[agent_type] = agent
        logger.info(f"Registered agent: {agent_type} -> {agent.name}")
    
    def get(self, agent_type: str) -> Optional[BaseStepAgent]:
        """Get an agent by type."""
        return self.agents.get(agent_type)
    
    def list_agents(self) -> List[str]:
        """List all registered agent types."""
        return list(self.agents.keys())


# Global registry instance
agent_registry = AgentRegistry()