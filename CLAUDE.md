# Claude Configuration for SynteraIQ Engine

## 🚨 CRITICAL RULES

### 1. Complete Data Flow Architecture (STRICT - NO EXCEPTIONS)

#### Full Request/Response Flow:
```
UI (synteraiq-ui/) 
  ↓ HTTP Request
Types (UI TypeScript types)
  ↓ 
Router (api_gateway/routers/) 
  ↓ Validates against
Contract (api_gateway/contracts/) 
  ↓ Calls
Service (core_platform/services/) 
  ↓ Uses
Repository (core_platform/repositories/) 
  ↓ Queries
Entity (core_platform/entities/)
  ↓ Returns to Service
Service (processes & enriches data)
  ↓ Returns to Router
Mapper (api_gateway/mappers/)
  ↓ Transforms to
Contract (response model)
  ↓ JSON Response
UI Types
  ↓ Renders in
UI Components
```

#### Layer Responsibilities:

**UI Types** (`synteraiq-ui/apps/admin/src/types/`)
- TypeScript interfaces matching API contracts
- Type safety for frontend components
- Auto-generated from backend contracts where possible

**Routers** (`api_gateway/routers/`)
- HTTP endpoint definitions
- Request/response handling
- Authentication/authorization checks via decorators
- Input validation via contracts
- NO business logic, NO direct DB access
- Calls service methods only
- Uses mappers to transform service results to response contracts

**Contracts** (`api_gateway/contracts/`)
- Pydantic models for request/response validation
- API documentation (OpenAPI)
- Field validation rules
- Single source of truth for API interface

**Services** (`core_platform/services/`)
- ALL business logic and orchestration
- Transaction management
- Cross-repository operations
- Data enrichment and aggregation
- Complex calculations
- Workflow coordination
- Returns complete data (no "enriched" naming)

**Mappers** (`api_gateway/mappers/`)
- Transform entities/service results to response contracts
- Handle computed properties
- Format data for API responses
- NO business logic, only transformation

**Repositories** (`core_platform/repositories/`)
- Database operations ONLY
- Extends BaseRepository
- Query construction
- Basic CRUD operations
- NO business logic

**Entities** (`core_platform/entities/`)
- SQLAlchemy ORM models
- Database schema definition
- Relationships
- Basic validations
- Computed properties (via @property)

### 2. Layered Architecture Rules

**🚨 STRICT COMMUNICATION RULES:**
- Router → Service: ALWAYS (never skip to repository/entity)
- Service → Repository: ALWAYS (never direct DB queries)
- Service → Service: ALLOWED (for complex operations)
- Repository → Entity: Direct access
- Router MUST use Response Models (Pydantic) for API contracts
- Service returns complete data, Mapper converts to Response Models

**✅ ARCHITECTURE COMPLIANCE - A+ GRADE ACHIEVED:**
- All repositories made private in services (`self._repo`)
- No direct DB operations in routers
- Complete service abstraction layer
- Zero architectural violations detected

**🚨 AUTOMATED ENFORCEMENT:**
Architecture compliance is **automatically enforced** via `task dev`. Critical violations will **prevent development server from starting**:

1. **Direct DB Operations in Routers** - `await session.commit()`, direct queries
2. **Repository Imports in Routers** - No repository imports allowed
3. **Service Internal Access** - No `service.repo.method()` calls
4. **Public Repository Exposure** - All repos must be private (`self._repo`)
5. **Type Errors** - Missing return types, unsafe operations
6. **ServiceResult Pattern Violations** - Must return ServiceResult objects
7. **Invalid Router Parameters** - No Starlette Response objects

### 3. Naming Conventions & Service Patterns

**Service Methods:**
```python
# ✅ CORRECT - Clean, simple names that return complete data
async def get_proposal(proposal_id: UUID) -> ServiceResult[Dict[str, Any]]:
    """Get complete proposal data with all relationships"""
    
async def list_proposals(workspace_id: UUID) -> ServiceResult[Dict[str, Any]]:
    """List proposals with complete data"""
    
# ❌ WRONG - Avoid "enriched", "enhanced", "detailed" suffixes
async def get_proposal_enriched(...)  # NO!
```

**Service Encapsulation (CRITICAL):**
```python
# ✅ CORRECT - Private repositories
class CapExProposalService:
    def __init__(self, session):
        self._proposal_repo = ProposalRepository(session)  # PRIVATE - GOOD!
        self._workflow_repo = WorkflowRepository(session)   # PRIVATE - GOOD!
    
    async def get_proposal(self, proposal_id):
        return await self._proposal_repo.get_by_id(proposal_id)

# ❌ WRONG - Public repositories (BLOCKS DEVELOPMENT!)
class CapExProposalService:
    def __init__(self, session):
        self.proposal_repo = ProposalRepository(session)  # PUBLIC - BAD!
```

**Router Pattern (Clean, No DB Access):**
```python
@router.get("/proposals", response_model=ProposalListResponse)
async def list_proposals(
    filters: ProposalFilters = Depends(),  # Pydantic model for query params
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> ProposalListResponse:  # Return Pydantic contract, not dict
    
    # 1. Check permissions
    rbac_service = RbacService(session, current_user.id)
    has_permission = await rbac_service.check_permission("proposal.read")
    
    # 2. Call service for complete data
    service = CapExProposalService(session)
    result = await service.list_proposals(workspace_id=current_user.workspace_id)
    
    # 3. Use mapper to transform to response
    items = []
    for proposal_data in result.data['proposals']:
        items.append(CapExProposalMapper.to_list_item_response(proposal_data))
    
    # 4. Return response contract
    return ProposalListResponse(
        items=items,
        total=result.data['total_count'],
        metadata=result.data.get('metadata', {})
    )
```

**🚨 ROUTER PARAMETER RULES:**
```python
# ❌ FORBIDDEN - Never use Starlette Response in parameters
async def get_proposal(
    response: Optional[Response] = None,  # WRONG! FastAPI can't serialize
    ...
)

# ✅ CORRECT - Use Pydantic models or basic types only
async def get_proposal(
    proposal_id: UUID,  # Basic type
    filters: ProposalFilters = Depends(),  # Pydantic model
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> ProposalResponse:  # Return Pydantic contract
```

### 4. Project Structure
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
│   └── repositories/     # Data access layer
├── assistants/finance/    # AI assistants
├── flow/                 # Workflow engine
│   ├── core/            # Engine infrastructure
│   ├── flows/finance/   # Business workflows
│   └── workflow_service.py
└── postman_collections/  # API testing
```

### 5. Authentication & Testing

**Test Account (NEVER CHANGE):**
- Email: `test@example.com`
- Password: `Test@123`
- Account: Example Corporation
- Slug: `example-corp` (use for lookups, NOT hardcoded IDs)

### 6. Consistent Data Transformation Pattern (GET, LIST, SEARCH)

**CRITICAL: All GET, LIST, and SEARCH endpoints MUST use the same transformation**

This pattern ensures that whether users fetch a single item, list items, or search items, they always get the same enriched data with all fields.

#### 1. Router Helper Functions (REQUIRED for each domain):

```python
# In each router file, create domain-specific helpers
def transform_project_entity_to_response(entity: Any) -> Dict[str, Any]:
    """Transform single entity - used by GET endpoints"""
    if entity is None:
        return None
    return AOPMapper.to_project_response(entity)  # Or appropriate mapper method

def transform_project_entities_to_response(entities: List[Any]) -> List[Dict[str, Any]]:
    """Transform multiple entities - used by LIST and SEARCH endpoints"""
    return [transform_project_entity_to_response(e) for e in entities if e]
```

#### 2. Service Layer Pattern:

```python
# Search services MUST return entities (not dicts)
class AOPProjectSearchService(BaseSearchService[AOPProject]):
    def transform_result(self, entity: T) -> Any:
        return entity  # Return RAW ENTITY - router handles transformation
```

#### 3. Router Endpoint Pattern:

```python
# GET endpoint
async def get_project(project_id: UUID):
    result = await service.get_project(project_id)
    transformed = transform_project_entity_to_response(result.data)
    return handler.success_response(data=transformed)

# LIST endpoint  
async def list_projects():
    result = await service.list_projects()
    items = transform_project_entities_to_response(result.data.get("items", []))
    return handler.success_response(data=items)

# SEARCH endpoint
async def search_projects():
    result = await search_service.search(request)
    items = transform_project_entities_to_response(result.data.get("items", []))
    return handler.success_response(data=items)
```

#### 4. Mapper Pattern:

```python
class AOPMapper:
    @staticmethod
    def to_project_response(entity: AOPProject) -> Dict[str, Any]:
        """Single source of truth for entity transformation
        Used by GET, LIST, and SEARCH endpoints for consistency"""
        return {
            # ALL fields including enrichments
            "id": entity.id,
            "workspace_id": entity.workspace_id,
            "created_by": entity.created_by,
            "updated_by": entity.updated_by,
            "department_name": entity.department_entity.name if entity.department_entity else None,
            # ... all other fields
        }
```

**Why this pattern:**
- **Consistency**: Users get same data structure from GET, LIST, and SEARCH
- **No missing fields**: All enrichments (department_name, user info, etc.) always included
- **Single source of truth**: One mapper method handles all transformation
- **Easy debugging**: If a field is missing, check ONE place (the mapper)
- **No duplication**: Same transformation logic reused everywhere

**Common mistakes to avoid:**
- DON'T use different mappers for GET vs LIST vs SEARCH
- DON'T transform in service layer - causes serialization errors
- DON'T forget enriched fields (department_name, workspace_id, etc.)
- DON'T return raw service data without transformation

### 7. Database Patterns

**USE TRANSACTION FRAMEWORK:**
```python
from core_platform.utils.transaction import transactional

@transactional()
async def create_entity(session: AsyncSession, data: dict):
    entity = Entity(**data)
    session.add(entity)
    return entity  # Auto-commits on success, auto-rollback on error
```

**ALWAYS use async:**
```python
async def get_account(self, account_id: UUID):
    stmt = select(Account).where(Account.id == account_id)
    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()
```

### 8. Multi-Tenancy Architecture

**CRITICAL Security Model:**
- **Account** = Customer/Company (e.g., GMR, United Airlines) - COMPLETE ISOLATION
- **Workspace** = Logical containers within account (org/department/team) - REQUIRED
- **User** = Belongs to ONE account only (no cross-customer access)

**Entity Base Classes:**
```python
# Standard entities with audit trail (MOST COMMON - use this by default)
class User(BaseEntity, StandardEntityMixin):
    # BaseEntity provides: id, created_at, updated_at, created_by, updated_by
    # StandardEntityMixin adds: account_id, deleted_at
    
# Workspace-specific entities
class WorkspaceProject(BaseEntity, WorkspaceEntityMixin):
    # Total fields: id, timestamps, audit, account_id, workspace_id, deleted_at
    
# Versioned critical entities  
class CapExProposal(BaseEntity, VersionedBusinessEntityMixin):
    # Total fields: id, timestamps, audit, account_id, version fields, deleted_at
```

**🔒 CRITICAL: Tenant Isolation Query Pattern (MUST FOLLOW):**

Every database query MUST include proper tenant filtering:

```python
# ✅ CORRECT - Account-scoped entities (ALWAYS include account_id)
stmt = select(Entity).where(
    Entity.account_id == account_id,  # REQUIRED - First filter
    Entity.some_field == value
)

# ✅ CORRECT - Workspace-scoped entities (include BOTH account_id and workspace_id)
stmt = select(WorkflowDefinition).where(
    WorkflowDefinition.account_id == account_id,      # REQUIRED - Tenant isolation
    WorkflowDefinition.workspace_id == workspace_id,  # REQUIRED - Workspace isolation
    WorkflowDefinition.name == workflow_name,
    WorkflowDefinition.is_active == True
)

# ❌ WRONG - Missing tenant filters (CRITICAL SECURITY ISSUE!)
stmt = select(Entity).where(Entity.name == name)
```

**Query Filter Priority Order:**
1. **account_id** - ALWAYS first (tenant isolation)
2. **workspace_id** - Second for workspace-scoped entities
3. **Other filters** - Business logic filters come after tenant filters

### 9. Repository Patterns (BaseRepository Standards)

**✅ ESTABLISHED PATTERN - USE FOR ALL REPOSITORIES:**

All repositories extend `BaseRepository` which provides standardized pagination and filtering:

```python
# ✅ CORRECT - Repository following BaseRepository pattern
class UserRepository(BaseRepository[User]):
    async def find_by_account_with_pagination(
        self,
        account_id: UUID,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        status: Optional[str] = None,
        workspace_id: Optional[UUID] = None
    ) -> Tuple[List[User], int, int]:
        """Returns (items, total_count, total_pages)"""
        
        # Build custom query for complex relationships
        base_stmt = select(User).join(UserRole, User.id == UserRole.user_id).where(
            UserRole.account_id == account_id
        ).distinct()
        
        # Add filters and execute count and pagination
        # ... (see UserRepository for full implementation)
        
        return users, total, total_pages
```

**Repository Rules:**
1. **ALWAYS extend BaseRepository**: `class MyRepository(BaseRepository[MyEntity])`
2. **Return tuple for pagination**: `(items: List[T], total: int, total_pages: int)`
3. **Account isolation FIRST**: Always filter by account_id for tenant isolation
4. **Use BaseRepository methods when possible**: Avoid duplicating pagination logic

### 10. API Development Standards

**Structured Error Responses:**
```python
# ✅ ALWAYS use field-specific error codes
raise HTTPException(
    status_code=409,
    detail={
        "message": "Email already registered",
        "code": "DUPLICATE_EMAIL",
        "field": "admin_email",
        "suggestions": ["user@company.com", "admin@company.com"]
    }
)
```

**Comprehensive Logging:**
```python
# ✅ Use appropriate log levels
logger.info(f"Signup attempt: {email}")      # Normal operations
logger.warning(f"Duplicate email: {email}")  # Expected errors
logger.error(f"DB error: {e}", exc_info=True)  # Unexpected errors
```

**Typed Response Models:**
```python
# ✅ ALWAYS use Pydantic models
class AccountCreatedResponse(BaseResponse):
    success: bool
    message: str
    account: AccountRead
    next_steps: List[str]
    
# ❌ NEVER return raw dicts
return {"account": account}  # Bad practice
```

### 11. Database Management & Migration

**✅ PROPER DATABASE MIGRATIONS:**
- **Alembic** for all schema changes (industry standard)
- `task db:init` runs migrations automatically
- `task db:migration:new "description"` creates new migrations
- Version controlled schema changes
- Rollback capability with `alembic downgrade`

**Migration Commands:**
```bash
task db:init                    # Run all migrations
task db:migration:new "change"  # Create new migration  
task db:migration:history       # View migration history
task db:migration:current       # Check current version
```

**✅ CONSISTENT AUTO-MIGRATIONS:**
- **Development**: `task dev` runs migrations automatically before starting
- **Production**: FastAPI lifespan + Docker entrypoint run migrations
- **CI/CD**: Same migration logic across all environments

## 🔒 FROZEN FILES - DO NOT MODIFY

### /api_gateway/routers/core/auth_router.py
**Lines 302-498**: test-token endpoints
- Critical for frontend integration
- STOP and ask before ANY changes
- Works with test@example.com / Test@123

## Development Workflow

**Common Commands:**
```bash
task dev           # Start development server
task setup         # Initial setup
task reset         # Reset database
task down          # Stop services
```

**Server Management:**
```bash
# Kill existing servers before starting new ones
pkill -f "uvicorn" 2>/dev/null
lsof -ti:8000 | xargs kill -9 2>/dev/null
task dev

# ALWAYS kill server after testing
pkill -f "uvicorn" 2>/dev/null
pkill -f "run_api_gateway.py" 2>/dev/null
```

**⚠️ CRITICAL: Never leave servers running after testing. Always kill them.**

## Testing Strategy

**Use Postman Collections** (not Python scripts):
- Create comprehensive collections
- Export to postman_collections/
- Include environment variables
- Test with Newman CLI in CI/CD

## Production Utilities Available

**Transaction Framework** (`core_platform/utils/transaction.py`):
- `@transactional()` - Auto commit/rollback decorator
- `transaction()` - Context manager for control
- `TransactionMode.READ_ONLY` - Optimized queries
- `savepoint()` - Nested transactions

**Logging Framework** (`core_platform/utils/logging.py`):
- `get_logger()` - Structured logger with context
- `@log_timing()` - Performance timing decorator
- Request ID tracking throughout

**Database Utils** (`core_platform/utils/database.py`):
- `DatabaseContext` - Session lifecycle management
- `TransactionManager` - Transaction coordination
- `@with_retry()` - Retry transient failures

## File Management Rules

**NEVER create:**
- Test files in root (use tests/ folder)
- Duplicate services
- Server start scripts (use `task dev`)
- Files with similar names (e.g., approval_enhanced.py when approval.py exists)

**ARCHITECTURE RULE:** Response models must extend `BaseResponse`, never `BaseRequest` (prevents request metadata leakage)

**ALWAYS clean up:**
- Test files after use
- Unused imports
- Commented code

## Important Reminders

1. ALWAYS follow layered architecture
2. NEVER mix business logic with HTTP
3. ALWAYS use async/await for DB operations
4. NEVER hardcode IDs or credentials
5. ALWAYS use task commands for operations
6. NEVER modify frozen files without permission
7. ALWAYS clean up test files
8. NEVER create duplicate/similar files
9. ALWAYS use transaction framework for DB operations
10. ALWAYS include request IDs in logging
11. ALWAYS test through API endpoints only
12. NEVER access database directly in tests
13. ALWAYS follow API development standards
14. ALWAYS include proper logging and error handling

## Quick Reference

**Import Patterns:**
```python
# ✅ CORRECT
from core_platform.services.account_service import AccountService
from flow.flows.finance.capex.proposal_workflow import get_capex_proposal_workflow

# ❌ WRONG
from auth.core.services import something  # Old location
from flow.core.capex_workflows import something  # Business logic in core
```

**Response Models:**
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

**Error Handling:**
- Routers: Return HTTPException
- Services: Raise business exceptions
- Repositories: Let SQLAlchemy exceptions bubble up