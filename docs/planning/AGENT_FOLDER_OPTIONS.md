# Agent Folder Structure Options

## Current Issue
- `core/` = Framework (BaseAgent, orchestrator)
- `common/` = Shared implementations
- This is confusing!

## Option 1: Implementations at Root (Recommended)
```
agents/
├── core/                    # Framework only
│   ├── base_agent.py
│   ├── agent_types.py
│   └── orchestrator.py
├── autofill_agent.py       # Agents at root level
├── cost_estimator.py
├── description_suggester.py
├── justification_suggester.py
├── proposal_id_suggester.py
├── roi_estimator.py
└── registry.py
```
**Pros**: Simple, flat, clear
**Cons**: Root gets crowded with many agents

## Option 2: Use 'implementations'
```
agents/
├── core/                    # Framework
├── implementations/         # All agent implementations
│   ├── autofill_agent.py
│   ├── cost_estimator.py
│   └── ...
└── registry.py
```
**Pros**: Clear separation
**Cons**: Extra nesting

## Option 3: Everything in Core
```
agents/
└── core/
    ├── framework/          # Base classes
    │   ├── base_agent.py
    │   └── orchestrator.py
    ├── autofill_agent.py   # Implementations
    ├── cost_estimator.py
    └── ...
```
**Pros**: One folder
**Cons**: Mixes framework with implementations
