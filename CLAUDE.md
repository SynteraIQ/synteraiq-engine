# Claude Configuration for SynteraIQ Engine

## 🚨 CRITICAL RULES - DO NOT VIOLATE

### 1. Layered Architecture
```
Router (api_gateway/routers/) → Service (core_platform/services/) → Repository (data_layer/) → Entity (entities/)
```
- **Routers**: HTTP only, NO business logic, NO direct DB access
- **Services**: ALL business logic, orchestrates repositories
- **Repositories**: Database operations ONLY
- **Entities**: SQLAlchemy models, NO business logic

### 2. Project Structure
```
synteraiq-engine/
├── api_gateway/routers/   # HTTP routing (organized by domain)
│   ├── core/             # Auth, accounts, workspaces
│   └── finance/          # Finance routes
│       ├── aop/          # Annual Operating Plan
│       └── capex/        # Capital Expenditure
├── core_platform/         # Core infrastructure
│   ├── entities/         # ORM models
│   ├── services/         # Business logic
│   └── data_layer/       # Repositories
├── assistants/finance/    # AI assistants
├── flow/                 # Workflow engine
│   ├── core/            # Engine infrastructure
│   ├── flows/finance/   # Business workflows
│   └── workflow_service.py
└── postman_collections/  # API testing
```

### 3. Authentication & Testing

**Test Account (NEVER CHANGE):**
- Email: `test@example.com`
- Password: `Test@123`
- Account: Example Corporation
- Slug: `example-corp` (use for lookups, NOT hardcoded IDs)

**Key Dependencies:**
```python
from core_platform.services.account_service import AccountService  # NOT auth/core
from core_platform.entities.core import Account
from core_platform.data_layer import AccountRepository
```

### 4. Database Patterns

**ALWAYS use async:**
```python
async def get_account(self, account_id: UUID):
    stmt = select(Account).where(Account.id == account_id)
    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()
```

### 5. File Management

**NEVER create:**
- Test files in root (use tests/ folder)
- Duplicate services
- Server start scripts (use `task dev`)
- Files with similar names (e.g., approval_enhanced.py when approval.py exists)

**ALWAYS clean up:**
- Test files after use
- Unused imports
- Commented code

### 6. Common Commands
```bash
task dev           # Start development server
task setup         # Initial setup
task reset         # Reset database
task down          # Stop services
```

### 7. Database Management (MVP Phase)

**IMPORTANT for MVP:**
- `task setup:fresh` ALWAYS drops and recreates all tables
- Uses `scripts/db/create_mvp_tables.sql` directly 
- Creates 25+ tables including: accounts, users, workspaces, workflows, finance (AOP/CapEx)
- **NO MIGRATIONS** - Fresh installation only
- All entities use versioning (each change = new record)
- Critical entities (CapexProposal, AOPProject) have version tracking built-in

## 🔒 FROZEN FILES - DO NOT MODIFY

### /api_gateway/routers/core/auth_router.py
**Lines 302-498**: test-token endpoints
- Critical for frontend integration
- STOP and ask before ANY changes
- Works with test@example.com / Test@123

## Quick Reference

### Import Patterns
```python
# ✅ CORRECT
from core_platform.services.account_service import AccountService
from flow.flows.finance.capex.proposal_workflow import get_capex_proposal_workflow

# ❌ WRONG
from auth.core.services import something  # Old location
from flow.core.capex_workflows import something  # Business logic in core
```

### Response Models
```python
class WorkspaceResponse(BaseModel):
    id: UUID
    name: str
    created_at: str  # String for datetime in API responses
    
    @classmethod
    def from_entity(cls, workspace: Workspace):
        return cls(
            id=workspace.id,
            name=workspace.name,
            created_at=workspace.created_at.isoformat()
        )
```

### Error Handling
- Routers: Return HTTPException
- Services: Raise business exceptions
- Repositories: Let SQLAlchemy exceptions bubble up

## Development Workflow

1. **Before code changes:** Understand existing patterns
2. **During development:** Follow layered architecture
3. **After changes:** Run linting and tests
4. **Server issues:** Always kill existing servers before starting new ones

```bash
pkill -f "uvicorn" 2>/dev/null
lsof -ti:8000 | xargs kill -9 2>/dev/null
task dev
```

## Testing Strategy

**Use Postman Collections** (not Python scripts):
- Create comprehensive collections
- Export to postman_collections/
- Include environment variables
- Test with Newman CLI in CI/CD

## Important Reminders

1. ALWAYS follow layered architecture
2. NEVER mix business logic with HTTP
3. ALWAYS use async/await for DB operations
4. NEVER hardcode IDs or credentials
5. ALWAYS use task commands for operations
6. NEVER modify frozen files without permission
7. ALWAYS clean up test files
8. NEVER create duplicate/similar files