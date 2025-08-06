# SynteraIQ Architecture

## Vision
A clean, assistant-centric, agent-enabled enterprise platform for AI-driven business workflows.

## Directory Structure

```
synteraiq-engine/
├── api_gateway/               # Single entrypoint (FastAPI) for all clients
│   ├── main.py               # FastAPI app initialization
│   ├── middleware/           # Auth, CORS, rate limiting
│   ├── routes/              # API routes that delegate to assistants
│   └── dependencies/        # Shared dependencies (auth, db)
│
├── assistants/               # Productized AI assistants (brains & workflows)
│   └── finance/
│       └── capex_assistant/
│           ├── __init__.py
│           ├── schemas/      # Pydantic request/response models
│           ├── services/     # Business rules (CapEx validation, calculations)
│           ├── orchestrator/ # Temporal workflows for complex operations
│           └── prompts/      # LLM prompts for CapEx domain
│
├── agents/                   # Stateless runtime executors
│   ├── approval_agent/      # Handles approval workflows
│   ├── budget_agent/        # Budget validation and allocation
│   ├── notification_agent/  # Sends notifications
│   └── framework/           # Base agent classes and orchestration
│
├── platform/                # Shared infrastructure & persistence
│   ├── core/               # Base classes and utilities
│   │   ├── base.py        # BaseEntity
│   │   ├── mixins.py      # SoftDelete, TenantScoped, etc.
│   │   └── utils.py       # Shared utilities
│   │
│   ├── entities/          # Domain models
│   │   ├── core/         # Tenant-wide entities
│   │   │   ├── account.py
│   │   │   ├── workspace.py
│   │   │   ├── user.py
│   │   │   └── rbac.py
│   │   └── finance/      # Finance domain entities
│   │       ├── project.py
│   │       ├── budget_line.py
│   │       └── approval.py
│   │
│   ├── data_layer/       # Repository pattern
│   │   ├── core_repository/
│   │   │   ├── account_repository.py
│   │   │   ├── workspace_repository.py
│   │   │   └── user_repository.py
│   │   └── finance_repository/
│   │       ├── project_repository.py
│   │       └── budget_repository.py
│   │
│   └── db/              # Database management
│       ├── engine.py
│       ├── session.py
│       ├── health.py
│       └── migrations/
```

## Key Principles

### 1. **Separation of Concerns**
- **API Gateway**: HTTP interface only, no business logic
- **Assistants**: Domain-specific business logic and AI orchestration
- **Agents**: Stateless executors for specific tasks
- **Platform**: Shared infrastructure, entities, and data access

### 2. **Domain-Driven Design**
- Entities organized by domain (core, finance, hr, etc.)
- Each assistant owns its domain logic
- Repositories provide clean data access

### 3. **AI-First Architecture**
- Assistants are the primary interface for complex operations
- Agents handle discrete, stateless tasks
- LLM integration at assistant and agent levels

### 4. **Multi-tenancy**
- Account → Workspace → Resources hierarchy
- Tenant isolation at data layer
- RBAC with scope-based permissions

## Data Flow

```
Client Request
    ↓
API Gateway (FastAPI)
    ↓
Assistant (Business Logic + AI)
    ↓
Agents (Task Execution)
    ↓
Platform (Data Layer)
    ↓
Database
```

## Example: CapEx Request Flow

1. **Client** sends POST /api/v1/capex/projects
2. **API Gateway** validates request, checks auth
3. **CapEx Assistant** receives request:
   - Validates business rules
   - Enriches with AI suggestions
   - Orchestrates workflow via Temporal
4. **Agents** execute tasks:
   - Budget Agent checks allocation
   - Approval Agent routes to approvers
   - Notification Agent sends updates
5. **Platform** persists data:
   - Project repository saves project
   - Audit trail recorded
   - Events published

## Migration Strategy

### Phase 1: Platform Layer
1. Move entities to platform/entities/
2. Create repository layer
3. Centralize database management

### Phase 2: Assistants
1. Create finance assistant structure
2. Move business logic from services
3. Implement Temporal workflows

### Phase 3: Agents
1. Extract stateless operations
2. Create agent framework
3. Implement specific agents

### Phase 4: API Gateway
1. Consolidate all routes
2. Remove business logic
3. Add middleware layer

## Technology Stack

- **API**: FastAPI + Pydantic
- **Assistants**: Python + LangChain
- **Agents**: Python + Async
- **Workflows**: Temporal
- **Database**: PostgreSQL
- **Cache**: Redis
- **Search**: Elasticsearch (future)
- **Queue**: RabbitMQ/Kafka (future)

## Security & Compliance

- JWT-based authentication
- RBAC with fine-grained permissions
- Audit trail for all operations
- Data encryption at rest
- PII handling compliance
- Multi-tenant data isolation