#!/bin/bash
# Export GMR CapEx-only repository
# This script creates a curated export of files needed for GMR deployment

set -e

# Configuration
SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Export to parent directory (same level as synteraiq-engine)
EXPORT_DIR="$(dirname "${SOURCE_DIR}")/gmr-export"
DATE=$(date +%Y%m%d_%H%M%S)

echo "🚀 Starting GMR repository export..."
echo "Source: ${SOURCE_DIR}"
echo "Export: ${EXPORT_DIR}"
echo ""
echo "ℹ️  Export will be created at the same level as synteraiq-engine directory"

# Create export directory
mkdir -p "${EXPORT_DIR}"

# Copy essential directories
echo "📁 Copying core platform..."
mkdir -p "${EXPORT_DIR}/core_platform"

# Core entities
cp -r "${SOURCE_DIR}/core_platform/entities/core" "${EXPORT_DIR}/core_platform/entities/"
cp -r "${SOURCE_DIR}/core_platform/entities/finance" "${EXPORT_DIR}/core_platform/entities/"
cp -r "${SOURCE_DIR}/core_platform/entities/audit" "${EXPORT_DIR}/core_platform/entities/"
cp -r "${SOURCE_DIR}/core_platform/entities/mixins" "${EXPORT_DIR}/core_platform/entities/"
cp -r "${SOURCE_DIR}/core_platform/entities/chat" "${EXPORT_DIR}/core_platform/entities/" 2>/dev/null || true
cp -r "${SOURCE_DIR}/core_platform/entities/playbook" "${EXPORT_DIR}/core_platform/entities/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/entities/__init__.py" "${EXPORT_DIR}/core_platform/entities/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/entities/base.py" "${EXPORT_DIR}/core_platform/entities/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/entities/enums.py" "${EXPORT_DIR}/core_platform/entities/" 2>/dev/null || true

# Core repositories
echo "📦 Copying repositories..."
mkdir -p "${EXPORT_DIR}/core_platform/repositories"
cp -r "${SOURCE_DIR}/core_platform/repositories/core" "${EXPORT_DIR}/core_platform/repositories/"
cp -r "${SOURCE_DIR}/core_platform/repositories/finance" "${EXPORT_DIR}/core_platform/repositories/"
cp -r "${SOURCE_DIR}/core_platform/repositories/chat" "${EXPORT_DIR}/core_platform/repositories/" 2>/dev/null || true
cp -r "${SOURCE_DIR}/core_platform/repositories/playbook" "${EXPORT_DIR}/core_platform/repositories/" 2>/dev/null || true
cp -r "${SOURCE_DIR}/core_platform/repositories/audit" "${EXPORT_DIR}/core_platform/repositories/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/repositories/__init__.py" "${EXPORT_DIR}/core_platform/repositories/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/repositories/base_repository.py" "${EXPORT_DIR}/core_platform/repositories/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/repositories/cache_mixin.py" "${EXPORT_DIR}/core_platform/repositories/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/repositories/cached_repository.py" "${EXPORT_DIR}/core_platform/repositories/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/repositories/playbook_repository.py" "${EXPORT_DIR}/core_platform/repositories/" 2>/dev/null || true

# Core services
echo "🔧 Copying services..."
mkdir -p "${EXPORT_DIR}/core_platform/services"
cp -r "${SOURCE_DIR}/core_platform/services/core" "${EXPORT_DIR}/core_platform/services/"
cp -r "${SOURCE_DIR}/core_platform/services/finance" "${EXPORT_DIR}/core_platform/services/"
cp -r "${SOURCE_DIR}/core_platform/services/chat" "${EXPORT_DIR}/core_platform/services/"
cp -r "${SOURCE_DIR}/core_platform/services/audit" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true
cp -r "${SOURCE_DIR}/core_platform/services/playbook" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true
cp -r "${SOURCE_DIR}/core_platform/services/mixins" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true

# Auth services (single files, not directory)
cp "${SOURCE_DIR}/core_platform/services/auth_service.py" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/services/token_service.py" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/services/otp_service.py" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/services/magic_link_service.py" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true

# Base services and interfaces
cp "${SOURCE_DIR}/core_platform/services/base_service.py" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/services/base_authorized_service.py" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/services/chat_service.py" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/services/__init__.py" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/services/error_codes.py" "${EXPORT_DIR}/core_platform/services/" 2>/dev/null || true

# Services interfaces
mkdir -p "${EXPORT_DIR}/core_platform/services/interfaces"
cp "${SOURCE_DIR}/core_platform/services/interfaces/"*.py "${EXPORT_DIR}/core_platform/services/interfaces/" 2>/dev/null || true

# Database
echo "💾 Copying database config..."
mkdir -p "${EXPORT_DIR}/core_platform/db"
cp -r "${SOURCE_DIR}/core_platform/db"/* "${EXPORT_DIR}/core_platform/db/" 2>/dev/null || true

# Config and auth
cp "${SOURCE_DIR}/core_platform/config.py" "${EXPORT_DIR}/core_platform/" 2>/dev/null || true
cp "${SOURCE_DIR}/core_platform/constants.py" "${EXPORT_DIR}/core_platform/" 2>/dev/null || true
mkdir -p "${EXPORT_DIR}/core_platform/configuration"
cp -r "${SOURCE_DIR}/core_platform/configuration"/* "${EXPORT_DIR}/core_platform/configuration/" 2>/dev/null || true

# Auth dependencies (if directory exists)
if [ -d "${SOURCE_DIR}/core_platform/auth" ]; then
    cp -r "${SOURCE_DIR}/core_platform/auth" "${EXPORT_DIR}/core_platform/" 2>/dev/null || true
fi

# Utils
echo "🛠️  Copying utilities..."
mkdir -p "${EXPORT_DIR}/core_platform/utils"
cp -r "${SOURCE_DIR}/core_platform/utils"/* "${EXPORT_DIR}/core_platform/utils/" 2>/dev/null || true

# Exceptions
mkdir -p "${EXPORT_DIR}/core_platform/exceptions"
cp -r "${SOURCE_DIR}/core_platform/exceptions"/* "${EXPORT_DIR}/core_platform/exceptions/" 2>/dev/null || true

# API Gateway
echo "🌐 Copying API gateway..."
mkdir -p "${EXPORT_DIR}/api_gateway"
cp -r "${SOURCE_DIR}/api_gateway/routers/core" "${EXPORT_DIR}/api_gateway/routers/"
cp -r "${SOURCE_DIR}/api_gateway/routers/finance" "${EXPORT_DIR}/api_gateway/routers/"
cp "${SOURCE_DIR}/api_gateway/routers/chat.py" "${EXPORT_DIR}/api_gateway/routers/"
cp "${SOURCE_DIR}/api_gateway/routers/health.py" "${EXPORT_DIR}/api_gateway/routers/"

cp -r "${SOURCE_DIR}/api_gateway/dependencies" "${EXPORT_DIR}/api_gateway/"
cp -r "${SOURCE_DIR}/api_gateway/middleware" "${EXPORT_DIR}/api_gateway/"
cp -r "${SOURCE_DIR}/api_gateway/mappers" "${EXPORT_DIR}/api_gateway/"
cp -r "${SOURCE_DIR}/api_gateway/validators" "${EXPORT_DIR}/api_gateway/"
cp -r "${SOURCE_DIR}/api_gateway/utils" "${EXPORT_DIR}/api_gateway/"
cp -r "${SOURCE_DIR}/api_gateway/contracts" "${EXPORT_DIR}/api_gateway/"
cp "${SOURCE_DIR}/api_gateway/main.py" "${EXPORT_DIR}/api_gateway/"
cp "${SOURCE_DIR}/api_gateway/constants.py" "${EXPORT_DIR}/api_gateway/" 2>/dev/null || true
cp "${SOURCE_DIR}/api_gateway/__init__.py" "${EXPORT_DIR}/api_gateway/" 2>/dev/null || true

# AI Platform (agents)
echo "🤖 Copying AI platform (agents)..."
mkdir -p "${EXPORT_DIR}/ai_platform"
cp -r "${SOURCE_DIR}/ai_platform/agents" "${EXPORT_DIR}/ai_platform/"
cp -r "${SOURCE_DIR}/ai_platform/llm_gateway" "${EXPORT_DIR}/ai_platform/" 2>/dev/null || true

# Alembic (essential migrations only)
echo "🗄️  Copying Alembic migrations..."
mkdir -p "${EXPORT_DIR}/alembic"
cp "${SOURCE_DIR}/alembic/env.py" "${EXPORT_DIR}/alembic/"
cp "${SOURCE_DIR}/alembic/alembic.ini" "${EXPORT_DIR}/alembic/"
cp "${SOURCE_DIR}/alembic/script.py.mako" "${EXPORT_DIR}/alembic/" 2>/dev/null || true

mkdir -p "${EXPORT_DIR}/alembic/versions"
# Copy essential migrations
ESSENTIAL_MIGRATIONS=(
    "96f459647a52_001_core_entities.py"
    "0ccc54c6c4cf_002_rbac_and_memberships.py"
    "35e8e8e2afd0_003_workflow_entities.py"
    "f3bf3d6db79a_004_finance_entities.py"
    "88247f6dfc40_005_performance_indexes.py"
    "fee16c338fec_006_seed_data.py"
    "f18ba5bdc6d1_add_playbooks_table.py"
    "d2e5f8a9b3c4_add_playbook_id_to_existing_entities.py"
)

for migration in "${ESSENTIAL_MIGRATIONS[@]}"; do
    if [ -f "${SOURCE_DIR}/alembic/versions/${migration}" ]; then
        cp "${SOURCE_DIR}/alembic/versions/${migration}" "${EXPORT_DIR}/alembic/versions/"
        echo "  ✓ ${migration}"
    fi
done

# Copy any other required migrations (approval, budget, etc.)
echo "  📋 Copying additional CapEx-related migrations..."
find "${SOURCE_DIR}/alembic/versions" -type f -name "*approval*" -o -name "*budget*" -o -name "*capex*" -o -name "*aop*" -o -name "*playbook*" -o -name "*cross_util*" | while read -r migration; do
    if [ -f "$migration" ]; then
        filename=$(basename "$migration")
        # Skip if already copied
        if [ ! -f "${EXPORT_DIR}/alembic/versions/${filename}" ]; then
            cp "$migration" "${EXPORT_DIR}/alembic/versions/"
            echo "  ✓ ${filename}"
        fi
    fi
done

# Configuration files
echo "📝 Copying configuration files..."
cp "${SOURCE_DIR}/requirements_gmr.txt" "${EXPORT_DIR}/requirements.txt"
cp "${SOURCE_DIR}/README_GMR.md" "${EXPORT_DIR}/README.md"
cp "${SOURCE_DIR}/GMR_DEPLOYMENT.md" "${EXPORT_DIR}/"
cp "${SOURCE_DIR}/.gitignore" "${EXPORT_DIR}/" 2>/dev/null || true
cp "${SOURCE_DIR}/alembic.ini" "${EXPORT_DIR}/" 2>/dev/null || true

# Create .env.example
cat > "${EXPORT_DIR}/.env.example" << 'EOF'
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
EOF

# Create export summary
cat > "${EXPORT_DIR}/EXPORT_SUMMARY.md" << EOF
# GMR CapEx-only Repository Export

**Export Date**: ${DATE}
**Source Branch**: gmr-capex-only

## Included Components

### Core Platform
- ✅ Core entities (users, accounts, workspaces, departments)
- ✅ RBAC entities (roles, permissions, memberships)
- ✅ Finance/CapEx entities (proposals, AOP, budgets)
- ✅ Audit logging

### Services
- ✅ Core services (auth, users, accounts, workspaces)
- ✅ Finance/CapEx services (proposals, AOP, budgets, approvals)
- ✅ Chat service (ChatService with agents/playbooks)
- ✅ Audit service

### API Gateway
- ✅ Core routers (auth, users, accounts, workspaces)
- ✅ CapEx routers (proposals, AOP, approvals, budgets)
- ✅ Chat router (existing implementation)
- ✅ Health router

### AI Platform
- ✅ Agents (CapExPlaybookAgent, ToolRegistry)
- ✅ LLM Gateway (OpenAI client)

### Migrations
- ✅ Essential migrations (001-006, playbooks)

## Excluded Components

- ❌ KnowledgeIQ / RAG services
- ❌ Vector search (Pinecone)
- ❌ PDF parsing/chunking
- ❌ Complex workflow engine
- ❌ Connect IQ (Microsoft 365)

## Next Steps

1. Initialize new git repository:
   \`\`\`bash
   cd ${EXPORT_DIR}
   git init
   git add .
   git commit -m "Initial GMR CapEx-only export"
   \`\`\`

2. Set up environment:
   \`\`\`bash
   cp .env.example .env
   # Edit .env with your values
   \`\`\`

3. Install dependencies:
   \`\`\`bash
   pip install -r requirements.txt
   \`\`\`

4. Run migrations:
   \`\`\`bash
   alembic upgrade head
   \`\`\`

5. Start API:
   \`\`\`bash
   uvicorn api_gateway.main:app --host 0.0.0.0 --port 8000
   \`\`\`
EOF

echo ""
echo "✅ Export complete!"
echo "📁 Export directory: ${EXPORT_DIR}"
echo ""
echo "📋 Summary:"
echo "  - Core platform: ✅"
echo "  - API Gateway: ✅"
echo "  - AI Platform: ✅"
echo "  - Migrations: ✅"
echo "  - Configuration: ✅"
echo ""
echo "📖 See ${EXPORT_DIR}/EXPORT_SUMMARY.md for details"
echo ""
echo "🚀 Next steps:"
echo "  1. Review ${EXPORT_DIR}"
echo "  2. Initialize git repository"
echo "  3. Push to private GMR repository"

