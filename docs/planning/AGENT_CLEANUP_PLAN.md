# Agent Cleanup Plan

## Current Confusion

We have TWO different agent systems:

1. **Main Agent Framework** (`/agents/`)
   - For CapEx/OpEx autofill
   - Includes CostEstimator, ROI, Description agents
   - Used by agent routers

2. **Data Processing Agents** (`/api/services/integrations/agent_system.py`)
   - For smart upload processing
   - Different BaseAgent class
   - Used by smart_upload_service and chat_service

## Proposed Solution

### 1. Rename Data Processing System
To avoid confusion, rename `agent_system.py` to `data_processor_system.py`:
- BaseAgent → BaseDataProcessor
- AgentContext → ProcessorContext
- MultiAgentSystem → DataProcessingSystem

### 2. Clean Router Structure
```
api/routers/agents/
├── __init__.py
└── agent_router.py         # Unified agent endpoints
```

### 3. Create Agent Service Layer
```
api/services/agents/
├── __init__.py
├── agent_orchestration_service.py  # Main agent orchestration
└── agent_execution_service.py      # Agent execution logic
```

### 4. Clear Naming Convention
- **Agents**: AI agents for autofill, estimation, generation
- **Data Processors**: Upload data processing and validation
- **Services**: Business logic layer
- **Routers**: HTTP endpoints

## Benefits
1. No more confusion between two "agent" systems
2. Clear purpose for each component
3. Better maintainability
