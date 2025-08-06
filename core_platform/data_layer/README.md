# Data Layer

Repository pattern implementation for data access in the SynteraIQ Engine platform.

## Overview

The data layer provides a clean abstraction over database operations using the Repository pattern. It handles all data persistence, querying, and transaction management while maintaining separation of concerns between business logic and data access.

## Architecture

```
data_layer/
└── core_repository/
    ├── account_repository.py       # Account data operations (async)
    ├── account_repository_sync.py  # Account data operations (sync)
    ├── user_repository.py          # User data operations
    ├── workspace_repository.py     # Workspace data operations
    └── base_repository.py          # Base repository class
```

## Repository Pattern

### Benefits

1. **Abstraction**: Isolates domain logic from data access
2. **Testability**: Easy to mock for unit testing
3. **Flexibility**: Can switch data sources without affecting business logic
4. **Consistency**: Standardized data access patterns
5. **Transaction Management**: Centralized transaction handling

### Base Repository

All repositories inherit from a base class providing common functionality:

```python
class BaseRepository:
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_by_id(self, entity_id: UUID):
        """Get entity by ID"""
    
    async def create(self, **kwargs):
        """Create new entity"""
    
    async def update(self, entity_id: UUID, **kwargs):
        """Update entity"""
    
    async def delete(self, entity_id: UUID):
        """Delete entity"""
    
    async def list(self, skip: int = 0, limit: int = 100):
        """List entities with pagination"""
```

## Account Repository

The `AccountRepository` is the most comprehensive repository, handling account management with all related configurations.

### Features

- **CRUD Operations**: Create, Read, Update, Delete accounts
- **Configuration Management**: Handles all account config tables
- **Search**: Text search across account fields
- **Status Management**: Track account lifecycle
- **Soft Delete**: Maintains audit trail

### Usage Examples

#### Creating an Account

```python
from core_platform.data_layer.core_repository import AccountRepository
from core_platform.db.async_session import AsyncSessionLocal

async with AsyncSessionLocal() as session:
    repo = AccountRepository(session)
    
    # Create account with configurations
    account = await repo.create(
        name="Acme Corporation",
        slug="acme-corp",
        display_name="ACME Corp",
        account_type=AccountType.ENTERPRISE,
        country="USA",
        currency="USD",
        timezone="America/New_York",
        subscription_tier="enterprise"
    )
    # Automatically creates all configuration tables
```

#### Retrieving Accounts

```python
# Get by ID with configurations
account = await repo.get_by_id(account_id)

# Get by slug
account = await repo.get_by_slug("acme-corp")

# List with filters
accounts = await repo.list(
    skip=0,
    limit=20,
    filters={
        "status": AccountStatus.ACTIVE,
        "type": AccountType.ENTERPRISE,
        "country": "USA"
    }
)

# Search accounts
results = await repo.search("acme", limit=10)
```

#### Updating Accounts

```python
# Update basic fields
account = await repo.update(
    account_id,
    display_name="New Display Name",
    settings={"theme": "dark"},
    max_users=500
)

# Update status with tracking
account = await repo.update_status(
    account_id,
    status=AccountStatus.SUSPENDED,
    reason="Payment overdue"
)

# Update configurations
ai_config = await repo.update_ai_config(
    account_id,
    enabled_assistants=["capex", "opex"],
    auto_suggestions=True
)

security_config = await repo.update_security_config(
    account_id,
    mfa_required=True,
    session_timeout_minutes=60
)
```

#### Deleting Accounts

```python
# Soft delete (recommended)
success = await repo.delete(account_id)

# Hard delete (use with caution)
success = await repo.hard_delete(account_id)
```

### Advanced Queries

```python
# Count accounts
total = await repo.count(filters={"status": AccountStatus.ACTIVE})

# Check existence
exists = await repo.exists(slug="acme-corp")

# Bulk operations
accounts = await repo.bulk_create([
    {"name": "Company 1", "slug": "company-1", ...},
    {"name": "Company 2", "slug": "company-2", ...}
])
```

## User Repository (To Be Implemented)

```python
class UserRepository(BaseRepository):
    async def create(self, email: str, username: str, ...):
        """Create user with password hashing"""
    
    async def get_by_email(self, email: str):
        """Find user by email"""
    
    async def get_by_username(self, username: str):
        """Find user by username"""
    
    async def authenticate(self, email: str, password: str):
        """Authenticate user credentials"""
    
    async def update_last_login(self, user_id: UUID):
        """Update last login timestamp"""
    
    async def assign_role(self, user_id: UUID, role_id: UUID, scope: RoleScope):
        """Assign role to user"""
```

## Workspace Repository (To Be Implemented)

```python
class WorkspaceRepository(BaseRepository):
    async def create(self, account_id: UUID, name: str, ...):
        """Create workspace within account"""
    
    async def list_by_account(self, account_id: UUID):
        """List all workspaces for account"""
    
    async def add_member(self, workspace_id: UUID, user_id: UUID):
        """Add user to workspace"""
    
    async def update_budget(self, workspace_id: UUID, budget: Decimal):
        """Update workspace budget"""
```

## Transaction Management

### Automatic Transactions

Repositories handle transactions automatically:

```python
async def create(self, **kwargs):
    try:
        # Create entity
        entity = Entity(**kwargs)
        self.session.add(entity)
        
        # Create related entities
        self._create_configurations(entity.id)
        
        # Commit transaction
        await self.session.commit()
        await self.session.refresh(entity)
        
        return entity
    except Exception as e:
        await self.session.rollback()
        raise
```

### Manual Transactions

For complex operations spanning multiple repositories:

```python
async with AsyncSessionLocal() as session:
    async with session.begin():
        account_repo = AccountRepository(session)
        user_repo = UserRepository(session)
        
        # Multiple operations in single transaction
        account = await account_repo.create(...)
        user = await user_repo.create(...)
        await user_repo.assign_to_account(user.id, account.id)
        
        # Auto-commit on context exit
```

## Query Optimization

### Eager Loading

Prevent N+1 queries:

```python
from sqlalchemy.orm import selectinload

query = select(Account).options(
    selectinload(Account.workspaces),
    selectinload(Account.ai_config),
    selectinload(Account.security_config)
).where(Account.id == account_id)
```

### Pagination

Efficient pagination for large datasets:

```python
async def list(self, skip: int = 0, limit: int = 100):
    query = select(Account).offset(skip).limit(limit)
    result = await self.session.execute(query)
    return list(result.scalars().all())
```

### Indexing

Key indexes for performance:

```python
class Account(BaseEntity):
    slug = Column(String, unique=True, index=True)
    status = Column(Enum(AccountStatus), index=True)
    created_at = Column(DateTime, index=True)
```

## Error Handling

### Repository-Level

```python
async def create(self, **kwargs):
    try:
        # Operation
        ...
    except IntegrityError as e:
        if 'slug' in str(e):
            raise ValueError(f"Account with slug '{slug}' already exists")
        elif 'email' in str(e):
            raise ValueError(f"Email already registered")
        raise
    except Exception as e:
        logger.error(f"Repository error: {e}")
        raise
```

### Application-Level

```python
try:
    account = await repo.create(...)
except ValueError as e:
    # Handle business logic errors
    return {"error": str(e)}
except Exception as e:
    # Handle unexpected errors
    logger.exception("Unexpected error")
    return {"error": "Internal server error"}
```

## Testing

### Unit Tests

```python
from unittest.mock import AsyncMock, MagicMock

async def test_account_creation():
    # Mock session
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()
    
    # Test repository
    repo = AccountRepository(mock_session)
    account = await repo.create(
        name="Test",
        slug="test",
        display_name="Test Account",
        account_type=AccountType.BUSINESS
    )
    
    # Assertions
    assert mock_session.add.called
    assert mock_session.commit.called
```

### Integration Tests

```python
async def test_account_lifecycle():
    async with AsyncSessionLocal() as session:
        repo = AccountRepository(session)
        
        # Create
        account = await repo.create(...)
        assert account.id is not None
        
        # Read
        fetched = await repo.get_by_id(account.id)
        assert fetched.slug == account.slug
        
        # Update
        updated = await repo.update(account.id, display_name="New Name")
        assert updated.display_name == "New Name"
        
        # Delete
        success = await repo.delete(account.id)
        assert success
```

## Best Practices

1. **Use Async/Await**: All operations should be async for better performance
2. **Transaction Boundaries**: Keep transactions as short as possible
3. **Error Handling**: Catch and transform database errors to business errors
4. **Validation**: Validate data before repository operations
5. **Logging**: Log all critical operations
6. **Testing**: Write both unit and integration tests
7. **Documentation**: Document complex queries and business rules

## Performance Considerations

1. **Connection Pooling**: Configure appropriate pool size
2. **Query Optimization**: Use explain plans for complex queries
3. **Caching**: Implement caching for frequently accessed data
4. **Batch Operations**: Use bulk operations for multiple records
5. **Lazy Loading**: Load relationships only when needed

## Future Enhancements

1. **Caching Layer**: Redis integration for query caching
2. **Audit Logging**: Automatic audit trail for all changes
3. **Soft Delete Filters**: Global filters for soft-deleted records
4. **Query Builder**: Fluent interface for complex queries
5. **Event Sourcing**: Optional event sourcing for critical entities

## Related Documentation

- [Entities Documentation](../entities/README.md)
- [Database Documentation](../db/README.md)
- [Core Platform Documentation](../README.md)