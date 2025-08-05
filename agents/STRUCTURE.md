# Agents Structure

## Overview
Task-oriented AI agents organized with common reusable agents and domain-specific agents. Common agents in `/common/` can be used across multiple domains (CapEx, OpEx, HR, etc.), while domain-specific agents are organized by business area.

## Directory Structure

```
agents/
├── framework/              # Agent framework base classes
│   ├── base_agent.py      # Base class for all agents
│   ├── agent_types.py     # Agent type definitions
│   └── orchestrator.py    # Agent orchestration
│
├── common/                 # Common agents usable across domains
│   ├── cost_estimator.py  # Cost estimation for any domain
│   ├── roi_estimator.py   # ROI calculation for investments
│   ├── description_suggester.py  # Description generation
│   ├── justification_suggester.py # Business justification
│   ├── proposal_number_suggester.py # Proposal numbering
│   └── autofill_agent.py  # Form autofill capabilities
│
├── ingest/                 # Document processing and ingestion
│   ├── __init__.py        # Document ingestion package
│   └── ingestion.py       # PDF, Excel, text processing and chunking
│
└── registry.py            # Agent registration and discovery
```

## Agent Types

Each agent extends `BaseAgent` and implements specific capabilities:
- **Task Execution** - Performs specific tasks
- **Tool Usage** - Can use multiple tools
- **Composable** - Can be orchestrated together

## Example Usage

```python
from agents.common import CostEstimatorAgent
from agents.framework import get_orchestrator

# Initialize agent
agent = CostEstimatorAgent()

# Use directly
result = await agent.process({
    "context": "Server upgrade project",
    "task_type": "cost_estimation",
    "parameters": {
        "project_name": "Server Upgrade",
        "requirements": "10 high-performance servers"
    }
})

# Or use through orchestrator
orchestrator = get_orchestrator()
orchestrator.register_agent(agent)
result = await orchestrator.execute_agent(
    "cost_estimator",
    "cost_estimation",
    {"project_name": "Server Upgrade"}
)
```

## Adding New Agents

### Common Agents (Reusable across domains)
1. Add agent to `agents/common/` folder
2. Implement agent extending `BaseAgent` from `agents.framework`
3. Export from `agents/common/__init__.py`
4. Register in `registry.py`

### Domain-Specific Agents
1. Create domain folders under `agents/` as needed
2. Implement agent extending `BaseAgent`
3. Create appropriate `__init__.py` files
4. Register in `registry.py`

## Key Differences: Agents vs Assistants

- **Agents**: Task-oriented, autonomous, tool-using
- **Assistants**: Conversational, context-aware, user-facing
