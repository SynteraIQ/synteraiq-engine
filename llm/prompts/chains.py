"""
Prompt Chains for Multi-step Reasoning

Implements chain-of-thought prompting and complex reasoning chains.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Union
from enum import Enum
import json


class StepType(Enum):
    """Types of steps in a chain"""
    PROMPT = "prompt"          # Standard prompt
    REASONING = "reasoning"     # Chain-of-thought reasoning
    EXTRACTION = "extraction"   # Data extraction
    VALIDATION = "validation"   # Validate previous output
    REFINEMENT = "refinement"   # Refine previous output
    DECISION = "decision"       # Make a decision
    SUMMARY = "summary"         # Summarize results


@dataclass
class ChainStep:
    """Single step in a prompt chain"""
    step_id: str
    name: str
    step_type: StepType
    prompt_template: str
    
    # Dependencies
    depends_on: List[str] = field(default_factory=list)  # Previous step IDs
    
    # Configuration
    system_prompt: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    
    # Validation
    validator: Optional[Callable[[Any], bool]] = None
    retry_on_failure: bool = True
    max_retries: int = 3
    
    # Output processing
    output_parser: Optional[Callable[[str], Any]] = None
    output_format: Optional[str] = None  # json, text, list, etc.
    
    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def format(self, context: Dict[str, Any]) -> str:
        """Format the prompt with context"""
        try:
            return self.prompt_template.format(**context)
        except KeyError as e:
            raise ValueError(f"Missing variable in step '{self.name}': {e}")
    
    def validate_output(self, output: Any) -> bool:
        """Validate step output"""
        if self.validator:
            return self.validator(output)
        return True
    
    def parse_output(self, raw_output: str) -> Any:
        """Parse raw output"""
        if self.output_parser:
            return self.output_parser(raw_output)
        
        # Default parsing based on format
        if self.output_format == "json":
            try:
                return json.loads(raw_output)
            except json.JSONDecodeError:
                # Try to extract JSON from text
                import re
                json_match = re.search(r'\{.*\}', raw_output, re.DOTALL)
                if json_match:
                    return json.loads(json_match.group())
                raise ValueError("Failed to parse JSON output")
        
        return raw_output


@dataclass
class ChainResult:
    """Result of executing a prompt chain"""
    chain_name: str
    success: bool
    
    # Step results
    step_results: Dict[str, Any] = field(default_factory=dict)
    step_outputs: Dict[str, Any] = field(default_factory=dict)
    
    # Execution metadata
    total_tokens: int = 0
    total_cost: float = 0.0
    total_latency_ms: float = 0.0
    
    # Errors
    errors: List[Dict[str, Any]] = field(default_factory=list)
    
    # Final output
    final_output: Optional[Any] = None
    
    def add_step_result(
        self,
        step_id: str,
        output: Any,
        tokens: int = 0,
        cost: float = 0.0,
        latency_ms: float = 0.0,
        error: Optional[str] = None
    ):
        """Add result for a step"""
        self.step_outputs[step_id] = output
        self.step_results[step_id] = {
            "output": output,
            "tokens": tokens,
            "cost": cost,
            "latency_ms": latency_ms,
            "error": error
        }
        
        self.total_tokens += tokens
        self.total_cost += cost
        self.total_latency_ms += latency_ms
        
        if error:
            self.errors.append({
                "step_id": step_id,
                "error": error
            })
    
    def get_step_output(self, step_id: str) -> Optional[Any]:
        """Get output from a specific step"""
        return self.step_outputs.get(step_id)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "chain_name": self.chain_name,
            "success": self.success,
            "step_results": self.step_results,
            "total_tokens": self.total_tokens,
            "total_cost": self.total_cost,
            "total_latency_ms": self.total_latency_ms,
            "errors": self.errors,
            "final_output": self.final_output
        }


class PromptChain:
    """
    Multi-step prompt chain for complex reasoning
    """
    
    def __init__(
        self,
        name: str,
        description: Optional[str] = None
    ):
        self.name = name
        self.description = description
        self.steps: Dict[str, ChainStep] = {}
        self.step_order: List[str] = []
        
        # Chain configuration
        self.max_total_tokens: Optional[int] = None
        self.max_total_cost: Optional[float] = None
        
        # Metadata
        self.metadata: Dict[str, Any] = {}
    
    def add_step(self, step: ChainStep) -> "PromptChain":
        """Add a step to the chain"""
        if step.step_id in self.steps:
            raise ValueError(f"Step '{step.step_id}' already exists")
        
        self.steps[step.step_id] = step
        
        # Update step order based on dependencies
        self._update_step_order()
        
        return self
    
    def _update_step_order(self):
        """Update step execution order based on dependencies"""
        # Topological sort for dependency resolution
        visited = set()
        order = []
        
        def visit(step_id: str):
            if step_id in visited:
                return
            visited.add(step_id)
            
            step = self.steps.get(step_id)
            if step:
                for dep in step.depends_on:
                    if dep in self.steps:
                        visit(dep)
                order.append(step_id)
        
        for step_id in self.steps:
            visit(step_id)
        
        self.step_order = order
    
    def remove_step(self, step_id: str) -> bool:
        """Remove a step from the chain"""
        if step_id not in self.steps:
            return False
        
        # Check if other steps depend on this
        for step in self.steps.values():
            if step_id in step.depends_on:
                raise ValueError(f"Cannot remove step '{step_id}': other steps depend on it")
        
        del self.steps[step_id]
        self._update_step_order()
        return True
    
    def get_step(self, step_id: str) -> Optional[ChainStep]:
        """Get a specific step"""
        return self.steps.get(step_id)
    
    def validate(self) -> List[str]:
        """Validate the chain configuration"""
        issues = []
        
        if not self.steps:
            issues.append("Chain has no steps")
        
        # Check for circular dependencies
        for step_id, step in self.steps.items():
            if step_id in step.depends_on:
                issues.append(f"Step '{step_id}' depends on itself")
            
            for dep in step.depends_on:
                if dep not in self.steps:
                    issues.append(f"Step '{step_id}' depends on unknown step '{dep}'")
        
        # Check for unreachable steps
        reachable = set()
        
        def mark_reachable(step_id: str):
            if step_id in reachable:
                return
            reachable.add(step_id)
            
            for other_id, other_step in self.steps.items():
                if step_id in other_step.depends_on:
                    mark_reachable(other_id)
        
        # Find steps with no dependencies (starting points)
        for step_id, step in self.steps.items():
            if not step.depends_on:
                mark_reachable(step_id)
        
        unreachable = set(self.steps.keys()) - reachable
        if unreachable:
            issues.append(f"Unreachable steps: {unreachable}")
        
        return issues
    
    def clone(self, new_name: Optional[str] = None) -> "PromptChain":
        """Create a copy of the chain"""
        import copy
        
        cloned = PromptChain(
            name=new_name or f"{self.name}_copy",
            description=self.description
        )
        
        # Deep copy steps
        for step_id, step in self.steps.items():
            cloned.steps[step_id] = copy.deepcopy(step)
        
        cloned.step_order = self.step_order.copy()
        cloned.max_total_tokens = self.max_total_tokens
        cloned.max_total_cost = self.max_total_cost
        cloned.metadata = copy.deepcopy(self.metadata)
        
        return cloned
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "name": self.name,
            "description": self.description,
            "steps": {
                step_id: {
                    "step_id": step.step_id,
                    "name": step.name,
                    "step_type": step.step_type.value,
                    "prompt_template": step.prompt_template,
                    "depends_on": step.depends_on,
                    "system_prompt": step.system_prompt,
                    "temperature": step.temperature,
                    "max_tokens": step.max_tokens,
                    "output_format": step.output_format,
                    "metadata": step.metadata
                }
                for step_id, step in self.steps.items()
            },
            "step_order": self.step_order,
            "max_total_tokens": self.max_total_tokens,
            "max_total_cost": self.max_total_cost,
            "metadata": self.metadata
        }


class ChainExecutor:
    """
    Executes prompt chains with LLM integration
    """
    
    def __init__(self, llm_client=None):
        """
        Initialize executor
        
        Args:
            llm_client: LLM client for executing prompts
        """
        self.llm_client = llm_client
        self.execution_history: List[ChainResult] = []
    
    async def execute(
        self,
        chain: PromptChain,
        initial_context: Dict[str, Any],
        skip_steps: Optional[List[str]] = None,
        stop_on_error: bool = True
    ) -> ChainResult:
        """
        Execute a prompt chain
        
        Args:
            chain: The chain to execute
            initial_context: Initial context/variables
            skip_steps: Steps to skip
            stop_on_error: Whether to stop on first error
            
        Returns:
            ChainResult with execution details
        """
        result = ChainResult(chain_name=chain.name, success=True)
        context = initial_context.copy()
        skip_steps = skip_steps or []
        
        for step_id in chain.step_order:
            if step_id in skip_steps:
                continue
            
            step = chain.steps[step_id]
            
            # Check dependencies
            for dep in step.depends_on:
                if dep not in result.step_outputs:
                    error = f"Dependency '{dep}' not satisfied for step '{step_id}'"
                    result.add_step_result(step_id, None, error=error)
                    if stop_on_error:
                        result.success = False
                        return result
                    continue
            
            # Execute step
            try:
                step_output = await self._execute_step(step, context, result)
                
                # Validate output
                if not step.validate_output(step_output):
                    raise ValueError("Output validation failed")
                
                # Update context with step output
                context[step_id] = step_output
                
                # Record success (metrics would be filled by LLM client)
                result.add_step_result(step_id, step_output)
                
            except Exception as e:
                error = f"Step '{step_id}' failed: {str(e)}"
                result.add_step_result(step_id, None, error=error)
                
                if stop_on_error:
                    result.success = False
                    return result
        
        # Set final output (last step's output by default)
        if chain.step_order:
            last_step = chain.step_order[-1]
            result.final_output = result.get_step_output(last_step)
        
        self.execution_history.append(result)
        return result
    
    async def _execute_step(
        self,
        step: ChainStep,
        context: Dict[str, Any],
        result: ChainResult
    ) -> Any:
        """Execute a single step"""
        # Build context with previous step outputs
        step_context = context.copy()
        for dep in step.depends_on:
            if dep in result.step_outputs:
                step_context[f"{dep}_output"] = result.step_outputs[dep]
        
        # Format prompt
        prompt = step.format(step_context)
        
        # Execute with LLM (placeholder - would use actual LLM client)
        if self.llm_client:
            # This would call the actual LLM
            raw_output = await self._call_llm(
                prompt,
                step.system_prompt,
                step.temperature,
                step.max_tokens
            )
        else:
            # Mock output for testing
            raw_output = f"Mock output for step: {step.name}"
        
        # Parse output
        return step.parse_output(raw_output)
    
    async def _call_llm(
        self,
        prompt: str,
        system_prompt: Optional[str],
        temperature: Optional[float],
        max_tokens: Optional[int]
    ) -> str:
        """Call LLM (placeholder for actual implementation)"""
        # This would integrate with the actual LLM client
        if self.llm_client:
            # Example integration
            response = await self.llm_client.complete(
                prompt=prompt,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens
            )
            return response.content
        
        return "Mock LLM response"


# Registry for chains
_chain_registry: Dict[str, PromptChain] = {}


def register_chain(chain: PromptChain) -> bool:
    """Register a chain globally"""
    if chain.name in _chain_registry:
        return False
    _chain_registry[chain.name] = chain
    return True


def get_chain(name: str) -> Optional[PromptChain]:
    """Get a registered chain"""
    return _chain_registry.get(name)