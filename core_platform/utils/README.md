# Core Platform Utilities

Production-ready utility modules for the SynteraIQ platform.

## Available Utilities

### 🔄 `transaction.py`
**Transaction Management Framework**
- `@transactional()` decorator for automatic commit/rollback
- `transaction()` context manager for explicit control
- Support for read-only transactions
- Savepoints for nested transactions
- Unit of Work pattern

```python
from core_platform.utils.transaction import transactional

@transactional()
async def create_user(session, data):
    user = User(**data)
    session.add(user)
    return user  # Auto-commits
```

### 📊 `logging.py`
**Structured Logging with Context**
- Request ID tracking
- Performance timing decorators
- Structured log formatting
- Context propagation

```python
from core_platform.utils.logging import get_logger, log_timing

logger = get_logger(__name__)

@log_timing("operation_name")
async def business_operation():
    logger.info("Operation started")
```

### 🗄️ `database.py`
**Database Session Management**
- Session lifecycle management
- Transaction coordination
- Retry logic for transient failures
- Connection pool management

```python
from core_platform.utils.database import DatabaseContext

async with DatabaseContext(session_factory) as ctx:
    async with ctx.transaction("operation"):
        # Database operations
        await ctx.commit()
```

### 🔐 `security.py`
**Security Utilities**
- Password hashing and verification
- Token generation
- Security helpers

```python
from core_platform.utils.security import hash_password, verify_password

hashed = hash_password("plain_password")
is_valid = verify_password("plain_password", hashed)
```

### 📧 `email_service.py`
**Email Service Integration**
- Email sending utilities
- Template support
- Async email operations

```python
from core_platform.utils.email_service import send_email

await send_email(
    to="user@example.com",
    subject="Welcome",
    body="Welcome to SynteraIQ"
)
```

### 🔤 `slugify.py`
**URL-Safe String Generation**
- Convert strings to URL-safe slugs
- Handle special characters
- Ensure uniqueness

```python
from core_platform.utils.slugify import slugify

slug = slugify("My Company Name!")  # "my-company-name"
```

## Usage Guidelines

1. **Import what you need**
   ```python
   from core_platform.utils.transaction import transactional
   from core_platform.utils.logging import get_logger
   ```

2. **Use decorators for simplicity**
   ```python
   @transactional()
   @log_timing("create_account")
   async def create_account(session, data):
       # Your code
   ```

3. **Context managers for control**
   ```python
   async with transaction(session, "operation"):
       # Complex logic with explicit control
   ```

## Best Practices

✅ **DO:**
- Use structured logging with context
- Apply transaction decorators to service methods
- Name your transactions for debugging
- Use read-only mode for queries

❌ **DON'T:**
- Import utilities directly in routers (use services)
- Mix business logic with utilities
- Create circular dependencies
- Bypass these utilities for direct operations

## Documentation

- [Transaction Guide](../../docs/TRANSACTION_GUIDE.md)
- [Production Patterns](../../docs/PRODUCTION_PATTERNS.md)
- [Examples](../../docs/examples/)

## Testing

All utilities have comprehensive tests in `/tests/unit/utils/`