# GMR Repository Setup Guide

## Creating the GMR Repository

This guide explains how to create a separate private repository for GMR with only CapEx functionality.

## Option 1: Automated Export Script

We've provided an automated export script that curates all necessary files:

```bash
# Run the export script
./scripts/export_gmr_repo.sh

# This creates a gmr-export/ directory with:
# - Core platform (entities, repositories, services)
# - API Gateway (routers, dependencies, middleware)
# - AI Platform (agents, LLM gateway)
# - Essential migrations only
# - Configuration files
```

## Option 2: Manual Repository Creation

### Step 1: Create New Private Repository

1. Create a new private repository (e.g., `gmr-synteraiq-engine`)
2. Clone it locally:
   ```bash
   git clone <gmr-repo-url> gmr-synteraiq-engine
   cd gmr-synteraiq-engine
   ```

### Step 2: Copy Essential Files

Use the export script or manually copy these directories:

#### Core Platform
```
core_platform/
├── entities/
│   ├── core/          # Users, Accounts, Workspaces, Departments
│   ├── rbac/          # Roles, Permissions, Memberships
│   ├── finance/       # CapEx entities only
│   ├── audit/         # Audit logs
│   └── mixins/        # Base mixins
├── repositories/
│   ├── core/
│   └── finance/       # CapEx repositories only
├── services/
│   ├── core/
│   ├── finance/       # CapEx services only
│   ├── chat/          # ChatService, ChatSessionService
│   └── auth/
├── db/                # Database session/engine
├── utils/
├── exceptions/
└── config.py
```

#### API Gateway
```
api_gateway/
├── routers/
│   ├── core/          # Auth, users, accounts, workspaces
│   ├── finance/       # CapEx routers only
│   ├── chat.py        # Existing chat router
│   └── health.py
├── dependencies/
├── middleware/
├── mappers/
├── validators/
├── contracts/
└── main.py            # Slimmed to core + CapEx + chat
```

#### AI Platform
```
ai_platform/
├── agents/
│   ├── playbooks/
│   │   └── capex.py   # CapExPlaybookAgent
│   ├── tools/         # ToolRegistry and CapEx tools
│   └── ...
└── llm_gateway/       # LLM client
```

#### Migrations
```
alembic/
├── versions/
│   ├── 96f459647a52_001_core_entities.py
│   ├── 0ccc54c6c4cf_002_rbac_and_memberships.py
│   ├── 35e8e8e2afd0_003_workflow_entities.py
│   ├── f3bf3d6db79a_004_finance_entities.py
│   ├── 88247f6dfc40_005_performance_indexes.py
│   ├── fee16c338fec_006_seed_data.py
│   ├── f18ba5bdc6d1_add_playbooks_table.py
│   └── d2e5f8a9b3c4_add_playbook_id_to_existing_entities.py
│   └── [other CapEx-related migrations]
├── env.py
└── alembic.ini
```

### Step 3: Add Configuration Files

Create these files in the repository root:

- `requirements.txt` (use `requirements_gmr.txt` from main repo)
- `README.md` (use `README_GMR.md`)
- `.env.example` (see template below)
- `.gitignore`
- `alembic.ini` (copy from main repo)

### Step 4: Initialize Git Repository

```bash
# In the new repository directory
git init
git add .
git commit -m "Initial GMR CapEx-only repository"

# Add remote
git remote add origin <gmr-repo-url>
git push -u origin main
```

## Environment Configuration

Create a `.env.example` file:

```bash
# Database
DATABASE_URL=postgresql://user:pass@localhost:5432/synteraiq_engine

# OpenAI (Required for chat)
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini

# API Configuration
API_V1_STR=/api/v1
ENABLE_CORS=true
CORS_ORIGINS=http://localhost:3000,http://localhost:3001

# Logging
LOG_LEVEL=INFO
```

## Verification Checklist

Before sharing with GMR, verify:

- ✅ All core entities included (users, accounts, workspaces, departments)
- ✅ RBAC entities included (roles, permissions, memberships)
- ✅ CapEx entities included (proposals, AOP, budgets, approvals)
- ✅ ChatService included with agents
- ✅ ToolRegistry with CapEx tools included
- ✅ Essential migrations included (001-006, playbooks)
- ✅ No KnowledgeIQ/vector/RAG dependencies
- ✅ No workflow engine dependencies
- ✅ Requirements file pruned (no langchain, pinecone, etc.)
- ✅ API Gateway slimmed (only core + CapEx + chat routers)
- ✅ Documentation updated

## Testing After Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Set up environment
cp .env.example .env
# Edit .env with your values

# Run migrations
alembic upgrade head

# Start API
uvicorn api_gateway.main:app --host 0.0.0.0 --port 8000

# Test endpoints
curl http://localhost:8000/api/v1/health
curl -X POST http://localhost:8000/api/v1/auth/token -H "Content-Type: application/json" -d '{"email": "test@example.com", "password": "Test@123"}'
```

## Repository Maintenance

### Updating from Main Repository

Since this is a separate repository, updates need to be manually curated:

1. Review changes in main repository
2. Identify CapEx-related changes
3. Cherry-pick or manually apply changes
4. Test thoroughly
5. Commit and push

### Excluded Components

These components are NOT included in the GMR repository:

- KnowledgeIQ services (`core_platform/services/iq_framework/`)
- Vector services (`core_platform/services/vector/`)
- Knowledge routers (`api_gateway/routers/knowledge/`)
- Workflow routers (`api_gateway/routers/workflow/`)
- Connect IQ routers (`api_gateway/routers/connect/`)
- PDF parsing/chunking components
- Temporal workflow engine

## Support

For questions about the GMR repository setup:
- Review `README_GMR.md` for usage instructions
- Review `GMR_DEPLOYMENT.md` for deployment details
- Contact: support@synteraiq.com


