# Production-Ready Patterns for SynteraIQ Engine

## Overview

This document outlines production-ready patterns for debugging, session handling, and transaction management based on lessons learned from implementing and testing the account flow.

## Table of Contents

1. [Logging and Debugging](#logging-and-debugging)
2. [Session Management](#session-management)
3. [Transaction Handling](#transaction-handling)
4. [Error Handling](#error-handling)
5. [Performance Monitoring](#performance-monitoring)
6. [Testing Strategy](#testing-strategy)

---

## Logging and Debugging

### Key Principles

1. **Every decision point must be logged**
2. **Use structured logging with context**
3. **Include timing information**
4. **Maintain request correlation**

### Implementation

```python
from core_platform.utils.logging import get_logger, log_timing, LogContext

logger = get_logger(__name__)

@log_timing("operation_name")
async def business_operation(request_id: str):
    with LogContext(request_id=request_id):
        logger.info("Starting operation", extra={'key': 'value'})
        # ... operation logic
        logger.info("Operation completed", extra={'result': 'success'})
```

### Logging Levels

- **DEBUG**: Detailed flow information (slugs generated, IDs created)
- **INFO**: Business operations (account created, user logged in)
- **WARNING**: Recoverable issues (duplicate detected, retry attempted)
- **ERROR**: Failures requiring attention (transaction failed, constraint violated)

### Request Tracking

Every request gets a unique ID for correlation:

```python
# In middleware
request_id = generate_request_id()
set_request_context(request_id=request_id)

# In logs
logger.info("Processing request", extra={'request_id': request_id})
```

---

## Session Management

### Key Principles

1. **Always use context managers**
2. **Explicit commit/rollback**
3. **Proper cleanup on errors**
4. **Never leak sessions**

### Patterns

#### Basic Session Usage

```python
async with DatabaseContext(session_factory, "operation_name") as ctx:
    # Use ctx.session for operations
    result = await repository.create(ctx.session, data)
    await ctx.commit()  # Explicit commit
```

#### With Transaction

```python
async with DatabaseContext(session_factory) as ctx:
    async with ctx.transaction("create_entities"):
        # All operations in transaction
        account = await account_repo.create(ctx.session, ...)
        user = await user_repo.create(ctx.session, ...)
    # Auto-commit on success, auto-rollback on error
    await ctx.commit()  # Commit the session
```

### Common Pitfalls to Avoid

❌ **DON'T**: Create session without cleanup
```python
# Bad - session might leak
session = AsyncSessionLocal()
await repository.create(session, data)
```

✅ **DO**: Always use context manager
```python
# Good - guaranteed cleanup
async with AsyncSessionLocal() as session:
    await repository.create(session, data)
    await session.commit()
```

---

## Transaction Handling

### Key Principles

1. **Clear transaction boundaries**
2. **All-or-nothing operations**
3. **Automatic rollback on errors**
4. **Proper nesting with savepoints**

### Patterns

#### Single Transaction

```python
async with ctx.transaction("operation_name"):
    # All operations succeed or all fail
    await repo1.create(...)
    await repo2.update(...)
    await repo3.delete(...)
# Auto-commit on success
```

#### Nested Transactions (Savepoints)

```python
async with ctx.transaction("outer"):
    await repo1.create(...)
    
    try:
        async with ctx.transaction("inner"):
            await repo2.create(...)
            # May fail independently
    except Exception:
        logger.warning("Inner transaction failed, continuing")
    
    await repo3.create(...)
# Outer transaction can still succeed
```

### Transaction Logging

Always log transaction lifecycle:

```python
logger.info(f"Starting transaction: {name}")
try:
    # ... operations
    logger.info(f"Transaction committed: {name}")
except Exception as e:
    logger.error(f"Transaction failed: {name}: {e}")
    raise
```

---

## Error Handling

### Key Principles

1. **Use specific business exceptions**
2. **Preserve error context**
3. **Log at appropriate levels**
4. **Clean up resources**

### Exception Hierarchy

```python
DatabaseException
├── TransactionException     # Transaction failures
├── DuplicateResourceException  # Unique constraint violations
└── ResourceNotFoundException   # Entity not found

ValidationException          # Business rule violations
```

### Patterns

#### Service Layer

```python
try:
    async with DatabaseContext(...) as ctx:
        # Business logic
        result = await operation(ctx.session)
        await ctx.commit()
        return result
        
except DuplicateResourceException as e:
    logger.warning(f"Duplicate detected: {e}")
    raise  # Re-raise for router to handle
    
except Exception as e:
    logger.error(f"Unexpected error: {e}", exc_info=True)
    raise DatabaseException(f"Operation failed: {e}")
```

#### Router Layer

```python
try:
    result = await service.create_account(...)
    return JSONResponse(status_code=201, content=result)
    
except DuplicateResourceException as e:
    raise HTTPException(status_code=409, detail=str(e))
    
except ValidationException as e:
    raise HTTPException(status_code=422, detail=str(e))
    
except Exception as e:
    logger.error(f"Request failed: {e}")
    raise HTTPException(status_code=500, detail="Internal error")
```

---

## Performance Monitoring

### Key Metrics

1. **Request duration**
2. **Database query count**
3. **Transaction duration**
4. **Slow query detection**

### Implementation

```python
@log_timing("operation_name")
async def operation():
    start = time.time()
    try:
        result = await do_work()
        duration = time.time() - start
        logger.info(f"Operation completed", extra={'duration_ms': int(duration * 1000)})
        return result
    except Exception as e:
        duration = time.time() - start
        logger.error(f"Operation failed after {duration:.2f}s")
        raise
```

### Slow Request Detection

```python
SLOW_THRESHOLD = 1.0  # seconds

if duration > SLOW_THRESHOLD:
    logger.warning(
        f"Slow request detected",
        extra={
            'duration_ms': int(duration * 1000),
            'path': request.url.path,
            'db_queries': query_count
        }
    )
```

---

## Testing Strategy

### Key Principles

1. **Test through API only**
2. **Use test database**
3. **Clean data between tests**
4. **Verify through responses**

### Test Pattern

```python
@pytest.mark.asyncio
async def test_create_account(client: AsyncClient):
    """Test follows: Test → Router → Service → Repository → Test DB"""
    
    # Arrange
    data = {"name": "Test Corp", "admin_email": "admin@test.com"}
    
    # Act
    response = await client.post("/api/v1/accounts", json=data)
    
    # Assert - verify through response only
    assert response.status_code == 201
    assert response.json()["account"]["name"] == data["name"]
    # NO direct database access
```

---

## Applying These Patterns

### For New Services

1. Copy `AccountServiceV2` as template
2. Use `DatabaseContext` for all operations
3. Add logging at every decision point
4. Use specific exceptions
5. Add timing decorators

### For New Endpoints

1. Extract request ID from headers
2. Pass to service methods
3. Handle specific exceptions
4. Return appropriate status codes
5. Include request ID in responses

### For Testing

1. Only test through HTTP client
2. Verify behavior through responses
3. Use test database automatically
4. Clean between tests

---

## Checklist for Production-Ready Code

- [ ] Every public method has `@log_timing` decorator
- [ ] Request ID flows through all layers
- [ ] All database operations use context managers
- [ ] Transactions have clear boundaries
- [ ] Specific exceptions for different failures
- [ ] Errors logged with full context
- [ ] Performance metrics collected
- [ ] Tests only use API endpoints
- [ ] No direct database access in tests
- [ ] Documentation for patterns used

---

## Example: Complete Flow

```python
# Router
@router.post("/accounts")
async def create_account(
    request: CreateAccountRequest,
    req: Request,
    service: AccountService = Depends()
):
    request_id = req.state.request_id
    
    try:
        account = await service.create_account(
            data=request.dict(),
            request_id=request_id
        )
        return JSONResponse(
            status_code=201,
            content={"account": account},
            headers={"X-Request-ID": request_id}
        )
    except DuplicateResourceException as e:
        raise HTTPException(409, detail=str(e))

# Service
@log_timing("create_account")
async def create_account(self, data: dict, request_id: str):
    with LogContext(request_id=request_id):
        logger.info(f"Creating account: {data['name']}")
        
        async with DatabaseContext(session_factory) as ctx:
            async with ctx.transaction("create_account"):
                account = await account_repo.create(ctx.session, data)
                logger.info(f"Account created: {account.id}")
            
            await ctx.commit()
            return account

# Test
async def test_create_account(client):
    response = await client.post("/accounts", json={...})
    assert response.status_code == 201
    assert "X-Request-ID" in response.headers
```

This ensures complete traceability, proper error handling, and production-ready quality.