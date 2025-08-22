# SynteraIQ Test Suite

Focused test suite for the SynteraIQ Engine API, testing only the exposed endpoints.

## Current Test Coverage

### Active Endpoints
1. **Health Endpoints** (`/api/v1/health/*`)
   - Basic health check
   - Liveness probe
   - Readiness probe
   - Metrics
   - Service info
   - Cache management

2. **Account Endpoints** (`/api/v1/core/accounts/*`)
   - Public signup (no auth required)
   - Account CRUD operations (auth required)
   - Verification resend

## Test Structure

```
tests/
├── api/                    # API endpoint tests
│   ├── test_health.py     # Health endpoint tests
│   └── test_accounts.py   # Account management tests
├── contract/              # Contract validation tests
│   └── test_api_contracts.py  # Request/response validation
├── fixtures/              # Test data factories
│   └── factories.py      # Data generation
├── utils/                # Test utilities
│   ├── api_client.py    # HTTP test client
│   ├── assertions.py    # Custom assertions
│   ├── generators.py    # Data generators
│   └── validators.py    # Validation helpers
├── conftest.py          # Pytest configuration
├── pytest.ini           # Pytest settings
└── requirements-test.txt # Test dependencies
```

## Running Tests

### Quick Start (Recommended)

Using the task commands (automatically handles test database):

```bash
# Run all tests (auto-creates test database if needed)
task test

# Run tests with coverage report
task test:cov

# Run tests in watch mode (re-runs on file changes)
task test:watch

# Run specific test file or function
task test:specific tests/api/test_health.py
task test:specific tests/api/test_health.py::test_basic_health_check

# Reset test database if needed
task test:db:reset
```

### Manual Testing

```bash
# Install test dependencies
pip install -r tests/requirements-test.txt

# Create test database (one time)
task test:db:create

# Run all tests
pytest tests/

# Run with coverage
pytest tests/ --cov=api_gateway --cov=core_platform
```

### Test Categories

```bash
# API tests only
pytest tests/api/

# Contract tests only
pytest tests/contract/

# Run tests with markers
pytest -m "not slow"
```

## Writing Tests

### Test Structure Example

```python
import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    """Test basic health check endpoint."""
    response = await client.get("/api/v1/health/")
    assert response.status_code == 200
    
    data = response.json()
    assert data["status"] == "healthy"
```

### Using Fixtures

```python
@pytest.mark.asyncio
async def test_signup(client: AsyncClient, test_signup_data):
    """Test public signup with fixture data."""
    response = await client.post(
        "/api/v1/core/accounts/public/signup",
        json=test_signup_data
    )
    assert response.status_code == 201
```

### Available Fixtures

- `client`: AsyncClient for HTTP requests
- `authenticated_client`: Client with auth token (when auth is implemented)
- `test_account_data`: Sample account data
- `test_user_data`: Sample user data
- `test_signup_data`: Sample signup data
- `db_session`: Database session for direct DB tests

## Test Database

Tests use a completely separate PostgreSQL database to ensure production safety:
- Database: `synteraiq_test` (NOT production database)
- User: `postgres`
- Password: `postgres`
- Host: `localhost`
- Port: `5432`

### Automatic Database Management

The test database is automatically created when you run:
```bash
task test  # Creates test DB if it doesn't exist
```

### Manual Database Management

```bash
# Create test database
task test:db:create

# Drop test database
task test:db:drop

# Reset test database (drop + create + migrate)
task test:db:reset
```

### Safety Features

1. **Automatic Detection**: Tests detect if they're using the wrong database
2. **Dependency Override**: FastAPI dependencies are overridden to use test DB
3. **Transaction Rollback**: Each test runs in a transaction that's rolled back
4. **Clear Confirmation**: Tests show which database they're using at startup

## Coverage Goals

Focus on testing actual exposed functionality:
- Health endpoints: 90%+ coverage
- Account endpoints: 85%+ coverage
- Contract validation: 100% coverage

View coverage report:
```bash
pytest --cov --cov-report=html
open htmlcov/index.html
```

## CI/CD Integration

Tests run automatically via GitHub Actions on:
- Push to main branch
- Pull requests
- Manual workflow dispatch

## Adding New Tests

When new endpoints are added:

1. Create test file in `tests/api/`
2. Test all HTTP methods exposed
3. Test error cases and validation
4. Add contract tests if new models
5. Update this README

## Common Issues

### Database Connection
```bash
# Check PostgreSQL is running
pg_isready -h localhost

# Reset test database
psql -U postgres -c "DROP DATABASE synteraiq_test;"
psql -U postgres -c "CREATE DATABASE synteraiq_test;"
```

### Port Conflicts
```bash
# Kill existing API servers
lsof -ti:8000 | xargs kill -9
```

### Test Discovery
```bash
# List all tests
pytest --collect-only

# Run specific pattern
pytest -k "health"
```

## Best Practices

1. **Keep tests focused**: Test actual exposed endpoints only
2. **Use fixtures**: Avoid duplicating test data
3. **Test edge cases**: Invalid input, auth failures, etc.
4. **Clean state**: Each test should be independent
5. **Fast feedback**: Keep tests fast and focused

## Future Additions

As more endpoints are exposed, add tests for:
- Authentication endpoints
- User management
- Workspace management
- Workflow endpoints
- CapEx proposal management