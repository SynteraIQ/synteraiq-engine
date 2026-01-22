# GMR CapEx-only Deployment Guide

## Overview

This repository contains a minimal SynteraIQ Engine deployment for GMR with CapEx management and agent-based chat functionality (ChatService with CapExPlaybookAgent).

## Key Changes from Main Branch

### Removed Modules

1. **KnowledgeIQ / RAG**:
   - `core_platform/services/iq_framework/`
   - `core_platform/services/vector/`
   - `api_gateway/routers/knowledge/`
   - All PDF parsing, chunking, embeddings
   - Pinecone vector database integration

2. **Workflow Engine**:
   - `api_gateway/routers/workflow/` (removed from main.py)
   - Complex Temporal workflow orchestration

3. **Connect IQ**:
   - `api_gateway/routers/connect/` (removed from main.py)
   - Microsoft 365 integration

### Chat Service

- **File**: `api_gateway/routers/chat.py`
- **Implementation**: ChatService with PlaybookAgentRegistry and CapExPlaybookAgent
- **Features**:
  - Agent-based chat with CapEx domain knowledge
  - Tool integration (query proposals, budgets, AOP projects)
  - Conversation persistence (ChatSessionService)
  - No RAG/vector search dependencies (queries business data directly)

### Required Migrations

The following migrations are essential for GMR deployment:

1. **96f459647a52** - Core entities (users, accounts, workspaces, departments)
2. **0ccc54c6c4cf** - RBAC (roles, permissions, memberships)
3. **35e8e8e2afd0** - Workflow entities (base for approvals)
4. **f3bf3d6db79a** - Finance/CapEx entities
5. **88247f6dfc40** - Performance indexes
6. **fee16c338fec** - Seed data (test account/user)
7. **f18ba5bdc6d1** - Playbooks table
8. **d2e5f8a9b3c4** - Playbook integration with entities

**Note**: Migrations `007_knowledgeiq_entities` and `008_chat_session_management` reference entities that don't exist in this branch. These will be skipped automatically if entities are not imported.

## Dependencies

See `requirements_gmr.txt` for minimal dependencies:

- **Core**: FastAPI, SQLAlchemy, Alembic, Pydantic
- **Database**: asyncpg, psycopg2-binary
- **Auth**: PyJWT, python-jose, passlib, bcrypt
- **Chat**: openai
- **File I/O**: openpyxl, pandas (for AOP Excel uploads)

**Removed**:
- langchain, langchain-* (RAG)
- pinecone-client (vector search)
- PyMuPDF, PyPDF2 (PDF parsing)

## Configuration

### Environment Variables

```bash
# Required
DATABASE_URL=postgresql://user:pass@localhost:5432/synteraiq_engine
OPENAI_API_KEY=sk-...

# Optional
OPENAI_MODEL=gpt-4o-mini  # Default: gpt-4o-mini
API_V1_STR=/api/v1
ENABLE_CORS=true
CORS_ORIGINS=http://localhost:3000
LOG_LEVEL=INFO
```

### API Router Configuration

`api_gateway/main.py` includes only:
- Core routers (auth, users, accounts, workspaces, departments, RBAC)
- CapEx routers (proposals, AOP, approvals, attachments, budgets)
- Simple chat router (`chat_gmr.py`)
- Health router

## Deployment Steps

1. **Install dependencies**:
   ```bash
   pip install -r requirements_gmr.txt
   ```

2. **Set environment variables**:
   ```bash
   export DATABASE_URL=postgresql://...
   export OPENAI_API_KEY=sk-...
   ```

3. **Run migrations**:
   ```bash
   alembic upgrade head
   ```
   (KnowledgeIQ migrations will be skipped automatically)

4. **Start API**:
   ```bash
   uvicorn api_gateway.main:app --host 0.0.0.0 --port 8000
   ```

## Testing

```bash
# Health check
curl http://localhost:8000/api/v1/health

# Authenticate
curl -X POST http://localhost:8000/api/v1/auth/token \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "password": "Test@123"}'

# Test chat
curl -X POST http://localhost:8000/api/v1/chat/message \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"message": "Explain CapEx proposals"}'

# Test CapEx API
curl -X GET http://localhost:8000/api/v1/playbooks/capex/proposals \
  -H "Authorization: Bearer <token>"
```

## API Endpoints

### Core
- `POST /api/v1/auth/token` - Authentication
- `GET /api/v1/core/users` - List users
- `GET /api/v1/core/accounts` - List accounts

### CapEx
- `GET /api/v1/playbooks/{slug}/proposals` - List proposals
- `POST /api/v1/playbooks/{slug}/proposals` - Create proposal
- `GET /api/v1/playbooks/{slug}/aop` - List AOP projects
- `GET /api/v1/playbooks/{slug}/approvals` - List approvals
- `GET /api/v1/playbooks/{slug}/budget` - Budget information

### Chat
- `POST /api/v1/chat/message` - Send chat message
- `POST /api/v1/chat/message/stream` - Stream chat response
- `GET /api/v1/chat/health` - Chat service health

## Troubleshooting

### KnowledgeIQ Migration Errors

If you see errors related to `007_knowledgeiq_entities` or `008_chat_session_management`:

These migrations reference entities that don't exist in this branch. They will be skipped automatically if the entities are not imported. If you need to skip them explicitly:

```bash
# Skip specific migrations
alembic upgrade 006  # Stop before KnowledgeIQ migrations
# Or manually mark them as skipped in alembic_version table
```

### Missing OpenAI Key

If chat endpoints return 503 errors:
- Verify `OPENAI_API_KEY` environment variable is set
- Check that the `openai` package is installed

### Database Connection Issues

- Verify PostgreSQL is running
- Check `DATABASE_URL` format: `postgresql://user:pass@host:port/dbname`
- Ensure database exists: `createdb synteraiq_engine`

## Support

For GMR-specific issues:
- Check `README_GMR.md` for detailed setup
- Review migration files in `alembic/versions/`
- Contact: support@synteraiq.com

