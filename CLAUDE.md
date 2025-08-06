# Claude Configuration for SynteraIQ Engine

## CRITICAL: Architecture and Design Principles

### 1. Project Structure
```
synteraiq-engine/
├── api_gateway/        # FastAPI gateway layer - handles HTTP routing ONLY
│   ├── routers/       # Route handlers that call services
│   └── postman/       # API documentation and testing
├── core_platform/      # Core platform infrastructure
│   ├── entities/      # SQLAlchemy ORM models (Account, User, Workspace, Role)
│   ├── services/      # Business logic (auth_service, token_service, workspace_service)
│   ├── data_layer/    # Repository pattern for data access
│   ├── auth/          # Authentication utilities and exceptions
│   └── db/            # Database session management
├── assistants/         # AI assistants for business domains
├── agents/            # Specialized task agents
├── flow/              # Workflow definitions (Temporal)
└── docs/              # All documentation
```

### 2. Layered Architecture Rules

**NEVER VIOLATE THESE LAYERS:**

1. **Router Layer** (api_gateway/routers/)
   - ONLY handles HTTP requests/responses
   - Validates request data using Pydantic models
   - Calls service layer for business logic
   - NEVER contains business logic or direct database access
   - Example:
   ```python
   @router.post("/accounts")
   async def create_account(request: AccountCreateRequest, session = Depends(get_async_session)):
       service = AccountService(session)
       account = await service.create_account(...)  # Delegate to service
       return AccountResponse.from_entity(account)
   ```

2. **Service Layer** (core_platform/services/)
   - Contains ALL business logic
   - Orchestrates repository calls
   - Handles transactions
   - NEVER handles HTTP concerns
   - Example:
   ```python
   class AccountService:
       async def create_account(self, name: str, ...):
           # Business logic here
           repo = AccountRepository(self.session)
           return await repo.create(...)
   ```

3. **Repository Layer** (core_platform/data_layer/)
   - ONLY handles database operations
   - Uses SQLAlchemy for queries
   - Returns entity objects
   - NEVER contains business logic
   - Example:
   ```python
   class AccountRepository:
       async def create(self, **kwargs) -> Account:
           account = Account(**kwargs)
           self.session.add(account)
           await self.session.commit()
           return account
   ```

4. **Entity Layer** (core_platform/entities/)
   - SQLAlchemy ORM models
   - Database schema definitions
   - NO business logic (only property methods)
   - Example:
   ```python
   class Account(Base):
       __tablename__ = "accounts"
       id = Column(UUID, primary_key=True)
       name = Column(String, nullable=False)
   ```

### 3. Service Organization

**ALWAYS organize services in core_platform/services/**
```
core_platform/services/
├── auth_service.py        # Authentication logic
├── token_service.py       # JWT token management
├── account_service.py     # Account management
├── workspace_service.py   # Workspace management
└── user_service.py        # User management
```

**NEVER place services in:**
- auth/core/ (deprecated location)
- routers/ (that's for HTTP handling)
- data_layer/ (that's for repositories)

### 4. Import Rules

**CORRECT imports:**
```python
# In routers
from core_platform.services.account_service import AccountService
from core_platform.entities.core import Account
from core_platform.data_layer import AccountRepository

# In services
from core_platform.data_layer import AccountRepository
from core_platform.entities.core import Account
from core_platform.auth.exceptions import AuthenticationError
```

**NEVER use these patterns:**
```python
# WRONG - old location
from core_platform.auth.core.auth_service import AuthService

# WRONG - circular imports
from ..auth.core import something

# WRONG - importing from routers in services
from api_gateway.routers import something
```

### 5. Authentication and Authorization

**Token Management:**
- Use `core_platform.services.token_service` for JWT operations
- Tokens contain: user_id, account_id, workspace_id, roles, permissions
- Always validate tokens in routers using `Depends(get_current_user_account)`

**Exception Handling:**
- Auth exceptions are in `core_platform/auth/exceptions.py`
- NOT in auth/core/exceptions.py (old location)

### 6. Database and Async Patterns

**ALWAYS use async/await:**
```python
# CORRECT
async def get_account(self, account_id: UUID):
    stmt = select(Account).where(Account.id == account_id)
    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()

# WRONG - synchronous
def get_account(self, account_id: UUID):
    return self.session.query(Account).filter(...).first()
```

**Session Management:**
```python
# In routers - get session via dependency
session: AsyncSession = Depends(get_async_session)

# Pass to service
service = AccountService(session)
```

### 7. Response Models

**ALWAYS use Pydantic models for API responses:**
```python
class WorkspaceResponse(BaseModel):
    id: UUID
    name: str
    created_at: str  # Use string for datetime in responses
    
    @classmethod
    def from_entity(cls, workspace: Workspace):
        """Convert entity to response model"""
        return cls(
            id=workspace.id,
            name=workspace.name,
            created_at=workspace.created_at.isoformat()
        )
```

### 8. Testing and Validation

**Primary Test Account (ALWAYS USE THIS FOR TESTING):**
- **Email**: `test@example.com`
- **Password**: `Test@123`
- **Account**: Example Corporation (example-corp)
- **Role**: Account Owner
- **Workspaces**: Corporate HQ, Finance, IT Department

This user is automatically created by `scripts/db/init_gateway_db.py` and has full access to Example Corporation account. Use this for all API testing, especially finance-related features like AOP Projects.

**Other Demo Accounts:**
- Admin: `admin@demo.com` / `Admin@123` (Demo Company)
- Manager: `manager@demo.com` / `Manager@123` (Demo Company)
- User: `user@demo.com` / `User@123` (Demo Company)

**API Testing:**
- Use Postman collections in `api_gateway/postman/`
- Test with: `task dev` to run development server
- Health check: `http://localhost:8000/health`

### 9. File Management Rules

**NEVER create these files:**
- Test files in root directory (use tests/ folder)
- Duplicate .md files (consolidate in docs/)
- *_sync.py versions of async files
- Log files in git (add to .gitignore)
- **Server start scripts in root directory** (use `task dev` command ONLY)
  - No start_server.py, run_server.py, start_minimal_server.py, etc.
  - Exception: run_api_gateway.py (used internally by Taskfile.yml)
  - All server operations MUST use the Taskfile.yml commands (`task dev`, `task services:up`, etc.)

**ALWAYS clean up:**
- Remove unused imports
- Delete commented-out code
- Remove print statements
- Clean up TODO comments after implementing
- **DELETE test files created in root directory after testing** (e.g., test_*.py, run_and_test.py)
  - Test files should ONLY exist in the tests/ folder
  - Any temporary test files created for quick testing MUST be deleted immediately after use

### 10. Common Mistakes to Avoid

1. **DON'T mix concerns:**
   - Router handles HTTP → Service handles logic → Repository handles DB

2. **DON'T create circular imports:**
   - Services shouldn't import from routers
   - Repositories shouldn't import from services

3. **DON'T use old patterns:**
   - No `organization` - use `workspace`
   - No approval entities - use workflow system
   - No auth/core/services - use core_platform/services

4. **DON'T hardcode values:**
   - Port numbers (use environment variables)
   - Account/User IDs in production code
   - Secret keys or passwords

5. **DON'T ignore async:**
   - All database operations must be async
   - Use `await` for all async calls
   - Use `AsyncSession` not `Session`

## Commands to Run After Code Changes

### Installing New Dependencies
When adding new Python modules to requirements.txt:
```bash
# Install new dependencies in virtual environment
./venv/bin/pip install -r requirements.txt

# Or install a specific package and add to requirements.txt
./venv/bin/pip install package-name
./venv/bin/pip freeze | grep package-name >> requirements.txt
```

### Linting and Type Checking
```bash
# Python linting and formatting
./venv/bin/black .
./venv/bin/isort . --profile black --line-length 88

# Type checking (if configured)
./venv/bin/mypy .

# Pre-commit hooks (if configured)
./venv/bin/pre-commit run --all-files
```

### Testing
```bash
# Run all tests
./venv/bin/pytest

# Run with coverage
./venv/bin/pytest --cov=. --cov-report=html

# Test specific module
./venv/bin/pytest tests/test_auth.py
```

### Development Server
```bash
# Start development environment
task dev

# Or manually
docker-compose up -d  # Start dependencies
./venv/bin/python run_api_gateway.py  # Start API Gateway
```

## Default Settings

### Dry Run Mode
Always perform dry runs before making changes. This helps review planned changes before execution.

- **Default behavior**: Show what would be changed before actually making changes
- **To apply changes**: User must explicitly confirm after reviewing dry run output

## Quick Reference

### Common Tasks
```bash
# Initialize database with test data (includes test@example.com)
./venv/bin/python scripts/db/init_gateway_db.py

# Create quick test user (alternative method)
./venv/bin/python scripts/seed_data/quick_test_user.py

# Run migrations
./venv/bin/alembic upgrade head

# Check API health
curl http://localhost:8000/health

# View API docs
open http://localhost:8000/docs

# Test login with primary test account
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"Test@123"}'
```

### Environment Variables
```bash
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_engine
SECRET_KEY=your-secret-key-min-32-chars
ENVIRONMENT=development
API_V1_STR=/api/v1
```

## IMPORTANT REMINDERS

1. **ALWAYS** follow the layered architecture
2. **NEVER** mix business logic with HTTP handling
3. **ALWAYS** use async/await for database operations
4. **NEVER** import from deprecated locations (auth/core)
5. **ALWAYS** validate changes with linting before committing
6. **NEVER** commit secrets, keys, or hardcoded credentials
7. **ALWAYS** use the service layer for business logic
8. **NEVER** bypass the repository pattern for data access