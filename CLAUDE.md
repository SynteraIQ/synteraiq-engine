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

**IMPORTANT: Workspace vs Department Concepts**
- **Workspace**: Organizational structure for users/accounts (Corporate HQ, Finance, IT, etc.)
- **CapExProposal**: Does NOT have department field - it's tenant-aware via account_id
- **Default Workspace**: Each account gets default workspaces created (e.g., Corporate HQ)
- **Separation**: Workspace is generic platform concept, department in finance context is different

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

**CRITICAL: NEVER CHANGE THESE TEST ACCOUNT VALUES**

**Primary Test Account (ALWAYS USE THIS FOR TESTING):**
- **Email**: `test@example.com`
- **Password**: `Test@123`
- **Account Name**: Example Corporation
- **Account Slug**: `example-corp` (ALWAYS use this slug to find the account)
- **Account ID**: Auto-generated but ALWAYS belongs to Example Corporation
- **User ID**: Auto-generated but email MUST be test@example.com
- **Role**: Account Owner
- **Workspaces**: Corporate HQ, Finance, IT Department

**IMPORTANT RULES:**
1. **NEVER hardcode account IDs** - always look up by slug "example-corp"
2. **NEVER use different accounts** for testing (like demo-account or others)
3. **ALWAYS ensure test@example.com exists** with the Example Corporation account
4. **The test-token endpoint MUST look up the account by slug**, not hardcode ID
5. **All test scripts MUST find account by slug**, not hardcode ID
6. **Frontend expects test@example.com** to work with Example Corporation
7. **CRITICAL: Never have duplicate imports** in the same file (e.g., `from sqlalchemy import select` appearing twice)
8. **CRITICAL: Check for local scope conflicts** when imports appear inside functions

## 🔒 FROZEN FILES - DO NOT MODIFY WITHOUT EXPLICIT PERMISSION

### auth_router.py Test Endpoints
**FILE: `/api_gateway/routers/core/auth_router.py`**
**FROZEN SECTIONS: Lines 302-498 (test-token endpoints)**

⚠️ **CRITICAL: DO NOT MODIFY THE FOLLOWING WITHOUT EXPLICIT DEVELOPER PERMISSION:**
- `get_test_token()` function (GET /test-token)
- `post_test_token()` function (POST /test-token)
- Any logic related to test@example.com authentication
- Account lookup logic using "example-corp" slug

**REASON:** These endpoints are critical for frontend integration and have been debugged multiple times. Changes frequently break the frontend application. Time has been wasted repeatedly fixing the same issues.

**BEFORE ANY CHANGES:**
1. ✋ STOP and inform the developer about what needs to be changed
2. 📝 Explain WHY the change is needed
3. ⏳ WAIT for explicit approval
4. 📊 Show the exact changes in a dry-run format
5. ✅ Only proceed after confirmation

**WORKING STATE AS OF 2025-08-07:**
- test@example.com works with password Test@123
- Returns Example Corporation account (slug: "example-corp")
- Account ID is dynamically looked up, NOT hardcoded
- No duplicate imports causing scope issues

**Correct Pattern for Finding Test Account:**
```python
# CORRECT - Look up by slug
account = await session.execute(
    select(Account).where(Account.slug == "example-corp")
)
example_account = account.scalar_one_or_none()

# WRONG - Hardcoding account ID
account_id = "eb7a8edd-c823-4312-952a-284e3f536319"  # DON'T DO THIS
```

**Files that reference this test account:**
- `/api_gateway/routers/core/auth_router.py` - test-token endpoint (looks up by slug)
- `/scripts/db/init_gateway_db.py` - creates the test user and account
- Test scripts should look up account by slug "example-corp"

This user is automatically created by `scripts/db/init_gateway_db.py` and has full access to Example Corporation account. Use this for all API testing, especially finance-related features like AOP Projects.

**Other Demo Accounts:**
- Admin: `admin@demo.com` / `Admin@123` (Demo Company)
- Manager: `manager@demo.com` / `Manager@123` (Demo Company)
- User: `user@demo.com` / `User@123` (Demo Company)

**API Testing Strategy - Use Postman Collections:**

**ALWAYS create Postman collections for API testing instead of Python test scripts:**

1. **Create Comprehensive Postman Collection**:
   ```json
   Collection Structure:
   ├── Environment Variables
   │   ├── base_url: http://localhost:8000/api/v1
   │   ├── token: (set by login request)
   │   ├── account_id: be72895d-8aed-4240-a6f7-b459a48c496d
   │   └── user_id: f57cad2e-2476-4cb5-9c23-cf25abee2f8c
   ├── Authentication/
   │   └── Login (sets {{token}} variable)
   ├── Module Name (e.g., CapEx)/
   │   ├── Dashboard/
   │   │   └── Get Metrics
   │   ├── CRUD Operations/
   │   │   ├── Create
   │   │   ├── List
   │   │   ├── Get by ID
   │   │   ├── Update
   │   │   └── Delete
   │   └── Workflow/
   │       ├── Submit
   │       ├── Approve
   │       └── Reject
   ```

2. **Pre-request Scripts for Authentication**:
   ```javascript
   // In collection pre-request script
   if (!pm.environment.get("token")) {
       console.log("No token found, please run Login request first");
   }
   ```

3. **Test Scripts for Validation**:
   ```javascript
   // Example test script
   pm.test("Status code is 200", () => {
       pm.response.to.have.status(200);
   });
   
   pm.test("Response has required fields", () => {
       const jsonData = pm.response.json();
       pm.expect(jsonData).to.have.property('id');
       pm.expect(jsonData.status).to.equal('draft');
   });
   
   // Save ID for next requests
   if (pm.response.code === 201) {
       const jsonData = pm.response.json();
       pm.environment.set("proposal_id", jsonData.id);
   }
   ```

4. **Export and Save**:
   - Export collection as: `postman_collections/{module_name}_collection.json`
   - Export environment as: `postman_collections/{module_name}_environment.json`
   - Include in git repository for team sharing

5. **Benefits Over Python Scripts**:
   - Frontend developers can import and use directly
   - Visual testing interface
   - Environment variable management
   - Request chaining with variable extraction
   - Built-in test assertions
   - Can be run via Newman CLI in CI/CD
   - Request history and examples
   - Easy documentation generation

6. **Newman CLI for Automated Testing**:
   ```bash
   # Install Newman
   npm install -g newman
   
   # Run collection
   newman run postman_collections/capex_collection.json \
     -e postman_collections/capex_environment.json
   
   # Run with HTML report
   newman run postman_collections/capex_collection.json \
     -e postman_collections/capex_environment.json \
     -r html --reporter-html-export test-report.html
   ```

7. **Integration with CI/CD**:
   ```yaml
   # In GitHub Actions or similar
   - name: Run API Tests
     run: |
       newman run postman_collections/capex_collection.json \
         -e postman_collections/capex_environment.json \
         --bail
   ```

**Legacy Testing:**
- Python test scripts in `scripts/` should be avoided
- Use Postman for all new API testing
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

### 9.1 Code Enhancement Rules

**CRITICAL: When enhancing existing functionality:**

**NEVER create new files with similar names:**
- ❌ WRONG: Creating `approval_enhanced.py` when `approval.py` exists
- ❌ WRONG: Creating `executor_v2.py` when `executor.py` exists
- ❌ WRONG: Creating `models_new.py` when `models.py` exists

**ALWAYS follow this enhancement pattern:**
1. **Backup the original**: Move original to `demos/examples/` or create a backup with descriptive name
   ```bash
   # Example: Backing up before enhancement
   cp flow/agents/approval.py flow/demos/examples/agents/approval_original.py
   ```

2. **Enhance in place**: Modify the existing file directly
   ```python
   # Enhance the existing approval.py, don't create approval_enhanced.py
   ```

3. **Document the enhancement**: Add comments explaining what was enhanced
   ```python
   # Enhanced: Added PENDING state support for manual approvals
   # Enhanced: Added external approval API integration
   ```

**Why this matters:**
- Prevents confusion from multiple similar files
- Maintains clean codebase
- Preserves import paths
- Reduces maintenance burden
- Examples remain in demos/examples for reference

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
   - No `department` field in CapExProposal - it's tenant-aware via account_id

4. **DON'T hardcode values:**
   - Port numbers (use environment variables)
   - Account/User IDs in production code
   - Secret keys or passwords

5. **DON'T ignore async:**
   - All database operations must be async
   - Use `await` for all async calls
   - Use `AsyncSession` not `Session`

6. **DON'T pass entity objects to Pydantic models:**
   - WRONG: `account=account` (passing entity object)
   - CORRECT: Convert to dict first:
   ```python
   account_dict = {
       "id": str(account.id),
       "name": account.name,
       "slug": account.slug,
       "display_name": account.display_name,
       "type": account.type.value,
       "status": account.status.value
   }
   ```
   - This is a COMMON ERROR in `/auth/me` endpoint that breaks frontend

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
# ALWAYS use task commands - DO NOT run individual scripts
task dev           # Start development server
task setup         # First time setup
task setup:fresh   # Fresh setup (removes all data)
task reset         # Reset database
```

## 🔴 CRITICAL SERVER MANAGEMENT RULES

### 1. ALWAYS KILL EXISTING SERVERS BEFORE STARTING NEW ONES

**BEFORE starting a server for testing:**
```bash
# ALWAYS run this FIRST to kill any existing servers
pkill -f "uvicorn" 2>/dev/null
pkill -f "run_api_gateway" 2>/dev/null
lsof -ti:8000 | xargs kill -9 2>/dev/null
sleep 2  # Wait for ports to be released

# THEN start your test server
./venv/bin/python run_api_gateway.py
```

**WHY:** Port conflicts cause "Address already in use" errors and waste debugging time.

### 2. ALWAYS KILL THE SERVER AFTER TESTING

**AFTER completing your tests:**
```bash
# IMMEDIATELY kill the server
pkill -f "uvicorn"
pkill -f "run_api_gateway"

# Verify server is stopped
curl http://localhost:8000/health 2>/dev/null || echo "Server stopped ✓"
```

**WHY:** Leaving servers running wastes resources and causes conflicts.

### 3. COMPLETE SERVER TEST PATTERN

```bash
# 1. Kill any existing servers FIRST
pkill -f "run_api_gateway" 2>/dev/null
lsof -ti:8000 | xargs kill -9 2>/dev/null
sleep 2

# 2. Start server for testing
./venv/bin/python run_api_gateway.py &
SERVER_PID=$!
sleep 3  # Wait for startup

# 3. Run your tests
curl http://localhost:8000/api/v1/some-endpoint

# 4. ALWAYS kill server after testing
kill -9 $SERVER_PID 2>/dev/null
pkill -f "run_api_gateway" 2>/dev/null
echo "Server cleaned up ✓"
```

## Default Settings

### Dry Run Mode
Always perform dry runs before making changes. This helps review planned changes before execution.

- **Default behavior**: Show what would be changed before actually making changes
- **To apply changes**: User must explicitly confirm after reviewing dry run output

### Testing Philosophy - NEVER Change Code to Make Tests Pass

**CRITICAL PRINCIPLE: Tests verify code behavior, not the other way around**

1. **When Tests Fail, ALWAYS:**
   - First understand WHY the test is failing
   - Check if the test expectations are correct
   - Verify the test data is valid
   - Confirm the test environment is properly set up
   - **PRESENT findings to developer before making ANY code changes**

2. **Dry Run Testing Approach:**
   ```
   Step 1: Run tests and identify failures
   Step 2: Analyze root cause
   Step 3: Present analysis to developer:
           - What is failing
           - Why it's failing
           - Potential solutions
   Step 4: WAIT for developer approval before changes
   Step 5: Only then implement approved changes
   ```

3. **Common Testing Issues to Check FIRST:**
   - Wrong test data (e.g., hardcoded IDs that don't exist)
   - Incorrect test environment setup
   - Missing test fixtures or seed data
   - Outdated test expectations
   - Test order dependencies

4. **NEVER DO:**
   - ❌ Change entity relationships just to make tests pass
   - ❌ Modify business logic to match test expectations
   - ❌ Add fields to database just for tests
   - ❌ Create workarounds in code for test issues
   - ❌ Change API contracts to match test assumptions

5. **ALWAYS DO:**
   - ✅ Fix the test if it has wrong expectations
   - ✅ Update test data if it's invalid
   - ✅ Correct test environment setup
   - ✅ Ask developer: "The test expects X but code does Y. Should I fix the test or is this a bug?"
   - ✅ Document why changes were made

6. **Example Dry Run Testing Report:**
   ```
   TEST FAILURE ANALYSIS
   =====================
   Test: test_capex_proposal_creation
   Status: FAILING
   
   Root Cause:
   - Test expects field 'name' on User entity
   - User entity has 'first_name' and 'last_name' instead
   
   Options:
   1. Update test to use correct fields (first_name + last_name)
   2. Add computed property 'name' to User entity
   3. Change User entity structure (NOT RECOMMENDED)
   
   Recommendation: Option 1 - Fix the test
   
   Developer Decision Required: Please confirm approach
   ```

7. **Test Code Quality Standards:**
   - Tests should test actual business requirements
   - Tests should use realistic data
   - Tests should be independent and idempotent
   - Tests should clean up after themselves
   - Tests should document what they're testing and why

## Quick Reference

### Common Tasks - USE TASK COMMANDS ONLY
```bash
# Setup and initialization
task setup          # First time setup
task setup:fresh    # Fresh setup (removes all data)
task reset          # Reset database

# Development
task dev            # Start development server
task down           # Stop all services
task logs           # View service logs

# Database
task db:init        # Initialize database
task db:reset       # Reset database
task db:shell       # Open PostgreSQL shell

# Testing
task test:verify    # Verify setup
task test:fresh     # Test with fresh backend
task test:integration # Run integration tests

# NEVER run scripts directly - always use task commands
```

### Environment Variables
```bash
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_engine
SECRET_KEY=your-secret-key-min-32-chars
ENVIRONMENT=development
API_V1_STR=/api/v1
```

## Multi-Currency and Financial Standards

### Base Currency Management

**ALWAYS use the account's base currency for financial operations:**

1. **Get Base Currency Helper:**
```python
from assistants.finance.services.finance_config_service import get_finance_config_service

# In any service that handles financial data
class YourFinanceService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.finance_config = get_finance_config_service(session)
    
    async def process_financial_data(self, account_id: UUID):
        # ALWAYS get the account's base currency
        base_currency = await self.finance_config.get_base_currency(account_id)
        # Use base_currency for all financial calculations
```

2. **Account Currency Field:**
   - Located in `core_platform/entities/core/account.py`
   - Field: `currency` (String, default="INR")
   - This is the SOURCE OF TRUTH for an account's base currency

3. **Currency Conversion Rules:**
   - All amounts stored in database should be in the account's base currency
   - When accepting multi-currency input, ALWAYS convert to base currency
   - Store both original currency amount and converted base amount for audit
   - Example fields in financial entities:
     ```python
     currency = Column(String(3))           # Original currency
     exchange_rate = Column(DECIMAL(10,6))  # Rate to base currency
     amount_in_currency = Column(DECIMAL)   # Original amount
     amount_in_base = Column(DECIMAL)       # Converted to account base currency
     ```

4. **Financial Service Pattern:**
```python
# CORRECT pattern for all financial services
async def create_financial_record(self, account_id: UUID, amount: Decimal, currency: str):
    # 1. Get account base currency
    base_currency = await self.finance_config.get_base_currency(account_id)
    
    # 2. Convert if needed
    if currency != base_currency:
        exchange_rate = await self.get_exchange_rate(currency, base_currency)
        amount_in_base = amount * exchange_rate
    else:
        exchange_rate = Decimal('1.0')
        amount_in_base = amount
    
    # 3. Store with full audit trail
    record = FinancialRecord(
        account_id=account_id,
        currency=currency,                    # Original
        amount_in_currency=amount,            # Original
        exchange_rate=exchange_rate,          # Conversion rate
        amount_in_base=amount_in_base,        # In account's base currency
        # ... other fields
    )
```

5. **Supported Currencies:**
   - USD ($), INR (₹), EUR (€), GBP (£), JPY (¥), CNY (¥)
   - AUD (A$), CAD (C$), CHF (Fr.), SEK (kr), SGD (S$), AED (د.إ)

6. **NEVER hardcode currency:**
   - ❌ WRONG: `currency = 'USD'`
   - ✅ CORRECT: `currency = await self.finance_config.get_base_currency(account_id)`

## Dashboard and Reporting Standards

### Dashboard Currency Handling

**All dashboard services MUST follow these standards:**

1. **Use Base Currency for Calculations:**
   ```python
   # CORRECT - Use amount_in_base for aggregations
   func.sum(func.coalesce(AOPProjectYear.amount_in_base, AOPProjectYear.planned))
   
   # WRONG - Using raw planned amount
   func.sum(AOPProjectYear.planned)
   ```

2. **Include Currency Information in Responses:**
   ```python
   class AOPDashboardMetrics(BaseModel):
       base_currency: str  # e.g., "INR", "USD"
       currency_note: str  # e.g., "All monetary values are in INR"
       total_budget: Decimal  # Always in base currency
       budget_by_currency: Dict[str, Dict]  # Optional currency breakdown
   ```

3. **Currency Groupings (Optional):**
   - Show breakdown by original currencies
   - Include both original amounts and base equivalents
   - Default roll-ups ALWAYS use base currency
   - Example:
   ```python
   budget_by_currency = {
       "USD": {
           "project_count": 10,
           "total_in_currency": 1000000.00,
           "total_in_base": 83000000.00,  # INR equivalent
           "avg_exchange_rate": 83.0
       },
       "EUR": {...}
   }
   ```

4. **API Response Standards:**
   - ALWAYS include `base_currency` field
   - ALWAYS include `currency_note` explaining the currency
   - Use consistent naming: `amount_in_base` for base currency values
   - Document in API schemas that values are in base currency

## IMPORTANT REMINDERS

1. **ALWAYS** follow the layered architecture
2. **NEVER** mix business logic with HTTP handling
3. **ALWAYS** use async/await for database operations
4. **NEVER** import from deprecated locations (auth/core)
5. **ALWAYS** validate changes with linting before committing
6. **NEVER** commit secrets, keys, or hardcoded credentials
7. **ALWAYS** use the service layer for business logic
8. **NEVER** bypass the repository pattern for data access
9. **ALWAYS** use account's base currency for financial operations (via finance_config_service)
10. **NEVER** hardcode currency values - always fetch from account settings
11. **ALWAYS** compute dashboard totals using amount_in_base for multi-currency accuracy
12. **ALWAYS** include currency information in API responses (base_currency and currency_note)
13. **NEVER** suggest running individual commands - only use task commands for consistency
14. **ALWAYS** use task commands (e.g., `task setup:fresh`, `task dev`) for all operations