# Production Architecture for Agents and Assistants

## Current State
- Agents: base_agent.py and other agents in /agents folder
- Assistants: core framework in /assistants/framework, assistants in /assistants

## Target Architecture

```
synteraiq-engine/
├── agents/                          # Agent Framework
│   ├── __init__.py
│   ├── core/                        # Core agent framework
│   │   ├── __init__.py
│   │   ├── base_agent.py           # BaseAgent, AgentType, AgentOrchestrator
│   │   ├── orchestrator.py         # Agent orchestration logic
│   │   └── registry.py             # Agent registration and discovery
│   │
│   ├── domains/                     # Domain-specific agents
│   │   ├── __init__.py
│   │   ├── capex/                  # CapEx agents
│   │   │   ├── __init__.py
│   │   │   ├── cost_estimator.py
│   │   │   ├── roi_estimator.py
│   │   │   ├── proposal_number.py
│   │   │   ├── description_agent.py
│   │   │   └── justification_agent.py
│   │   │
│   │   └── opex/                   # OpEx agents (future)
│   │       └── __init__.py
│   │
│   └── autofill_agent.py          # Generic autofill agent
│
├── assistants/                      # Assistant Framework
│   ├── __init__.py
│   ├── core/                        # Core assistant framework
│   │   ├── __init__.py
│   │   ├── base_assistant.py       # BaseAssistant, AssistantEngine
│   │   ├── engine.py               # Assistant engine logic
│   │   └── registry.py             # Assistant registration
│   │
│   ├── domains/                     # Domain-specific assistants
│   │   ├── __init__.py
│   │   ├── capex/                  # CapEx assistant
│   │   │   ├── __init__.py
│   │   │   ├── capex_assistant.py
│   │   │   ├── chains/             # LangChain implementations
│   │   │   ├── prompts/            # Prompt templates
│   │   │   └── services/           # Business logic
│   │   │
│   │   └── opex/                   # OpEx assistant
│   │       ├── __init__.py
│   │       └── opex_assistant.py
│   │
│   └── universal_assistant.py      # Generic assistant (future)
│
├── orchestrator/                    # High-level orchestration
│   ├── __init__.py
│   ├── capex_orchestrator.py       # CapEx workflow orchestration
│   └── workflow.py                 # Generic workflow management
│
└── api/routers/               # API Layer
    ├── agents/                     # Agent API endpoints
    ├── assistants/                 # Assistant API endpoints
    └── domains/                    # Domain-specific endpoints
```

## Benefits

1. **Consistency**: Parallel structure for agents and assistants
2. **Scalability**: Easy to add new domains (HR, Finance, etc.)
3. **Separation**: Clear separation between core framework and implementations
4. **Modularity**: Each domain is self-contained
5. **Discoverability**: Easy to find related code

## Migration Steps

1. Create agents/framework directory and move base_agent.py
2. Create agents/domains/capex and move CapEx agents
3. Reorganize assistants to match structure
4. Update all imports
5. Test everything works
