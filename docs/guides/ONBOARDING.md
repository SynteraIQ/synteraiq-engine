# 🚀 Welcome to SynteraIQ Engine

Welcome to the SynteraIQ Engine development team! This guide will help you get up and running quickly.

## Table of Contents
1. [Getting Started](#getting-started)
2. [Development Setup](#development-setup)
3. [Code Quality Tools](#code-quality-tools)
4. [Development Workflow](#development-workflow)
5. [Architecture Overview](#architecture-overview)
6. [Testing Guidelines](#testing-guidelines)
7. [Common Tasks](#common-tasks)
8. [Troubleshooting](#troubleshooting)
9. [Resources](#resources)

## Getting Started

### Prerequisites
- Python 3.11+ (required)
- PostgreSQL 14+
- Redis (for caching)
- Node.js 16+ (for frontend tools)
- Git

### Initial Setup

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd synteraiq-engine
   ```

2. **Create virtual environment**
   ```bash
   python3.11 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   pip install -r requirements-dev.txt
   ```

4. **Set up pre-commit hooks**
   ```bash
   pre-commit install
   ```

5. **Configure environment**
   ```bash
   cp .env.example .env
   # Edit .env with your local settings
   ```

6. **Initialize database**
   ```bash
   task db:reset
   ```

7. **Run the development server**
   ```bash
   task api:dev
   ```

## Development Setup

### IDE Configuration

#### VS Code (Recommended)
Install these extensions:
- Python
- Pylance
- Black Formatter
- isort
- Python Docstring Generator

Add to `.vscode/settings.json`:
```json
{
    "python.linting.enabled": true,
    "python.linting.flake8Enabled": true,
    "python.formatting.provider": "black",
    "python.sortImports.path": "isort",
    "editor.formatOnSave": true,
    "editor.codeActionsOnSave": {
        "source.organizeImports": true
    }
}
```

#### PyCharm
1. Set Python interpreter to `./venv/bin/python`
2. Enable Black formatter: Settings → Tools → Black
3. Enable isort: Settings → Tools → External Tools

### Database Setup

1. **Install PostgreSQL**
   ```bash
   # macOS
   brew install postgresql@14
   brew services start postgresql@14

   # Ubuntu
   sudo apt install postgresql-14
   sudo systemctl start postgresql
   ```

2. **Create database**
   ```bash
   createdb synteraiq_engine
   createdb synteraiq_engine_test
   ```

3. **Run migrations**
   ```bash
   task db:migrate
   ```

## Code Quality Tools

### Pre-commit Hooks
Our pre-commit hooks automatically run on every commit:
- **Black**: Code formatting
- **isort**: Import sorting
- **flake8**: Linting
- **mypy**: Type checking
- **bandit**: Security checks

Run manually:
```bash
pre-commit run --all-files
```

### Code Style

We follow these conventions:
- Black formatting (88 char line length)
- Google-style docstrings
- Type hints for all public functions
- Imports sorted with isort

Example:
```python
from typing import List, Optional

from sqlalchemy.orm import Session

from api.entities.core.user import User


def get_users_by_role(db: Session, role: str) -> List[User]:
    """Get all users with a specific role.

    Args:
        db: Database session
        role: Role name to filter by

    Returns:
        List of users with the specified role

    Raises:
        ValueError: If role is invalid
    """
    if not role:
        raise ValueError("Role cannot be empty")
    return db.query(User).filter(User.role == role).all()
```

### Testing

Run tests with:
```bash
# All tests
task test

# Specific test file
pytest tests/test_auth.py

# With coverage
pytest --cov=api --cov-report=html
```

Write tests for:
- All API endpoints
- Service layer methods
- Complex business logic
- Edge cases and error handling

## Development Workflow

### 1. Create Feature Branch
```bash
git checkout -b feature/your-feature-name
```

### 2. Make Changes
- Write code following our style guide
- Add/update tests
- Update documentation if needed

### 3. Run Quality Checks
```bash
# Check syntax
python scripts/validate_syntax.py

# Format code
black .
isort .

# Run tests
pytest

# Type checking
mypy api/
```

### 4. Commit Changes
```bash
git add .
git commit -m "feat: Add new feature"
```

Commit message format:
- `feat:` New feature
- `fix:` Bug fix
- `docs:` Documentation
- `style:` Formatting
- `refactor:` Code restructuring
- `test:` Tests
- `chore:` Maintenance

### 5. Push and Create PR
```bash
git push origin feature/your-feature-name
```

## Architecture Overview

```
synteraiq-engine/
├── api/              # FastAPI application
│   ├── entities/     # SQLAlchemy models
│   ├── routers/      # API endpoints
│   ├── services/     # Business logic
│   └── framework/    # Core framework (auth, middleware)
├── agents/           # AI agents for specific tasks
├── assistants/       # Conversational AI assistants
├── flow/             # Workflow definitions (Temporal)
├── platform/         # Platform services (auth, data)
└── tests/            # Test suite
```

### Key Components

1. **API Layer** (`api/`)
   - FastAPI routers handle HTTP requests
   - Services contain business logic
   - Entities define data models

2. **Agent System** (`agents/`)
   - Task-specific AI agents
   - Orchestrator manages agent execution
   - Each agent handles a specific capability

3. **Assistant System** (`assistants/`)
   - Domain-specific conversational AI
   - Finance assistants (CapEx, OpEx)
   - Extensible framework for new domains

4. **Workflow Engine** (`flow/`)
   - Temporal workflows for long-running processes
   - Approval workflows
   - Background job processing

## Common Tasks

### Adding a New API Endpoint

1. Create router in `api/routers/`
2. Add service logic in `api/services/`
3. Define schemas in `api/schemas/`
4. Write tests in `tests/`

Example:
```python
# api/routers/example.py
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.services.example_service import ExampleService

router = APIRouter(prefix="/example", tags=["Example"])

@router.get("/items")
async def get_items(db: Session = Depends(get_db)):
    service = ExampleService(db)
    return service.get_all_items()
```

### Adding a New Agent

1. Create agent class in `agents/common/`
2. Inherit from `BaseAgent`
3. Implement `process()` method
4. Register in `agents/registry.py`

### Database Migrations

```bash
# Create new migration
alembic revision -m "Add new table"

# Run migrations
task db:migrate

# Rollback
alembic downgrade -1
```

## Troubleshooting

### Common Issues

1. **Import errors after refactoring**
   ```bash
   python scripts/fix_imports.py
   ```

2. **Syntax errors**
   ```bash
   python scripts/validate_syntax.py
   python scripts/auto_fix_syntax.py
   ```

3. **Database connection issues**
   - Check PostgreSQL is running
   - Verify DATABASE_URL in .env
   - Check port 5432 is available

4. **Port already in use**
   ```bash
   lsof -i :5001
   kill <PID>
   ```

### Getting Help

1. Check existing documentation in `docs/`
2. Search issues on GitHub
3. Ask in the team Slack channel
4. Review the BEST_PRACTICES.md guide

## Resources

### Internal Documentation
- [Best Practices Guide](BEST_PRACTICES.md)
- [Architecture Documentation](docs/architecture/)
- [API Documentation](http://localhost:5001/docs)

### External Resources
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [SQLAlchemy Documentation](https://docs.sqlalchemy.org/)
- [Temporal Documentation](https://docs.temporal.io/)
- [Pydantic Documentation](https://docs.pydantic.dev/)

### Development Tools
- [Black Formatter](https://black.readthedocs.io/)
- [isort](https://pycqa.github.io/isort/)
- [mypy](https://mypy-lang.org/)
- [pytest](https://docs.pytest.org/)

## Quick Reference

### Useful Commands
```bash
# Start development server
task api:dev

# Run tests
task test

# Database operations
task db:reset      # Reset database
task db:migrate    # Run migrations
task db:init       # Initialize with sample data

# Code quality
task lint          # Run linters
task format        # Format code
task type-check    # Run mypy

# Documentation
task docs:serve    # Serve documentation locally
```

### Environment Variables
Key environment variables:
- `DATABASE_URL`: PostgreSQL connection string
- `REDIS_URL`: Redis connection string
- `SECRET_KEY`: Application secret key
- `OPENAI_API_KEY`: OpenAI API key for AI features
- `TEMPORAL_HOST`: Temporal server address

---

Welcome aboard! We're excited to have you on the team. Don't hesitate to ask questions as you get familiar with the codebase. Happy coding! 🎉
