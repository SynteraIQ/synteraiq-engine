# API Module

## Overview
The API module contains the FastAPI application and all related components for the SynteraIQ platform's REST API.

## Quick Start

```bash
# Run the API
uvicorn api.main:app --reload --port 8000

# Run with custom settings
uvicorn api.main:app --host 0.0.0.0 --port 8080
```

## Structure

See [STRUCTURE.md](./STRUCTURE.md) for the complete folder organization.

### Key Components

- **FastAPI App** (`main.py`) - Main application entry point
- **Routers** - API endpoint definitions
- **Services** - Business logic and CRUD operations
- **Entities** - SQLAlchemy database models
- **Schemas** - Pydantic validation models
- **Core** - Authentication, middleware, exceptions
- **Utils** - Shared utilities and helpers

## Development Guidelines

1. **Thin Routers** - Keep routers focused on HTTP concerns
2. **Rich Services** - Put business logic in services
3. **Clear Separation** - Entities for DB, Schemas for API
4. **Dependency Injection** - Use FastAPI's DI system
5. **Type Safety** - Use type hints everywhere

## API Documentation

When running, visit:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Configuration

Environment variables:
```env
DATABASE_URL=postgresql://user:pass@localhost/db
JWT_SECRET_KEY=your-secret-key
REDIS_URL=redis://localhost:6379
```

## Testing

```bash
# Run tests
pytest api/tests/

# With coverage
pytest --cov=api api/tests/
```
