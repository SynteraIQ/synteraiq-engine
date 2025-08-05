# Final Platform Architecture

## Overview
Clean, hierarchical architecture with clear separation of concerns and two distinct orchestration engines.

## Directory Structure

```
synteraiq-engine/
├── core/                      # Core platform infrastructure
│   ├── auth_engine/          # Authentication & Authorization
│   ├── data_engine/          # Data access & CRUD operations
│   ├── notification_engine/  # Notifications & messaging
│   └── context_engine/       # Context ingestion & RAG
│
├── flow/                     # Workflow orchestration engine
│   ├── temporal_engine/      # Temporal-based implementation
│   │   ├── go_workers/      # High-performance Go workers
│   │   └── python_workers/  # Flexible Python workers
│   ├── workflow_definitions/ # Workflow specifications
│   └── orchestration_core/  # Core interfaces and models
│
├── agents/                   # AI Agents with built-in orchestration
│   └── core/                # Includes orchestrator.py
├── assistants/               # AI Assistants (conversational)
│
├── domains/                 # Business domains
│   ├── capex/              # Capital Expenditure
│   └── opex/               # Operating Expenditure
│
├── api/                     # API Gateway
└── shared/                 # Shared components
```

## Key Components

### 1. Core Infrastructure (`/platform/`)
Platform-level services that all other components depend on:
- **auth_engine**: JWT, OAuth, permissions, multi-tenancy
- **data_engine**: Repositories, CRUD, database patterns
- **notification_engine**: Email, SMS, push notifications
- **context_engine**: Document processing, embeddings, vector search

### 2. Orchestration Layers

#### Agent Orchestration
Built into `/agents/framework/orchestrator.py`:
- Manages AI agent coordination
- Handles agent registration and task routing
- Short-lived, synchronous operations

#### Workflow Orchestration (`/flow/`)
Enterprise-grade workflow orchestration:
- **Temporal Engine**: Durable, scalable workflow execution
- **Go Workers**: High-performance for CPU-intensive tasks
- **Python Workers**: Flexible for AI/ML integration
- **Workflow Definitions**: Declarative workflow specifications
- Long-running, asynchronous business processes

### 3. AI Components (top level)
AI capabilities at the root level:
- **`/agents/`**: Tool-using AI for specific tasks
- **`/assistants/`**: Conversational AI for user interaction

### 4. Business Domains (`/domains/`)
Domain-specific logic separated by business area:
- Each domain has its own models, services, agents, workflows
- Domains can be independently developed and deployed

## Benefits

1. **Clear Hierarchy**: No confusion about what goes where
2. **Two Orchestrators**: Right tool for right job (AI vs Business Process)
3. **Unified AI**: All AI capabilities in one place
4. **Domain Isolation**: Business domains are self-contained
5. **Core Reusability**: Infrastructure shared across all domains

## Import Examples

```python
# Core infrastructure
from core.auth_engine import authenticate, authorize
from core.data_engine import get_repository
from core.context_engine import ingest_document

# Agent orchestration (built-in)
from agents.core import get_orchestrator, AgentOrchestrator

# Business workflows (domain-specific)
from domains.capex.workflows import CapExWorkflow

# AI capabilities
from agents import BaseAgent, CostEstimatorAgent
from assistants import BaseAssistant, CapExAssistant

# Domain logic
from domains.capex import CapExService, CapExWorkflow
```
