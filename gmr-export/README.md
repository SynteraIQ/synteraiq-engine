# GMR CapEx-only Repository

This repository contains a minimal SynteraIQ Engine deployment configured specifically for GMR with only:

- **CapEx Management**: Full Capital Expenditure proposal, approval, and budget management
- **Core Platform**: Authentication, users, accounts, workspaces, RBAC
- **Simple OpenAI Chat**: Direct OpenAI integration without RAG/retrieval

## What's Included

✅ **Core Entities**:
- Users, Accounts, Workspaces, Departments
- RBAC (Roles, Permissions, Memberships)
- Audit logging

✅ **CapEx Domain**:
- CapEx Proposals
- AOP Projects and Budgets
- Approval Workflows
- Attachments and Cross-Utilization

✅ **Chat Service**:
- ChatService with PlaybookAgentRegistry
- CapExPlaybookAgent for domain-specific assistance
- ToolRegistry for querying CapEx business data (proposals, budgets, AOP)
- Conversation persistence via ChatSessionService
- No RAG/vector search dependencies (queries business data directly)

## What's Excluded

❌ **KnowledgeIQ / RAG**:
- Document ingestion and parsing
- Vector embeddings and search
- Hybrid search capabilities
- PDF parsing and chunking

❌ **IQ Framework / RAG**:
- AskIQ service
- Retrieval-augmented generation with vector search
- KnowledgeIQ document management
- Vector embeddings and Pinecone

❌ **Workflow Engine**:
- Complex workflow definitions
- Temporal workflow orchestration

❌ **Connect IQ**:
- Microsoft 365 integration
- External system connectors

## Setup

### Prerequisites

- Python 3.11+
- PostgreSQL 14+
- OpenAI API key

### Installation

```bash
# 1. Install Python dependencies
pip install -r requirements_gmr.txt

# 2. Set environment variables
export OPENAI_API_KEY=your-openai-api-key
export OPENAI_MODEL=gpt-4o-mini  # Optional, defaults to gpt-4o-mini
export DATABASE_URL=postgresql://user:pass@localhost:5432/synteraiq_engine

# 3. Initialize database
alembic upgrade head

# 4. Start the API
uvicorn api_gateway.main:app --host 0.0.0.0 --port 8000
```

### Environment Variables

```bash
# Database
DATABASE_URL=postgresql://user:pass@localhost:5432/synteraiq_engine

# OpenAI (Required for chat)
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini  # Optional

# API Configuration
API_V1_STR=/api/v1
ENABLE_CORS=true  # For local development
CORS_ORIGINS=http://localhost:3000,http://localhost:3001

# Logging
LOG_LEVEL=INFO
```

## Essential Migrations

The following Alembic migrations are required for GMR CapEx-only deployment:

1. **Core Entities** (001):
   - `96f459647a52_001_core_entities.py` - Users, Accounts, Workspaces, Departments

2. **RBAC** (002):
   - `0ccc54c6c4cf_002_rbac_and_memberships.py` - Roles, Permissions, Memberships

3. **Workflow Base** (003) - Required for approval workflows:
   - `35e8e8e2afd0_003_workflow_entities.py` - Workflow templates and definitions

4. **Finance/CapEx** (004):
   - `f3bf3d6db79a_004_finance_entities.py` - CapEx proposals, AOP projects, budgets

5. **Performance Indexes** (005):
   - `88247f6dfc40_005_performance_indexes.py` - Database indexes

6. **Seed Data** (006):
   - `fee16c338fec_006_seed_data.py` - Test account, user, roles

7. **Playbooks**:
   - `f18ba5bdc6d1_add_playbooks_table.py` - Playbook support for CapEx

8. **Playbook Integration**:
   - `d2e5f8a9b3c4_add_playbook_id_to_existing_entities.py` - Link entities to playbooks

**Note**: KnowledgeIQ migrations (007_knowledgeiq_entities, 008_chat_session_management) are NOT included in this branch.

## API Endpoints

### Authentication
- `POST /api/v1/auth/token` - Get access token
- `POST /api/v1/core/users` - Create user (admin)

### CapEx
- `GET /api/v1/playbooks/{playbook_slug}/proposals` - List proposals
- `POST /api/v1/playbooks/{playbook_slug}/proposals` - Create proposal
- `GET /api/v1/playbooks/{playbook_slug}/aop` - List AOP projects
- `GET /api/v1/playbooks/{playbook_slug}/approvals` - List approvals

### Chat
- `POST /api/v1/chat/message` - Send chat message (ChatService with CapEx agents)
- `POST /api/v1/chat/message/stream` - Stream chat response
- `GET /api/v1/chat/tools` - List accessible tools
- `POST /api/v1/chat/tools/{tool_name}` - Execute a tool

### Health
- `GET /api/v1/health` - Health check
- `GET /health` - Legacy health endpoint

## Differences from Main Repository

1. **Agent-Based Chat**: ChatService with CapExPlaybookAgent (queries business data, not vector search)
2. **No KnowledgeIQ**: Document ingestion and RAG retrieval removed
3. **No Workflow Engine**: Complex Temporal workflows removed (approvals use simple state machine)
4. **Minimal Dependencies**: No Pinecone, LangChain, PDF parsing libraries
5. **Separate Repository**: Completely isolated from main codebase for client delivery

## Testing

```bash
# Test authentication
curl -X POST http://localhost:8000/api/v1/auth/token \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "password": "Test@123"}'

# Test chat
curl -X POST http://localhost:8000/api/v1/chat/message \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"message": "What is a CapEx proposal?"}'

# Test CapEx list
curl -X GET http://localhost:8000/api/v1/playbooks/capex/proposals \
  -H "Authorization: Bearer <token>"
```

## Support

For issues or questions specific to the GMR deployment, contact:
- Email: support@synteraiq.com
- Documentation: https://docs.synteraiq.com

