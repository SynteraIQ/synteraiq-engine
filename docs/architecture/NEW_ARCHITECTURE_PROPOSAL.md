# Revised Architecture Proposal

## Problems with Current Structure
1. `ai_engines` and `domain_engines` at same level is confusing
2. Missing orchestrator engines (LangGraph for agents, Temporal for workflows)
3. `context_ingestion` not integrated into architecture
4. Naming doesn't clearly show relationships

## Proposed New Structure

```
synteraiq-engine/
├── core/                      # Core platform infrastructure
│   ├── auth_engine/          # Authentication & Authorization
│   ├── data_engine/          # Data access & CRUD operations
│   ├── notification_engine/  # Notifications & messaging
│   └── context_engine/       # Context ingestion & management
│
├── orchestrators/            # Orchestration layers
│   ├── agent_orchestrator/   # LangGraph-based agent orchestration
│   │   ├── core/            # LangGraph integration
│   │   ├── chains/          # Agent chains
│   │   └── workflows/       # Agent workflows
│   │
│   └── workflow_orchestrator/ # Temporal-based workflow orchestration
│       ├── core/             # Temporal integration
│       ├── activities/       # Workflow activities
│       └── workflows/        # Business workflows
│
├── ai/                       # AI capabilities (unified)
│   ├── agents/              # AI Agents
│   │   ├── core/           # Base agent framework
│   │   ├── tools/          # Agent tools
│   │   └── implementations/ # Specific agents
│   │
│   └── assistants/          # AI Assistants
│       ├── core/           # Base assistant framework
│       └── implementations/ # Specific assistants
│
├── domains/                 # Business domains
│   ├── capex/              # Capital Expenditure
│   │   ├── models/         # CapEx data models
│   │   ├── services/       # CapEx business logic
│   │   ├── agents/         # CapEx-specific agents
│   │   └── workflows/      # CapEx workflows
│   │
│   └── opex/               # Operating Expenditure
│       ├── models/         # OpEx data models
│       ├── services/       # OpEx business logic
│       └── workflows/      # OpEx workflows
│
├── api/                    # API Gateway
│   ├── routers/           # API endpoints
│   ├── middleware/        # API middleware
│   └── main.py           # FastAPI app
│
└── shared/                # Shared components
    ├── contracts/         # Interfaces & contracts
    ├── utils/            # Common utilities
    └── types/            # Shared types
```

## Key Improvements

### 1. Clear Hierarchy
- **Core**: Platform infrastructure (auth, data, notifications, context)
- **Orchestrators**: Dedicated orchestration engines
- **AI**: Unified AI capabilities (agents & assistants)
- **Domains**: Business domain logic
- **API**: Thin API layer

### 2. Two Orchestrators
- **Agent Orchestrator**: LangGraph for AI agent coordination
- **Workflow Orchestrator**: Temporal for business process workflows

### 3. Context Engine
- Integrates `context_ingestion` as a core engine
- Manages document processing, embeddings, vector stores
- Provides context to AI agents/assistants

### 4. Better Naming
- No more confusing `ai_engines` vs `domain_engines`
- Clear separation: `core`, `orchestrators`, `ai`, `domains`
- Each level has distinct responsibility

## Migration Path

1. Create new structure alongside existing
2. Move `engines/*` → `core/*`
3. Move `ai_engines/*` → `ai/*`
4. Move `domain_engines/*` → `domains/*`
5. Create orchestrator engines
6. Integrate context_ingestion as context_engine
