# Repository Architecture

## Overview

This document clarifies the repository architecture and explains the correct usage of BaseRepository and related components.

## ✅ Correct Structure

We use the **EXISTING** BaseRepository that's already in production:

```
core_platform/
├── repositories/
│   ├── base_repository.py      # ✅ The MAIN BaseRepository (USE THIS)
│   ├── cached_repository.py    # Extension with caching
│   └── repository_factory.py   # Factory pattern for repositories
└── utils/
    └── query_builder.py         # Query building utilities
```

## ❌ What NOT to Use

- ~~`core_platform/utils/orm.py`~~ - This was a duplicate and has been removed
- Do NOT create new BaseRepository implementations

## The Existing BaseRepository

Located at: `core_platform/repositories/base_repository.py`

### Features
- ✅ Full async CRUD operations
- ✅ Soft delete support
- ✅ Pagination with `find_with_pagination()`
- ✅ Transaction management
- ✅ Eager loading relationships
- ✅ Bulk operations
- ✅ Upsert and find_or_create
- ✅ Advanced filtering and search
- ✅ Timezone-aware datetime handling

### Methods Available

#### Create Operations
- `create(**kwargs)` - Create single entity
- `create_from_dict(data)` - Create from dictionary
- `bulk_create(entities_data, batch_size=1000)` - Bulk creation

#### Read Operations
- `get_by_id(id, load_relationships=None)` - Get by ID
- `get_many_by_ids(ids, load_relationships=None)` - Get multiple by IDs
- `exists_by_id(id, include_deleted=False)` - Check existence
- `find_one(**filters)` - Find single entity
- `find_many(filters, offset, limit, order_by, load_relationships)` - Find multiple
- `find_all(offset, limit, load_relationships)` - Get all entities
- `count(**filters)` - Count entities
- `find_with_pagination(page, page_size, filters, search, search_fields, order_by)` - Paginated search

#### Update Operations
- `update_by_id(id, **kwargs)` - Update by ID
- `update_many(filters, updates)` - Bulk update

#### Delete Operations
- `delete_by_id(id, soft=True)` - Delete by ID
- `delete_many(filters, soft=True)` - Bulk delete
- `restore(id)` - Restore soft-deleted entity (newly added)

#### Advanced Operations
- `upsert(conflict_keys, **kwargs)` - Insert or update
- `find_or_create(defaults, **kwargs)` - Find or create entity
- `refresh(entity)` - Refresh from database

#### Transaction Methods
- `transaction()` - Context manager for transactions
- `commit()` - Commit transaction
- `rollback()` - Rollback transaction
- `flush()` - Flush without committing

## Usage Examples

### Basic Repository

```python
from core_platform.repositories.base_repository import BaseRepository
from core_platform.entities.core import User

class UserRepository(BaseRepository[User]):
    def __init__(self, session: AsyncSession):
        super().__init__(User, session)
    
    # Add only domain-specific methods
    async def find_by_email(self, email: str, account_id: UUID):
        return await self.find_one(email=email, account_id=account_id)
```

### With Caching

```python
from core_platform.repositories.cached_repository import CachedRepository
from core_platform.entities.core import Role

class RoleRepository(CachedRepository[Role]):
    def __init__(self, session: AsyncSession):
        # Cache for 1 hour since roles rarely change
        super().__init__(Role, session, cache_ttl=3600)
```

### Using Repository Factory

```python
from core_platform.repositories.repository_factory import RepositoryFactory

factory = RepositoryFactory(session)

# Get regular repository
user_repo = factory.get_repository(User)

# Get cached repository
role_repo = factory.get_repository(Role, cached=True, cache_ttl=3600)
```

### Pagination Example

```python
# Using the existing find_with_pagination method
items, total, pages = await user_repo.find_with_pagination(
    page=1,
    page_size=20,
    filters={"status": "ACTIVE"},
    search="john",
    search_fields=["first_name", "last_name", "email"],
    order_by=["-created_at"]  # '-' prefix for DESC
)
```

### Ordering Convention

The existing BaseRepository uses a list of strings for ordering:
- `[\"field_name\"]` for ascending
- `[\"-field_name\"]` for descending (note the '-' prefix)
- Multiple fields: `[\"status\", \"-created_at\"]`

## Migration Path

If you have repositories that don't extend BaseRepository yet:

1. Extend `BaseRepository` from `core_platform.repositories.base_repository`
2. Remove redundant CRUD methods that BaseRepository provides
3. Keep only domain-specific business logic methods
4. Update ordering to use list format: `[\"-created_at\"]` instead of `SortOrder.DESC`

## Important Notes

1. **DO NOT** create new BaseRepository implementations
2. **DO NOT** import from `core_platform/utils/orm.py` (deleted)
3. **DO** use the existing `core_platform/repositories/base_repository.py`
4. **DO** extend it for new repositories
5. **DO** use CachedRepository for frequently accessed, rarely changed data

## File Locations Summary

✅ **Use these:**
- `core_platform/repositories/base_repository.py` - Main base repository
- `core_platform/repositories/cached_repository.py` - Caching extension
- `core_platform/repositories/repository_factory.py` - Factory pattern
- `core_platform/utils/query_builder.py` - Query building utilities

❌ **Don't use:**
- ~~`core_platform/utils/orm.py`~~ - Removed (was duplicate)