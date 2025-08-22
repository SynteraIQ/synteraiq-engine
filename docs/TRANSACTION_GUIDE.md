# Transaction Handling Framework Guide

## Quick Start

The transaction framework provides simple, reusable patterns for database operations with automatic commit/rollback.

## Basic Usage

### 1. Simple Decorator Pattern (Most Common)

```python
from core_platform.utils.transaction import transactional

@transactional()
async def create_user(session: AsyncSession, email: str):
    user = User(email=email)
    session.add(user)
    return user  # Auto-commits on success, auto-rolls back on error
```

### 2. Context Manager Pattern (More Control)

```python
from core_platform.utils.transaction import transaction

async def create_account(session: AsyncSession, data: dict):
    async with transaction(session, "create_account"):
        account = Account(**data)
        session.add(account)
        # Can do more operations
        # Auto-commits when exiting context
    return account
```

### 3. Read-Only Operations

```python
@transactional(mode=TransactionMode.READ_ONLY)
async def get_report_data(session: AsyncSession):
    # Optimized for reads, prevents accidental writes
    return await session.execute(select(Account))
```

## Common Patterns

### Pattern 1: Service Method with Transaction

```python
class AccountService:
    @transactional()
    async def create_account(self, session: AsyncSession, data: dict):
        # Check duplicate
        if await self.account_exists(session, data['name']):
            raise DuplicateResourceException()
        
        # Create account
        account = Account(**data)
        session.add(account)
        
        # Create related entities
        workspace = Workspace(account_id=account.id)
        session.add(workspace)
        
        return account  # Everything commits together
```

### Pattern 2: Complex Operation with Savepoints

```python
async def provision_account(session: AsyncSession, data: dict):
    async with transaction(session, "main"):
        # Critical operations
        account = await create_account(session, data)
        
        # Optional operations with savepoint
        try:
            async with savepoint(session, "premium"):
                await setup_premium_features(session, account)
        except Exception as e:
            logger.warning(f"Premium setup failed: {e}")
            # Main transaction continues
        
        return account  # Main transaction commits
```

### Pattern 3: Batch Operations

```python
@transactional()
async def import_users(session: AsyncSession, users: list):
    created = []
    for user_data in users:
        user = User(**user_data)
        session.add(user)
        created.append(user)
        
        # Flush periodically for large batches
        if len(created) % 100 == 0:
            await session.flush()
    
    return created  # All commit together
```

### Pattern 4: Ensuring Transaction Context

```python
@requires_transaction
async def update_balance(session: AsyncSession, account_id: UUID, amount: float):
    # This MUST be called within a transaction
    # Raises error if not
    account = await session.get(Account, account_id)
    account.balance += amount
```

## Migration Guide

### Before (Manual Transaction Management)

```python
async def create_account_old(session: AsyncSession, data: dict):
    try:
        await session.begin()
        account = Account(**data)
        session.add(account)
        await session.commit()
        return account
    except Exception as e:
        await session.rollback()
        raise
```

### After (Using Framework)

```python
@transactional()
async def create_account_new(session: AsyncSession, data: dict):
    account = Account(**data)
    session.add(account)
    return account  # That's it!
```

## Best Practices

### ✅ DO

1. **Use decorators for simple operations**
   ```python
   @transactional()
   async def simple_create(session, data):
       # Single responsibility
   ```

2. **Use context managers for complex logic**
   ```python
   async with transaction(session, "complex"):
       # Multiple steps with custom logic
   ```

3. **Name your transactions**
   ```python
   async with transaction(session, "create_invoice"):
       # Helps with debugging
   ```

4. **Use READ_ONLY for queries**
   ```python
   @transactional(mode=TransactionMode.READ_ONLY)
   async def get_data(session):
       # Optimized and safe
   ```

### ❌ DON'T

1. **Don't nest @transactional decorators**
   ```python
   # Bad - creates nested transactions unnecessarily
   @transactional()
   async def outer(session):
       await inner(session)  # inner also has @transactional
   ```

2. **Don't commit manually with decorator**
   ```python
   # Bad - decorator handles this
   @transactional()
   async def create(session):
       session.add(entity)
       await session.commit()  # Don't do this
   ```

3. **Don't catch all exceptions**
   ```python
   # Bad - prevents proper rollback
   @transactional()
   async def create(session):
       try:
           # operations
       except Exception:
           pass  # Transaction might commit bad state
   ```

## Testing

```python
@pytest.mark.asyncio
async def test_create_user():
    async with AsyncSessionLocal() as session:
        # Test with real transaction
        user = await create_user(session, "test@example.com")
        assert user.id is not None
        
        # Transaction is committed, data persists
        found = await session.get(User, user.id)
        assert found is not None
```

## Performance Tips

1. **Use READ_ONLY for queries** - Better performance
2. **Batch operations** - Reduce round trips
3. **Use flush() for IDs** - Get IDs without committing
4. **Avoid long transactions** - Hold locks shorter

## Troubleshooting

### Issue: "No session found"
**Solution**: Ensure session is passed as first argument or as `session` kwarg

### Issue: "Not in transaction"
**Solution**: Wrap calling code with `@transactional()` or `transaction()` context

### Issue: Nested transaction unexpected
**Solution**: Check if outer function already has `@transactional()`

### Issue: Transaction not committing
**Solution**: Check for exceptions being swallowed

## Summary

The transaction framework simplifies database operations:

- **Automatic commit/rollback** - No manual transaction management
- **Clear patterns** - Consistent across the codebase
- **Better debugging** - Named transactions with logging
- **Performance** - Optimized read-only mode
- **Safety** - Prevents common mistakes

Start with `@transactional()` for most operations, use context managers for complex logic, and always name your transactions for debugging.