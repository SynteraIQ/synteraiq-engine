# API Structure - LOCKED

## Overview
This document defines the locked folder structure for the `/api` directory. All API-related code must follow this organization.

## Directory Structure

```
api/
├── config/              # Configuration files
│   ├── config.py       # App configuration
│   ├── oauth.py        # OAuth settings
│   └── upload_schemas.py # Upload schemas
│
├── core/               # Core infrastructure (ESSENTIAL)
│   ├── auth/          # Authentication system
│   ├── exceptions/    # Custom exceptions
│   ├── middleware/    # Request middleware
│   └── validators/    # Core validators
│
├── db/                # Database layer
│   ├── database.py    # Database connection
│   ├── init_db.py     # DB initialization
│   └── migrate.py     # Migration logic
│
├── entities/          # SQLAlchemy models (DB tables)
│   ├── core/         # Core entities (user, org, etc)
│   ├── domains/      # Domain entities (capex, opex)
│   └── integrations/ # Integration entities
│
├── routers/          # API endpoints (Controllers)
│   ├── agents/       # Agent endpoints
│   ├── assistants/   # Assistant endpoints
│   ├── core/         # Core endpoints (auth, health)
│   ├── domains/      # Domain endpoints
│   └── integrations/ # Integration endpoints
│
├── schemas/          # Pydantic models (Request/Response)
│   ├── core/         # Core schemas
│   ├── domains/      # Domain schemas
│   └── integrations/ # Integration schemas
│
├── services/         # Business logic & CRUD
│   ├── agents/       # Agent services
│   ├── core/         # Core services
│   ├── domains/      # Domain services
│   └── integrations/ # Integration services
│
├── utils/            # Helper utilities
│   ├── cache.py      # Caching helpers
│   ├── pagination.py # Pagination logic
│   ├── rate_limiting.py # Rate limiting
│   └── validation.py # Validation helpers
│
├── main.py           # FastAPI application
└── dependencies.py   # Dependency injection
```

## Folder Purposes

### 1. **config/** - Application Configuration
All configuration files, settings, and environment-specific configs.

### 2. **core/** - Essential Infrastructure
Critical components that the API cannot function without:
- Authentication & authorization
- Error handling
- Request processing middleware
- Core validation logic

### 3. **db/** - Database Layer
Database connection, session management, and migrations.

### 4. **entities/** - Database Models
SQLAlchemy ORM models representing database tables.
Organized by: core, domains, integrations.

### 5. **routers/** - API Endpoints
FastAPI routers defining REST endpoints.
One router file per resource/domain.

### 6. **schemas/** - Data Transfer Objects
Pydantic models for request/response validation.
Mirrors the entities structure.

### 7. **services/** - Business Logic
All business logic, CRUD operations, and complex workflows.
Services should be domain-focused and reusable.

### 8. **utils/** - Shared Utilities
Reusable helper functions and utilities.
Should not contain business logic.

## Rules

1. **No business logic in routers** - Keep routers thin
2. **All DB queries in services** - Not in routers
3. **Entities = Database, Schemas = API** - Clear separation
4. **Services handle transactions** - Atomic operations
5. **Utils are stateless** - No side effects

## Import Examples

```python
# From routers
from api.routers.domains.capex import router as capex_router

# From services
from api.services.domains.capex import CapExService

# From entities
from api.entities.domains.capex import CapEx

# From schemas
from api.schemas.domains.capex import CapExCreate, CapExResponse

# From core
from api.core.auth import get_current_user
from api.core.exceptions import NotFoundError

# From utils
from api.utils.pagination import paginate
from api.utils.cache import cache_result
```

## Adding New Features

When adding new features:
1. Determine if it's core, domain, or integration
2. Add entities if new DB tables needed
3. Add schemas for API contracts
4. Implement service with business logic
5. Create router with endpoints
6. Add to main.py if new router

This structure is now LOCKED for consistency.
