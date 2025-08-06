# Best Practices Guide for SynteraIQ Engine

This guide outlines best practices for development, AI-assisted coding, and maintaining code quality in the SynteraIQ Engine project.

## Table of Contents
1. [Project Structure](#project-structure)
2. [Code Style and Formatting](#code-style-and-formatting)
3. [AI-Assisted Development](#ai-assisted-development)
4. [Database Best Practices](#database-best-practices)
5. [API Development](#api-development)
6. [Testing](#testing)
7. [Error Handling](#error-handling)
8. [Security](#security)
9. [Performance](#performance)
10. [Documentation](#documentation)

## Project Structure

### Directory Organization
```
synteraiq-engine/
├── agents/           # Task-oriented AI agents
│   ├── framework/    # Core agent framework
│   ├── common/       # Shared agent utilities
│   └── ingest/       # Data ingestion agents
├── api/              # FastAPI application
│   ├── entities/     # SQLAlchemy models
│   ├── routers/      # API endpoints
│   ├── services/     # Business logic
│   └── framework/    # Core framework (auth, middleware)
├── assistants/       # Conversational AI assistants
│   └── framework/    # Assistant framework
├── flow/             # Workflow definitions
│   └── temporal/     # Temporal workflows
├── platform/         # Platform services
│   ├── auth/         # Authentication service
│   └── data/         # Data access layer
└── orchestrator/     # Workflow orchestration
```

### Import Order
Always organize imports in this order:
```python
# Standard library imports
import os
import sys
from datetime import datetime

# Third-party imports
import pandas as pd
from fastapi import FastAPI
from sqlalchemy import Column

# Local application imports
from api.entities.core.user import User
from api.services.core.auth_service import AuthService
```

## Code Style and Formatting

### Python Style Guide
1. **Use Black for formatting**: All Python files should be formatted with Black
   ```bash
   black . --line-length 88
   ```

2. **Type Hints**: Always use type hints for function parameters and return values
   ```python
   from typing import List, Optional, Dict, Any

   def process_data(
       data: Dict[str, Any],
       options: Optional[List[str]] = None
   ) -> Dict[str, Any]:
       """Process data with proper type hints."""
       pass
   ```

3. **Docstrings**: Use Google-style docstrings
   ```python
   def calculate_roi(
       investment: float,
       returns: float,
       period_years: int = 1
   ) -> float:
       """Calculate return on investment.

       Args:
           investment: Initial investment amount
           returns: Total returns received
           period_years: Investment period in years

       Returns:
           ROI as a percentage

       Raises:
           ValueError: If investment is zero or negative
       """
       if investment <= 0:
           raise ValueError("Investment must be positive")
       return ((returns - investment) / investment) * 100
   ```

### Pre-commit Configuration
Create `.pre-commit-config.yaml`:
```yaml
repos:
  - repo: https://github.com/psf/black
    rev: 23.12.1
    hooks:
      - id: black
        language_version: python3.11

  - repo: https://github.com/pycqa/flake8
    rev: 7.0.0
    hooks:
      - id: flake8
        args: ['--max-line-length=88', '--extend-ignore=E203']

  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.5.0
    hooks:
      - id: check-ast
      - id: check-yaml
      - id: end-of-file-fixer
      - id: trailing-whitespace
      - id: check-merge-conflict
```

## AI-Assisted Development

### Working with Claude

1. **Request Complete Code Blocks**
   ```
   ❌ Bad: "Fix the error in line 45"
   ✅ Good: "Show me the complete updated function with error handling"
   ```

2. **Specify Requirements Clearly**
   ```
   "Create a Python service class that:
   - Follows the existing project structure
   - Uses SQLAlchemy for database operations
   - Includes proper error handling
   - Has comprehensive docstrings
   - Uses type hints throughout
   - Follows Black formatting style"
   ```

3. **Provide Context**
   ```
   "In our FastAPI project using SQLAlchemy models, create a new service
   for handling file uploads. It should follow the pattern used in
   api/services/core/user_service.py"
   ```

4. **Request Validation**
   ```
   "Write the code and then show me how to test it for syntax errors
   and type correctness"
   ```

### Avoiding Syntax Errors

1. **Never mix code and comments on the same line after statements**
   ```python
   # ❌ Bad
   result = process_data()  # Process the data

   # ✅ Good
   # Process the data
   result = process_data()
   ```

2. **Complete all code blocks**
   ```python
   # ❌ Bad
   try:
       result = api_call()
   # Missing except block!

   # ✅ Good
   try:
       result = api_call()
   except Exception as e:
       logger.error(f"API call failed: {e}")
       raise
   ```

## Database Best Practices

### SQLAlchemy Models

1. **Base Model Pattern**
   ```python
   from api.entities.core.base import BaseModel, TenantScopedMixin

   class Project(BaseModel, TenantScopedMixin):
       """Project model with automatic timestamps and tenant scoping."""
       __tablename__ = "projects"

       name = Column(String(255), nullable=False)
       budget = Column(Numeric(15, 2), nullable=False)

       # Relationships
       tasks = relationship("Task", back_populates="project")
   ```

2. **Migration Strategy**
   - Use Alembic for database migrations
   - Never modify migration files after they've been applied
   - Test migrations on a copy of production data

### Query Optimization

1. **Use eager loading for relationships**
   ```python
   # Load project with all related data
   project = (
       db.query(Project)
       .options(
           joinedload(Project.tasks),
           joinedload(Project.team_members)
       )
       .filter(Project.id == project_id)
       .first()
   )
   ```

2. **Use pagination for large datasets**
   ```python
   from api.utils.pagination import paginate

   projects = paginate(
       db.query(Project).filter(Project.account_id == account_id),
       page=1,
       per_page=20
   )
   ```

## API Development

### FastAPI Best Practices

1. **Dependency Injection**
   ```python
   from fastapi import Depends
   from api.db.database import get_db
   from api.framework.middleware.auth import get_current_user

   @router.get("/projects/{project_id}")
   async def get_project(
       project_id: UUID,
       db: Session = Depends(get_db),
       current_user: User = Depends(get_current_user)
   ):
       """Get project by ID with proper dependency injection."""
       pass
   ```

2. **Response Models**
   ```python
   from pydantic import BaseModel, ConfigDict

   class ProjectResponse(BaseModel):
       model_config = ConfigDict(from_attributes=True)

       id: UUID
       name: str
       budget: float
       created_at: datetime
   ```

3. **Error Handling**
   ```python
   from fastapi import HTTPException

   @router.post("/projects")
   async def create_project(project: ProjectCreate, db: Session = Depends(get_db)):
       try:
           return project_service.create_project(db, project)
       except ValueError as e:
           raise HTTPException(status_code=400, detail=str(e))
       except Exception as e:
           logger.error(f"Failed to create project: {e}")
           raise HTTPException(status_code=500, detail="Internal server error")
   ```

## Testing

### Test Structure
```
tests/
├── unit/
│   ├── agents/
│   ├── services/
│   └── utils/
├── integration/
│   ├── api/
│   └── workflows/
└── e2e/
    └── scenarios/
```

### Writing Tests

1. **Unit Tests**
   ```python
   import pytest
   from unittest.mock import Mock, patch

   class TestProjectService:
       @pytest.fixture
       def mock_db(self):
           return Mock()

       def test_create_project(self, mock_db):
           """Test project creation with mocked database."""
           service = ProjectService(mock_db)
           project_data = {"name": "Test Project", "budget": 10000}

           result = service.create_project(project_data)

           assert result.name == "Test Project"
           mock_db.add.assert_called_once()
   ```

2. **Integration Tests**
   ```python
   from fastapi.testclient import TestClient

   def test_create_project_api(client: TestClient, auth_headers: dict):
       """Test project creation through API."""
       response = client.post(
           "/api/projects",
           json={"name": "Test Project", "budget": 10000},
           headers=auth_headers
       )
       assert response.status_code == 201
       assert response.json()["name"] == "Test Project"
   ```

## Error Handling

### Structured Error Responses
```python
from typing import Optional
from pydantic import BaseModel

class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
    code: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)

@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(
        status_code=400,
        content=ErrorResponse(
            error="Validation Error",
            detail=str(exc),
            code="VALIDATION_ERROR"
        ).dict()
    )
```

### Logging Best Practices
```python
import logging
from contextvars import ContextVar

request_id: ContextVar[str] = ContextVar("request_id", default="")

class RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = request_id.get()
        return True

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - [%(request_id)s] - %(message)s"
)
```

## Security

### Authentication & Authorization
1. **Always validate JWT tokens**
2. **Use role-based access control (RBAC)**
3. **Implement rate limiting**
4. **Sanitize all user inputs**

### Environment Variables
```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # Database
    database_url: str

    # Security
    secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # External Services
    openai_api_key: str
    temporal_host: str = "localhost:7233"

    class Config:
        env_file = ".env"
        case_sensitive = False

settings = Settings()
```

## Performance

### Optimization Guidelines

1. **Use async/await properly**
   ```python
   # ❌ Bad - Blocking I/O
   def get_data():
       response = requests.get("https://api.example.com/data")
       return response.json()

   # ✅ Good - Non-blocking I/O
   async def get_data():
       async with httpx.AsyncClient() as client:
           response = await client.get("https://api.example.com/data")
           return response.json()
   ```

2. **Cache expensive operations**
   ```python
   from functools import lru_cache
   from api.utils.cache import redis_cache

   @lru_cache(maxsize=100)
   def get_user_permissions(user_id: str) -> List[str]:
       """Cache user permissions in memory."""
       return db.query(Permission).filter(Permission.user_id == user_id).all()

   @redis_cache(expire=3600)
   async def get_project_stats(project_id: str) -> dict:
       """Cache project statistics in Redis for 1 hour."""
       return calculate_project_stats(project_id)
   ```

3. **Batch operations**
   ```python
   # ❌ Bad - N+1 query problem
   for project_id in project_ids:
       project = db.query(Project).filter(Project.id == project_id).first()
       process_project(project)

   # ✅ Good - Single query
   projects = db.query(Project).filter(Project.id.in_(project_ids)).all()
   for project in projects:
       process_project(project)
   ```

## Documentation

### Code Documentation
1. **Module-level docstrings**
   ```python
   """
   User authentication and authorization service.

   This module provides functionality for:
   - User authentication with JWT tokens
   - Role-based access control
   - Password hashing and verification
   - Token refresh mechanisms
   """
   ```

2. **API documentation**
   ```python
   @router.post(
       "/projects",
       response_model=ProjectResponse,
       status_code=status.HTTP_201_CREATED,
       summary="Create a new project",
       description="Create a new project with the provided details. Requires authentication."
   )
   async def create_project(
       project: ProjectCreate,
       db: Session = Depends(get_db),
       current_user: User = Depends(get_current_user)
   ) -> ProjectResponse:
       """
       Create a new project.

       - **name**: Project name (required)
       - **budget**: Project budget in USD (required)
       - **description**: Project description (optional)
       - **start_date**: Project start date (optional)

       Returns the created project with generated ID and timestamps.
       """
       pass
   ```

### README Files
Each major component should have its own README:
- `/agents/README.md` - Agent framework documentation
- `/api/README.md` - API structure and endpoints
- `/assistants/README.md` - Assistant framework guide
- `/flow/README.md` - Workflow documentation

## Development Workflow

### Git Commit Messages
Follow conventional commits:
```
feat: Add user authentication
fix: Resolve database connection timeout
docs: Update API documentation
style: Format code with Black
refactor: Simplify project service logic
test: Add unit tests for auth service
chore: Update dependencies
```

### Pull Request Template
```markdown
## Description
Brief description of changes

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Breaking change
- [ ] Documentation update

## Testing
- [ ] Unit tests pass
- [ ] Integration tests pass
- [ ] Manual testing completed

## Checklist
- [ ] Code follows style guidelines
- [ ] Self-review completed
- [ ] Comments added for complex logic
- [ ] Documentation updated
- [ ] No new warnings generated
```

## Monitoring and Debugging

### Structured Logging
```python
import structlog

logger = structlog.get_logger()

logger.info(
    "project_created",
    project_id=project.id,
    user_id=current_user.id,
    budget=project.budget,
    duration_ms=processing_time
)
```

### Health Checks
```python
@router.get("/health")
async def health_check(db: Session = Depends(get_db)):
    """Comprehensive health check."""
    checks = {
        "status": "healthy",
        "timestamp": datetime.utcnow(),
        "checks": {
            "database": check_database(db),
            "redis": check_redis(),
            "temporal": check_temporal(),
        }
    }

    if not all(check["healthy"] for check in checks["checks"].values()):
        raise HTTPException(status_code=503, detail=checks)

    return checks
```

## Continuous Improvement

1. **Regular dependency updates**
   ```bash
   pip-review --auto
   ```

2. **Code quality metrics**
   ```bash
   # Run pylint
   pylint api/

   # Check cyclomatic complexity
   radon cc api/ -a

   # Security scanning
   bandit -r api/
   ```

3. **Performance profiling**
   ```python
   from pyinstrument import Profiler

   profiler = Profiler()
   profiler.start()

   # Code to profile
   result = expensive_operation()

   profiler.stop()
   print(profiler.output_text(unicode=True, color=True))
   ```

---

Remember: Good code is not just working code, but code that others (including future you) can understand, maintain, and extend.
