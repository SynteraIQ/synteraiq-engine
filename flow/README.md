# Workflow Engine

## Directory Structure

```
flow/
├── framework/           # Core workflow execution components
│   ├── agent.py        # Base agent classes and interfaces
│   ├── executor.py     # Workflow execution engine
│   ├── step_agents.py  # Step agent implementations
│   └── registry.py     # Agent registry system
│
├── orchestrator/       # Temporal workflow orchestration
│   └── workflow_orchestrator.py  # Temporal-based orchestrator
│
├── utilities/          # Shared utilities
│   ├── metrics.py      # Performance and cost tracking
│   ├── visualization.py # Workflow diagram generation
│   ├── templates.py    # Reusable workflow templates
│   ├── retry.py        # Retry and compensation logic
│   └── hooks.py        # Event hooks and security context
│
├── test_utils/         # Testing utilities
│   ├── workflow_testing.py  # Test framework for workflows
│   └── mocks.py            # Mock agents and test data
│
└── examples/           # Example workflows
    ├── basic/          # Simple examples
    │   └── step_execution_demo.py
    ├── advanced/       # Complex examples
    │   └── workflow_complete_example.py
    └── templates/      # Template-based examples
```

## Parallel Test Structure

Tests are organized in a parallel structure under the `tests/` directory:

```
tests/
├── unit/               # Unit tests for individual components
│   ├── framework/      # Tests for flow/framework/*
│   ├── orchestrator/   # Tests for flow/orchestrator/*
│   ├── utilities/      # Tests for flow/utilities/*
│   └── test_utils/     # Tests for flow/test_utils/*
│
├── integration/        # Integration tests
│   └── test_workflow_integration.py
│
└── e2e/               # End-to-end tests
```

## Key Components

### Framework
The core workflow execution engine:
- **agent.py**: Base classes for all agent types (StepAgent, FlowAgent, DecisionAgent, etc.)
- **executor.py**: Main workflow execution logic with parallel/sequential support
- **step_agents.py**: Concrete implementations of step agents (Approval, Validation, LLM, etc.)
- **registry.py**: Dynamic agent registration and discovery

### Orchestrator
Temporal-based workflow orchestration for distributed execution:
- **workflow_orchestrator.py**: Temporal workflow definitions and step group execution

### Utilities
Shared utilities for workflow management:
- **metrics.py**: Track performance, cost, and execution metrics
- **visualization.py**: Generate workflow diagrams (ASCII, Mermaid, PlantUML)
- **templates.py**: Pre-built workflow templates (e.g., CapEx approval)
- **retry.py**: Retry logic with exponential backoff and compensation
- **hooks.py**: Lifecycle hooks and security context management

### Test Utils
Testing utilities (note: renamed from 'harness' to avoid conflict with company name):
- **workflow_testing.py**: WorkflowTestFramework for testing workflows
- **mocks.py**: Mock agents and test data generators

## Usage Examples

### Basic Workflow Execution

```python
from flow.framework.executor import execute_workflow, create_workflow
from flow.framework.step_agents import agent_registry

# Create workflow definition
workflow_dict = {
    "name": "Simple Approval",
    "steps": [
        {"id": "validate", "uses": "validation", "inputs": {...}},
        {"id": "approve", "uses": "approval", "inputs": {...}}
    ],
    "groups": [
        {"id": "main", "steps": ["validate", "approve"], "type": "sequential"}
    ],
    "flow": ["main"]
}

# Execute workflow
workflow = create_workflow(workflow_dict)
result = await execute_workflow(workflow, context)
```

### Parallel Execution

```python
# Define parallel steps
"groups": [
    {
        "id": "parallel_approvals",
        "steps": ["manager_approval", "finance_approval", "legal_approval"],
        "type": "parallel"  # All three approvals run concurrently
    }
]
```

### Custom Agent Registration

```python
from flow.framework.step_agents import BaseStepAgent, agent_registry

class CustomAgent(BaseStepAgent):
    async def execute(self, step, context):
        # Custom logic here
        return {"result": "success"}

# Register the agent
agent_registry.register("custom", CustomAgent())
```

## Testing

### Running Tests

```bash
# Run all tests
pytest tests/

# Run unit tests only
pytest tests/unit/

# Run integration tests
pytest tests/integration/

# Run tests for specific component
pytest tests/unit/framework/
```

### Writing Tests

Tests follow a parallel structure to the source code:
- Source: `flow/framework/executor.py`
- Test: `tests/unit/framework/test_executor.py`

## Development Guidelines

1. **No "Harness" naming**: Avoid using "harness" in class/function names (company name conflict)
2. **Parallel test structure**: Tests mirror the source structure under `tests/`
3. **Agent-based architecture**: All workflow steps are implemented as agents
4. **Async/await**: All execution is asynchronous for performance
5. **Type hints**: Use type hints for all public APIs
6. **Mock testing**: Use `test_utils/mocks.py` for test data

## Future Enhancements

- [ ] Persistent workflow state (database integration)
- [ ] Real Temporal integration
- [ ] Production-ready LLM agents
- [ ] Workflow versioning and migration
- [ ] Advanced routing and conditions
- [ ] Workflow monitoring dashboard
- [ ] Performance optimization
- [ ] Distributed execution support