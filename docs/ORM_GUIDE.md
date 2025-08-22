# ORM Repository Framework Guide

## Overview

The repository framework provides a consistent, reusable pattern for database operations across all repositories. It eliminates boilerplate code and ensures consistent behavior.

## Core Components

### 1. BaseRepository (`core_platform/repositories/base_repository.py`)
The foundation class providing CRUD operations, filtering, pagination, and soft delete support. **This is the existing, production-ready base repository.**

### 2. CachedRepository (`core_platform/repositories/cached_repository.py`)
Extends BaseRepository with caching capabilities for improved performance.

### 3. RepositoryFactory (`core_platform/repositories/repository_factory.py`)
Manages repository instances and dependencies.

### 4. QueryBuilder (`core_platform/utils/query_builder.py`)
Fluent interface for building complex queries with filters, sorting, and aggregations.

## Quick Start

### Basic Repository Setup

```python
from core_platform.repositories.base_repository import BaseRepository
from core_platform.entities.core import User
from sqlalchemy.ext.asyncio import AsyncSession

class UserRepository(BaseRepository[User]):
    def __init__(self, session: AsyncSession):
        super().__init__(User, session)
    
    # That's it! You get all CRUD operations for free
```

### Using the Repository

```python
# Create
user = await user_repo.create(
    email="john@example.com",
    first_name="John",
    last_name="Doe"
)

# Read
user = await user_repo.get_by_id(user_id)
users = await user_repo.find_many(
    filters={"status": "ACTIVE"},
    sort_by="created_at",
    sort_order=SortOrder.DESC,
    limit=10
)

# Update
await user_repo.update(user, first_name="Jane")

# Delete (soft delete by default)
await user_repo.delete(user)

# Restore soft-deleted
await user_repo.restore(user_id)
```

## Migration Examples

### Before: Manual Repository

```python
class OldUserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, email: str, name: str) -> User:
        user = User(email=email, name=name)
        self.session.add(user)
        await self.session.flush()
        return user
    
    async def get_by_id(self, user_id: UUID) -> Optional[User]:
        stmt = select(User).where(User.id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_all(self) -> List[User]:
        stmt = select(User)
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def update(self, user_id: UUID, **updates):
        user = await self.get_by_id(user_id)
        if user:
            for key, value in updates.items():
                setattr(user, key, value)
            await self.session.flush()
        return user
    
    async def delete(self, user_id: UUID):
        user = await self.get_by_id(user_id)
        if user:
            await self.session.delete(user)
            await self.session.flush()
```

### After: Using BaseRepository

```python
class NewUserRepository(BaseRepository[User]):
    def __init__(self, session: AsyncSession):
        super().__init__(User, session)
    
    # All CRUD operations inherited!
    # Add only custom business logic:
    
    async def find_by_email(self, email: str) -> Optional[User]:
        return await self.find_one(email=email)
    
    async def find_active_users(self) -> List[User]:
        return await self.find_many(
            filters={"status": "ACTIVE"},
            sort_by="created_at"
        )
```

## Advanced Features

### 1. Complex Filtering

```python
# Using dictionary filters - Note: existing BaseRepository uses simpler filters
# For complex filters, use find_with_pagination or custom queries
users = await user_repo.find_many(
    filters={"status": "ACTIVE"},
    order_by=["-created_at"],  # Use list with '-' prefix for DESC
    limit=20
)

# Using QueryBuilder for more complex queries
from core_platform.utils.query_builder import QueryBuilder

query = (QueryBuilder(User)
    .filter(status="ACTIVE")
    .filter_contains("email", "@example.com")
    .filter_between("created_at", start_date, end_date)
    .filter_or(
        User.role == "ADMIN",
        User.role == "SUPER_ADMIN"
    )
    .order_by("created_at", "desc")
    .paginate(page=1, size=20)
    .build())

result = await session.execute(query)
users = result.scalars().all()
```

### 2. Pagination

```python
# Simple pagination
# Using the existing find_with_pagination method
items, total_count, total_pages = await user_repo.find_with_pagination(
    page=2,
    page_size=25,
    filters={"status": "ACTIVE"},
    sort_by="created_at",
    sort_order=SortOrder.DESC
)

print(f"Page 2 of {total_pages}, {len(items)} items, Total: {total_count}")
```

### 3. Eager Loading Relations

```python
# Load user with all relations
user = await user_repo.get_by_id(
    user_id,
    load_relations=["roles", "workspaces", "account"]
)

# Now relations are loaded without N+1 queries
print(user.account.name)
for role in user.roles:
    print(role.name)
```

### 4. Soft Delete

```python
# Soft delete (default)
await user_repo.delete(user)  # Sets deleted_at timestamp

# Hard delete
await user_repo.delete(user, soft=False)  # Actually removes from DB

# Find including deleted
users = await user_repo.get_all(include_deleted=True)

# Restore deleted
restored_user = await user_repo.restore(user_id)
```

### 5. Batch Operations

```python
# Create many
users = await user_repo.create_many([
    {"email": "user1@example.com", "name": "User 1"},
    {"email": "user2@example.com", "name": "User 2"},
    {"email": "user3@example.com", "name": "User 3"}
])

# Update many
updated_count = await user_repo.update_many(
    filters={"status": "PENDING"},
    updates={"status": "ACTIVE", "verified": True}
)

# Delete many
deleted_count = await user_repo.delete_many(
    filters={"last_login": {"lt": thirty_days_ago}}
)
```

### 6. Aggregations

```python
from core_platform.utils.query_builder import AggregateBuilder

# Get statistics
stats = await (AggregateBuilder(Order, session)
    .count('id', 'total_orders')
    .sum('amount', 'total_revenue')
    .avg('amount', 'avg_order_value')
    .min('created_at', 'first_order')
    .max('created_at', 'last_order')
    .filter(status='COMPLETED')
    .execute())

print(f"Total Orders: {stats[0]['total_orders']}")
print(f"Total Revenue: ${stats[0]['total_revenue']}")
print(f"Average Order: ${stats[0]['avg_order_value']}")

# Group by customer
customer_stats = await (AggregateBuilder(Order, session)
    .count('id', 'order_count')
    .sum('amount', 'total_spent')
    .filter(status='COMPLETED')
    .group_by('customer_id')
    .execute())

for stat in customer_stats:
    print(f"Customer {stat['customer_id']}: {stat['order_count']} orders, ${stat['total_spent']}")
```

### 7. Caching

```python
from core_platform.repositories.cached_repository import CachedRepository

class CachedUserRepository(CachedRepository[User]):
    def __init__(self, session: AsyncSession):
        super().__init__(User, session, cache_ttl=300)  # 5 min cache

# First call hits DB
user = await cached_repo.get_by_id(user_id)  # DB query

# Second call uses cache
user = await cached_repo.get_by_id(user_id)  # From cache

# Clear cache when updating
await cached_repo.update(user, name="New Name")
cached_repo.clear_cache(user.id)  # Clear this user's cache

# Force bypass cache
user = await cached_repo.get_by_id(user_id, use_cache=False)
```

### 8. Repository Factory

```python
from core_platform.repositories.repository_factory import RepositoryFactory

class UnitOfWork:
    def __init__(self, session: AsyncSession):
        self.factory = RepositoryFactory(session)
        self.session = session
    
    @property
    def users(self):
        return self.factory.get_repository(User)
    
    @property
    def accounts(self):
        return self.factory.get_repository(Account, cached=True)
    
    @property
    def workspaces(self):
        return self.factory.get_repository(Workspace)
    
    async def commit(self):
        await self.session.commit()

# Usage
async with UnitOfWork(session) as uow:
    user = await uow.users.create(email="test@example.com")
    account = await uow.accounts.get_by_id(account_id)
    workspace = await uow.workspaces.create(account_id=account.id)
    await uow.commit()
```

## Real-World Examples

### Example 1: AccountRepository Migration

```python
# Before (manual implementation)
class OldAccountRepository:
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, name: str, status: str) -> Account:
        account = Account(name=name, status=status)
        self.session.add(account)
        await self.session.flush()
        return account
    
    async def get_by_slug(self, slug: str) -> Optional[Account]:
        stmt = select(Account).where(Account.slug == slug)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    # ... many more methods

# After (using BaseRepository)
class AccountRepository(BaseRepository[Account]):
    def __init__(self, session: AsyncSession):
        super().__init__(Account, session)
    
    # Only add domain-specific methods
    async def get_by_slug(self, slug: str) -> Optional[Account]:
        return await self.find_one(slug=slug)
    
    async def find_active_with_users(self) -> List[Account]:
        return await self.find_many(
            filters={"status": "ACTIVE"},
            load_relations=["users"]
        )
```

### Example 2: WorkflowRepository with Complex Queries

```python
class WorkflowRepository(BaseRepository[WorkflowDefinition]):
    def __init__(self, session: AsyncSession):
        super().__init__(WorkflowDefinition, session)
    
    async def find_by_workspace(
        self,
        workspace_id: UUID,
        include_archived: bool = False
    ) -> List[WorkflowDefinition]:
        filters = {"workspace_id": workspace_id}
        if not include_archived:
            filters["is_archived"] = False
        
        return await self.find_many(
            filters=filters,
            sort_by="created_at",
            sort_order=SortOrder.DESC
        )
    
    async def find_executable_workflows(
        self,
        entity_type: str,
        workspace_id: UUID
    ) -> List[WorkflowDefinition]:
        query = (QueryBuilder(WorkflowDefinition)
            .filter(workspace_id=workspace_id)
            .filter(entity_type=entity_type)
            .filter(is_active=True)
            .filter_soft_delete()
            .order_by("priority", "desc")
            .order_by("created_at", "asc")
            .build())
        
        result = await self.session.execute(query)
        return result.scalars().all()
```

### Example 3: Service Using Repository

```python
from core_platform.utils.transaction import transactional

class UserService:
    def __init__(self, session: AsyncSession):
        self.repo = UserRepository(session)
        self.session = session
    
    @transactional()
    async def create_user(self, data: UserCreateRequest) -> User:
        # Check duplicate
        if await self.repo.exists(email=data.email):
            raise DuplicateResourceException(f"User {data.email} exists")
        
        # Create user
        user = await self.repo.create(
            email=data.email,
            first_name=data.first_name,
            last_name=data.last_name
        )
        
        # Send welcome email (example)
        await self.send_welcome_email(user)
        
        return user
    
    async def get_users_paginated(
        self,
        page: int = 1,
        size: int = 20,
        status: Optional[str] = None
    ) -> PaginatedResponse:
        filters = {}
        if status:
            filters["status"] = status
        
        items, total, pages = await self.repo.paginate(
            page=page,
            page_size=size,
            filters=filters,
            sort_by="created_at",
            sort_order=SortOrder.DESC
        )
        
        return PaginatedResponse(
            items=items,
            page=page,
            size=size,
            total=total,
            pages=pages
        )
```

## Testing with ORM Framework

```python
import pytest
from core_platform.utils.orm import BaseRepository

@pytest.fixture
async def user_repo(session):
    return UserRepository(session)

@pytest.mark.asyncio
async def test_user_crud(user_repo):
    # Create
    user = await user_repo.create(
        email="test@example.com",
        first_name="Test"
    )
    assert user.id is not None
    
    # Read
    found = await user_repo.get_by_id(user.id)
    assert found.email == "test@example.com"
    
    # Update
    await user_repo.update(found, first_name="Updated")
    assert found.first_name == "Updated"
    
    # Delete
    await user_repo.delete(found)
    
    # Verify soft deleted
    not_found = await user_repo.get_by_id(user.id)
    assert not_found is None
    
    # Find with deleted
    with_deleted = await user_repo.get_by_id(user.id, include_deleted=True)
    assert with_deleted is not None
    assert with_deleted.deleted_at is not None
```

## Performance Considerations

### 1. Use Pagination for Large Results
```python
# Bad - loads all records
all_users = await user_repo.get_all()

# Good - loads in pages
users, total, pages = await user_repo.paginate(page=1, page_size=100)
```

### 2. Eager Load Relations to Avoid N+1
```python
# Bad - N+1 queries
users = await user_repo.get_all()
for user in users:
    print(user.account.name)  # Each access = new query

# Good - single query with join
users = await user_repo.get_all(load_relations=["account"])
for user in users:
    print(user.account.name)  # Already loaded
```

### 3. Use Caching for Frequently Accessed Data
```python
# For reference data that rarely changes
class RoleRepository(CachedRepository[Role]):
    def __init__(self, session: AsyncSession):
        super().__init__(Role, session, cache_ttl=3600)  # 1 hour cache
```

### 4. Batch Operations for Bulk Changes
```python
# Bad - multiple transactions
for data in items:
    await repo.create(**data)

# Good - single transaction
await repo.create_many(items)
```

## Common Patterns

### Pattern: Find or Create
```python
async def find_or_create_tag(name: str) -> Tag:
    tag = await tag_repo.find_one(name=name)
    if not tag:
        tag = await tag_repo.create(name=name)
    return tag
```

### Pattern: Upsert (Update or Insert)
```python
async def upsert_user(email: str, **data) -> User:
    user = await user_repo.find_one(email=email)
    if user:
        return await user_repo.update(user, **data)
    else:
        return await user_repo.create(email=email, **data)
```

### Pattern: Soft Delete with Audit
```python
async def delete_with_audit(entity_id: UUID, deleted_by: UUID, reason: str):
    entity = await repo.get_by_id(entity_id)
    if entity:
        await repo.update(entity, 
            deleted_at=datetime.utcnow(),
            deleted_by=deleted_by,
            deletion_reason=reason
        )
        await audit_repo.create(
            entity_type=entity.__class__.__name__,
            entity_id=entity_id,
            action="DELETE",
            user_id=deleted_by,
            reason=reason
        )
```

## Migration Checklist

When migrating existing repositories to use BaseRepository:

- [ ] Extend BaseRepository instead of creating from scratch
- [ ] Remove redundant CRUD methods (create, get_by_id, update, delete)
- [ ] Keep only domain-specific methods
- [ ] Update method signatures to match BaseRepository conventions
- [ ] Add proper type hints with Generic[T]
- [ ] Update tests to use new repository methods
- [ ] Consider adding caching if appropriate
- [ ] Document any custom methods

## Summary

The ORM framework provides:

- **Consistency**: Same API across all repositories
- **Less Code**: Eliminate boilerplate CRUD operations
- **Type Safety**: Full typing with generics
- **Features**: Pagination, filtering, soft delete built-in
- **Performance**: Caching, eager loading, batch operations
- **Flexibility**: Extend with custom methods as needed

Start by extending BaseRepository for new repositories, and gradually migrate existing ones. Focus on keeping repositories thin - only add domain-specific methods that can't be expressed with the base operations.