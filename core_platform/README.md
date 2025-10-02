# Core Platform

The foundational layer of SynteraIQ Engine providing core business entities, data access, authentication, and shared infrastructure.

## Overview

The Core Platform serves as the backbone of the entire system, implementing:
- Domain entities and business logic
- Data persistence and repository patterns
- Authentication and authorization
- Multi-tenancy support
- Configuration management

## Architecture

```
core_platform/
├── entities/           # Domain entities and models
│   └── core/          # Core business entities
├── data_layer/        # Data access layer
│   └── core_repository/  # Repository implementations
├── auth/              # Authentication & authorization
│   ├── core/          # Core auth services
│   └── services/      # Auth-related services
├── db/                # Database management
│   ├── async_session.py  # Async database sessions
│   └── init_seed_data.py # Database initialization
└── config.py          # Platform configuration
```

## Key Components

### 1. Entities (`entities/`)

Domain models representing the core business concepts:

- **Account**: Multi-tenant account management
- **User**: User profiles and authentication
- **Role & Permission**: RBAC implementation
- **Workspace**: Organizational units within accounts
- **Configuration Tables**: Account-specific settings

[See entities README](./entities/README.md) for details.

### 2. Data Layer (`data_layer/`)

Repository pattern implementation for data access:

- **AccountRepository**: Account CRUD operations
- **UserRepository**: User management
- **WorkspaceRepository**: Workspace operations

Features:
- Async/await support
- Transaction management
- Query optimization
- Soft delete support

[See data_layer README](./data_layer/README.md) for details.

### 3. Authentication (`auth/`)

Security and authentication services:

- **Password hashing**: Secure password storage
- **Token management**: JWT token creation/validation
- **Session handling**: User session management
- **Permission checking**: RBAC authorization

[See auth README](./auth/README.md) for details.

### 4. Database (`db/`)

Database connection and session management:

- **AsyncSession**: Async SQLAlchemy sessions
- **Connection pooling**: Efficient database connections
- **Migration support**: Alembic integration
- **Health checks**: Database connectivity monitoring

## Multi-Tenancy

The platform implements account-based multi-tenancy:

```python
# All tenant-scoped entities inherit from TenantScopedMixin
class Workspace(BaseEntity, TenantScopedMixin):
    account_id = Column(UUID, ForeignKey('accounts.id'))
```

### Tenant Isolation

- Row-level security via account_id
- Automatic tenant context injection
- Cross-tenant query prevention

## Configuration

### Account Configuration Tables

Each account has associated configuration tables:

1. **AccountAIConfig**: AI assistant settings
2. **AccountSecurityConfig**: Security policies
3. **AccountIntegrationConfig**: Third-party integrations
4. **AccountComplianceConfig**: Compliance settings
5. **AccountWorkflowConfig**: Workflow automation

### Environment Configuration

```python
# config.py
class Settings:
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
```

## Usage Examples

### Creating an Account

```python
from core_platform.data_layer import AccountRepository
from core_platform.db.async_session import AsyncSessionLocal

async with AsyncSessionLocal() as session:
    repo = AccountRepository(session)
    account = await repo.create(
        name="Acme Corp",
        slug="acme-corp",
        display_name="ACME Corporation",
        account_type=AccountType.ENTERPRISE
    )
```

### User Authentication

```python
from core_platform.auth.password import verify_password, hash_password
from core_platform.auth.core.token_service import create_access_token

# Hash password for storage
hashed = hash_password("user_password")

# Verify password
is_valid = verify_password("user_password", hashed)

# Create JWT token
token = create_access_token({"sub": user.id})
```

### Repository Pattern

```python
# Get account with configurations
account = await repo.get_by_id(
    account_id,
    include_configs=True
)

# Search accounts
results = await repo.search("acme", limit=10)

# Update account
updated = await repo.update(
    account_id,
    display_name="New Name",
    settings={"theme": "dark"}
)
```

## Database Migrations

Using Alembic for schema migrations:

```bash
# Create migration
alembic revision --autogenerate -m "Add new field"

# Apply migrations
alembic upgrade head

# Rollback
alembic downgrade -1
```

## Testing

```python
# Test fixtures
from core_platform.test_fixtures import (
    create_test_account,
    create_test_user,
    create_test_workspace
)

async def test_account_creation():
    account = await create_test_account()
    assert account.slug == "test-account"
```

## Security Considerations

1. **Password Security**
   - Bcrypt hashing with salt
   - Configurable work factor
   - Password complexity validation

2. **Token Security**
   - JWT with expiration
   - Refresh token rotation
   - Secure secret key management

3. **Data Access**
   - Row-level security
   - Soft deletes for audit trail
   - Transaction isolation

## Performance Optimization

1. **Database**
   - Connection pooling
   - Async operations
   - Eager loading for relationships
   - Query optimization

2. **Caching**
   - Redis integration ready
   - Query result caching
   - Session caching

## Best Practices

1. **Entity Design**
   - Use UUIDs for primary keys
   - Include audit fields (created_at, updated_at)
   - Implement soft deletes where appropriate
   - Use appropriate mixins

2. **Repository Pattern**
   - One repository per aggregate root
   - Async/await throughout
   - Transaction boundaries
   - Error handling

3. **Security**
   - Never store plain passwords
   - Validate all inputs
   - Use parameterized queries
   - Implement rate limiting

## Dependencies

- **SQLAlchemy**: ORM and database toolkit
- **Alembic**: Database migrations
- **Pydantic**: Data validation
- **Passlib**: Password hashing
- **PyJWT**: JWT tokens
- **asyncpg**: Async PostgreSQL driver

## Contributing

When adding new core functionality:

1. Define entities in `entities/core/`
2. Create repository in `data_layer/core_repository/`
3. Add auth requirements to `auth/`
4. Update migrations with `alembic revision`
5. Add tests in `tests/core_platform/`
6. Update this documentation

## Related Documentation

- [Entities Documentation](./entities/README.md)
- [Data Layer Documentation](./data_layer/README.md)
- [Authentication Documentation](./auth/README.md)
- [Database Documentation](./db/README.md)