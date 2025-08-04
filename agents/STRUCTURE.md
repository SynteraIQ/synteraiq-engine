# Agents Structure

## Overview
Task-oriented AI agents organized by business domain and subdomain following the pattern: `{domain}/{subdomain}/{agent}`

## Directory Structure

```
agents/
├── core/                    # Core agent framework
│   ├── base_agent.py       # Base class for all agents
│   ├── agent_types.py      # Agent type definitions
│   └── orchestrator.py     # Agent orchestration
│
├── finance/                # Finance domain
│   ├── capex/             # Capital Expenditure
│   │   ├── cost_estimator.py
│   │   ├── roi_estimator.py
│   │   ├── proposal_number_generator.py
│   │   ├── description_generator.py
│   │   ├── justification_writer.py
│   │   └── autofill_agent.py
│   ├── opex/              # Operating Expenditure
│   └── procurement/       # Procurement & Vendor Management
│
├── hr/                    # Human Resources domain
│   ├── recruitment/       # Hiring & Onboarding
│   └── benefits/          # Benefits Management
│
├── it/                    # IT domain
│   └── helpdesk/         # IT Support
│
└── legal/                # Legal domain
    └── contracts/        # Contract Management
```

## Agent Types

Each agent extends `BaseAgent` and implements specific capabilities:
- **Task Execution** - Performs specific tasks
- **Tool Usage** - Can use multiple tools
- **Composable** - Can be orchestrated together

## Example Usage

```python
from agents.finance.capex import CostEstimatorAgent

# Initialize agent
agent = CostEstimatorAgent()

# Execute task
result = await agent.execute({
    "project_name": "Server Upgrade",
    "requirements": "10 high-performance servers"
})
```

## Adding New Agents

1. Create domain/subdomain folders if needed
2. Implement agent extending `BaseAgent`
3. Register with orchestrator in `registry.py`
4. Add to appropriate `__init__.py` files

## Key Differences: Agents vs Assistants

- **Agents**: Task-oriented, autonomous, tool-using
- **Assistants**: Conversational, context-aware, user-facing