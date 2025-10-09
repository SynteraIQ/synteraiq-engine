# SynteraIQ Engine Test Suite

## 📋 Overview

Comprehensive test suite for the SynteraIQ Engine backend, covering unit tests, integration tests, and end-to-end scenarios.

---

## 🗂️ **Test Organization**

```
tests/
├── unit/                       # Unit tests (isolated, no external dependencies)
│   ├── entities/              # Entity business logic
│   │   ├── core/             # Core entities (Account, User, Workspace, etc.)
│   │   └── finance/          # Finance entities (ApprovalThreshold, etc.)
│   ├── repositories/          # Repository methods (mocked DB)
│   │   ├── core/
│   │   └── finance/
│   ├── services/              # Service layer business logic
│   │   ├── core/
│   │   └── finance/capex/
│   ├── configuration/         # Configuration and constants
│   └── utils/                 # Utility functions
│
├── integration/               # Integration tests (with real DB, services)
│   ├── api/                   # API endpoint tests
│   │   ├── core/             # Core API endpoints
│   │   └── finance/capex/    # Finance API endpoints
│   ├── workflows/             # Multi-step workflow tests
│   └── systems/               # System-level integration (RBAC, Permissions, etc.)
│
├── e2e/                       # End-to-end tests (complete user journeys)
│   └── scenarios/
│
├── fixtures/                  # Shared test data and factories
│
├── conftest.py               # Global fixtures and configuration
├── pytest.ini                # Pytest settings
└── README.md                 # This file
```

---

## 🚀 **Running Tests**

### **Quick Start**

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=core_platform --cov=api_gateway --cov-report=html

# Run specific test type
pytest -m unit          # Unit tests only
pytest -m integration   # Integration tests only
pytest -m api           # API tests only

# Run specific test file
pytest tests/unit/configuration/test_default_permissions.py

# Run specific test class
pytest tests/integration/api/core/test_auth_integration.py::TestAuthAPI

# Run specific test function
pytest tests/unit/configuration/test_default_permissions.py::TestDefaultPermissions::test_is_default_permission
```

### **Common Commands**

```bash
# Run tests matching pattern
pytest -k "approval"                    # All approval-related tests
pytest -k "default_permissions"         # Default permissions tests
pytest -k "user or workspace"          # User or workspace tests

# Run with verbose output
pytest -v

# Run and stop on first failure
pytest -x

# Run and show print statements
pytest -s

# Run only failed tests from last run
pytest --lf

# Run tests in parallel (requires pytest-xdist)
pytest -n auto

# Generate HTML coverage report
pytest --cov --cov-report=html
open htmlcov/index.html  # View coverage
```

---

## 📊 **Test Categories**

### **Unit Tests** (tests/unit/)

**Purpose**: Test individual components in isolation
**Dependencies**: None (mocked)
**Speed**: Fast (< 0.1s per test)
**Coverage Goal**: 90%+

**What's Tested:**
- Entity business logic and validation
- Repository query building
- Service layer logic
- Utility functions
- Configuration validation

**Example:**
```bash
# Run all unit tests
pytest tests/unit/ -v

# Run entity tests only
pytest tests/unit/entities/ -v

# Run with coverage
pytest tests/unit/ --cov=core_platform.entities --cov=core_platform.repositories
```

---

### **Integration Tests** (tests/integration/)

**Purpose**: Test components working together
**Dependencies**: Database, external services
**Speed**: Medium (0.1s - 1s per test)
**Coverage Goal**: 80%+

**What's Tested:**
- API endpoints end-to-end
- Database transactions
- Service integration
- System-level features

**Example:**
```bash
# Run all integration tests
pytest tests/integration/ -v

# Run API tests only
pytest tests/integration/api/ -v

# Run workflow tests
pytest tests/integration/workflows/ -v
```

---

### **E2E Tests** (tests/e2e/)

**Purpose**: Test complete user journeys
**Dependencies**: Full stack
**Speed**: Slow (1s+ per test)
**Coverage Goal**: Critical paths

**What's Tested:**
- Complete user flows (signup → create workspace → create proposal)
- Cross-feature interactions
- Real-world scenarios

**Example:**
```bash
# Run all E2E tests
pytest tests/e2e/ -v

# Run smoke tests (critical paths)
pytest -m smoke
```

---

## 🎯 **Test Markers**

Use markers to organize and run specific test subsets:

```bash
# By test type
pytest -m unit
pytest -m integration
pytest -m e2e

# By feature
pytest -m default_permissions
pytest -m rbac
pytest -m capex
pytest -m workflow

# By layer
pytest -m entity
pytest -m repository
pytest -m service
pytest -m api

# By speed
pytest -m "not slow"        # Skip slow tests
pytest -m slow              # Run only slow tests

# By priority
pytest -m smoke             # Critical path tests only
```

---

## 🔧 **Test Setup**

### **Prerequisites**

1. **Install dependencies**
```bash
pip install pytest pytest-asyncio pytest-cov pytest-xdist httpx
```

2. **Set up test database**
```bash
# Create test database
createdb synteraiq_test

# Run migrations
alembic upgrade head
```

3. **Set environment variables**
```bash
export TESTING=true
export DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_test"
export JWT_SECRET_KEY="test-secret-key-do-not-use-in-production"
export LOG_LEVEL="DEBUG"
```

---

## 📝 **Writing New Tests**

### **Unit Test Template**

```python
"""
Unit tests for {Component}.
"""

import pytest
from uuid import uuid4

from core_platform.{module} import {Class}


class Test{ClassName}:
    """Test {ClassName} logic."""

    def test_{feature}(self):
        """Test {feature description}."""
        # Arrange
        obj = {Class}(...)

        # Act
        result = obj.method()

        # Assert
        assert result == expected
```

### **Integration Test Template**

```python
"""
Integration tests for {Feature} API.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
class Test{Feature}API:
    """Test {Feature} API endpoints."""

    async def test_{endpoint}(
        self,
        async_client: AsyncClient,
        auth_headers,
        test_data
    ):
        """Test {endpoint description}."""
        # Arrange
        payload = {...}

        # Act
        response = await async_client.post(
            "/api/v1/{endpoint}",
            headers=auth_headers,
            json=payload
        )

        # Assert
        assert response.status_code == 200
        assert response.json()['success'] is True
```

---

## 📊 **Coverage Goals**

| Component | Target | Current |
|-----------|--------|---------|
| **Entities** | 90%+ | Run `pytest --cov` |
| **Repositories** | 85%+ | Run `pytest --cov` |
| **Services** | 80%+ | Run `pytest --cov` |
| **API Endpoints** | 75%+ | Run `pytest --cov` |
| **Overall** | 80%+ | Run `pytest --cov` |

**Check Coverage:**
```bash
pytest --cov=core_platform --cov=api_gateway --cov-report=html
open htmlcov/index.html
```

---

## 🎯 **Feature-Specific Test Guides**

### **Default Permissions Tests**

```bash
# Run all default permissions tests
pytest -k "default_permissions" -v

# Configuration tests
pytest tests/unit/configuration/test_default_permissions.py -v

# System integration
pytest tests/integration/systems/test_permission_system.py -v
```

### **RBAC Tests**

```bash
# Run all RBAC tests
pytest -m rbac -v

# Role tests
pytest tests/integration/api/core/role/ -v

# Permission tests
pytest tests/integration/api/core/permission/ -v

# Full RBAC system
pytest tests/integration/systems/test_rbac_system.py -v
```

---

## 🔍 **Debugging Tests**

### **Failed Test Investigation**

```bash
# Run failed test with full output
pytest tests/path/to/test.py::test_name -vv -s

# Debug with pdb
pytest tests/path/to/test.py::test_name --pdb

# Show local variables on failure
pytest tests/path/to/test.py -l

# Increase log verbosity
pytest tests/path/to/test.py --log-cli-level=DEBUG
```

### **Common Issues**

**Database Connection Failed**
```bash
# Check database is running
psql -U postgres -d synteraiq_test -c "SELECT 1"

# Recreate test database
dropdb synteraiq_test && createdb synteraiq_test
alembic upgrade head
```

**Import Errors**
```bash
# Ensure tests directory is in path
export PYTHONPATH="${PYTHONPATH}:$(pwd)/.."

# Or run from parent directory
cd .. && pytest tests/
```

**Async Fixture Errors**
```bash
# Install pytest-asyncio
pip install pytest-asyncio

# Check asyncio mode in pytest.ini
asyncio_mode = auto
```

---

## 📈 **CI/CD Integration**

### **GitHub Actions Example**

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest

    services:
      postgres:
        image: postgres:14
        env:
          POSTGRES_PASSWORD: postgres
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5

    steps:
      - uses: actions/checkout@v2

      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install pytest pytest-asyncio pytest-cov

      - name: Run tests
        env:
          DATABASE_URL: postgresql+asyncpg://postgres:postgres@localhost:5432/test_db
          TESTING: true
        run: |
          pytest --cov --cov-report=xml

      - name: Upload coverage
        uses: codecov/codecov-action@v2
```

---

## 📚 **Additional Resources**

### **Documentation**
- `REORGANIZATION_SUMMARY.md` - Test reorganization summary
- `../docs/DEFAULT_PERMISSIONS_GUIDE.md` - Permissions guide
- `../docs/guides/` - Additional guides and documentation

### **Fixtures**
- Global fixtures: `conftest.py` (this directory)
- Integration fixtures: `integration/conftest.py`
- Unit test fixtures: `unit/conftest.py`

### **Configuration**
- Pytest settings: `pytest.ini`
- Coverage settings: `pytest.ini` [coverage:*] sections

---

## ✅ **Quick Test Commands**

```bash
# Smoke tests (critical paths)
pytest -m smoke -v

# Fast tests only (skip slow ones)
pytest -m "not slow" -v

# Unit tests (fast, isolated)
pytest tests/unit/ -v

# Integration tests (slower, with DB)
pytest tests/integration/ -v

# New features tests
pytest -k "default_permissions" -v

# Coverage report
pytest --cov --cov-report=term-missing

# Parallel execution
pytest -n auto

# Watch mode (requires pytest-watch)
ptw
```

---

## 🎯 **Test Quality Standards**

### **All Tests Must**
- ✅ Have descriptive names (`test_grant_authority_success`)
- ✅ Have docstrings explaining what's tested
- ✅ Follow AAA pattern (Arrange, Act, Assert)
- ✅ Be independent (no test order dependencies)
- ✅ Clean up after themselves (use fixtures)
- ✅ Run in under 1 second (unit tests)
- ✅ Use appropriate markers

### **Good Test Example**
```python
@pytest.mark.unit
def test_default_permission_returns_true_for_authenticated():
    """Test that default permissions are recognized correctly."""
    # Arrange
    permission = 'account.read'

    # Act
    result = is_default_permission(permission)

    # Assert
    assert result is True
```

---

## 📊 **Current Test Coverage**

Run this to see current coverage:
```bash
pytest --cov --cov-report=term-missing
```

**Key Areas:**
- ✅ Default Permissions: 30+ tests
- ✅ Account/Workspace Management: 40+ tests
- ✅ User Management: 30+ tests
- ✅ RBAC System: 25+ tests
- ✅ CapEx System: 20+ tests

**Total**: 145+ test cases

---

## 🎉 **Summary**

This test suite provides:
- ✅ **Comprehensive Coverage**: Unit, integration, E2E
- ✅ **Well Organized**: Clear directory structure
- ✅ **Easy to Run**: Simple pytest commands
- ✅ **Fast Feedback**: Parallel execution support
- ✅ **CI/CD Ready**: GitHub Actions compatible
- ✅ **Maintainable**: Shared fixtures, clear patterns
- ✅ **Documented**: README for each feature

**Run the full suite:**
```bash
pytest -v --cov --cov-report=html
```

**Happy Testing!** 🧪

