# Agent Structure - Consolidated and Organized

## Clean Agent Organization

All agents are now consolidated in the `/agents/` directory with clear subdirectories:

```
agents/
├── __init__.py              # Main agent exports
├── core/                    # Core agent framework
│   ├── __init__.py
│   ├── base_agent.py       # Base agent class
│   ├── agent_types.py      # Agent type definitions
│   └── orchestrator.py     # Agent orchestration
├── registry.py             # Central agent registration
└── common/                  # Common agents shared across domains
    ├── __init__.py
    ├── cost_estimator.py        # Extract and estimate costs
    ├── roi_estimator.py         # Calculate ROI, NPV, payback
    ├── description_generator.py # Generate project descriptions
    ├── justification_writer.py  # Write business justifications
    ├── proposal_number_generator.py # Generate unique IDs
    └── autofill_agent.py        # Orchestrate form filling
```

## What Was Cleaned Up

### Removed Redundant Directories:
- `/agents/domains/` - Redundant with domain organization
- `/agents/implementations/` - Not needed
- `/domains/capex/agents/` - Agents should be in agents folder
- `/domains/opex/agents/` - Agents should be in agents folder
- `/libs/agents/` - Redundant
- `/orchestration/` - Built into agents/framework

### Benefits:
1. **Single source of truth** - All agents in `/agents/`
2. **Clear organization** - Domain-specific subdirectories
3. **No confusion** - No duplicate agent directories
4. **Easy imports** - `from agents.common import CostEstimatorAgent`

## Import Examples

```python
# Core agent functionality
from agents.core import BaseAgent, AgentOrchestrator, get_orchestrator

# Common agents (used across CapEx, OpEx, etc.)
from agents.common import (
    CostEstimatorAgent,
    ROIEstimatorAgent,
    DescriptionAgent,
    JustificationAgent,
    ProposalNumberAgent,
    AutofillAgent
)

# Register all agents
from agents import register_all_agents

# Initialize system
orchestrator = get_orchestrator()
register_all_agents()
```

## Domain Structure

The `/domains/` folder now focuses on:
- Business logic and services
- Domain-specific workflows
- Data models
- APIs

Agents that serve these domains are centralized in `/agents/[domain]/`.
