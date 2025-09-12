# Type Checking Guide for Development

## How to Catch Type Errors During Development

### 1. **Enable Type Checking in Your IDE**

#### VS Code / Cursor
- Install Python extension
- Set up `pyrightconfig.json` in project root:
```json
{
  "venvPath": ".",
  "venv": "venv",
  "reportMissingImports": true,
  "reportMissingTypeStubs": false,
  "reportGeneralTypeIssues": "warning",
  "reportOptionalMemberAccess": "warning",
  "pythonVersion": "3.11"
}
```

#### PyCharm
- Enable type checking in Settings → Editor → Inspections → Python → Type checker

### 2. **Use Type Hints Consistently**

```python
# ❌ BAD - No type hints
async def create_user(session, email, password):
    user = await user_service.create_user(...)
    return user

# ✅ GOOD - Clear type hints
from typing import Tuple, Optional
from core_platform.entities.core.user import User

async def create_user(
    session: AsyncSession,
    email: str,
    password: str
) -> Tuple[User, Optional[str]]:
    user, temp_password = await user_service.create_user(...)
    return user, temp_password
```

### 3. **Run Type Checking Before Commit**

Add to your pre-commit workflow:

```bash
# Install mypy
pip install mypy

# Run type checking
mypy core_platform/ api_gateway/

# Or use pyright (faster)
npm install -g pyright
pyright
```

### 4. **Common Type Issues and Solutions**

#### Issue: Tuple unpacking errors
```python
# ❌ Error: 'tuple' object has no attribute 'id'
user = await user_service.create_user(...)
user_id = user.id  # FAILS - user is a tuple!

# ✅ Fix: Unpack the tuple
user, temp_password = await user_service.create_user(...)
user_id = user.id  # Works!
```

#### Issue: Optional type access
```python
# ❌ Error: 'None' has no attribute 'id'
role = await get_role(...)
role_id = role.id  # FAILS if role is None

# ✅ Fix: Check for None
role = await get_role(...)
if role:
    role_id = role.id
```

### 5. **Use Logging to Debug Type Issues**

```python
import logging
logger = logging.getLogger(__name__)

# Debug what type you're actually getting
result = await some_service.some_method()
logger.debug(f"Result type: {type(result)}, value: {result}")

# Use isinstance to check types at runtime
if not isinstance(result, User):
    logger.error(f"Expected User, got {type(result)}")
    raise TypeError(f"Expected User, got {type(result)}")
```

### 6. **ServiceResult Pattern for Consistent Returns**

```python
from core_platform.utils.service_result import ServiceResult

class MyService:
    async def get_user(self, user_id: UUID) -> ServiceResult[User]:
        """Always returns ServiceResult with typed data"""
        try:
            user = await self.repo.get_by_id(user_id)
            return ServiceResult.success(data=user)
        except Exception as e:
            return ServiceResult.error(str(e))

# Usage - always know what you're getting
result = await service.get_user(user_id)
if result.success:
    user = result.data  # Type checker knows this is User
    print(user.email)
```

### 7. **Testing Type Contracts**

```python
# tests/test_types.py
import pytest
from typing import get_type_hints

def test_service_returns_correct_types():
    """Test that services return expected types"""
    service = UserService()
    
    # Check method signature
    hints = get_type_hints(service.create_user)
    assert hints['return'] == Tuple[User, Optional[str]]
    
    # Test actual return
    user, password = await service.create_user(...)
    assert isinstance(user, User)
    assert password is None or isinstance(password, str)
```

### 8. **Use Pydantic for API Contracts**

```python
from pydantic import BaseModel, validator

class UserResponse(BaseModel):
    id: UUID
    email: str
    first_name: str
    
    @validator('email')
    def validate_email(cls, v):
        # Validation ensures correct types
        return v.lower()

# Pydantic will catch type errors at runtime
response = UserResponse(**user_dict)  # Fails if types wrong
```

### 9. **Enable Strict Mode in Development**

```python
# config/development.py
STRICT_TYPE_CHECKING = True

# In your services
if settings.STRICT_TYPE_CHECKING:
    if not isinstance(user, User):
        raise TypeError(f"Expected User, got {type(user)}")
```

### 10. **Common Patterns to Avoid**

```python
# ❌ Returning different types
async def get_user(user_id):
    if not user_id:
        return None  # Sometimes None
    return (user, "extra")  # Sometimes tuple!

# ✅ Consistent return type
async def get_user(user_id) -> Optional[User]:
    if not user_id:
        return None
    user, _ = await fetch_user(user_id)
    return user  # Always User or None
```

## Quick Debugging Checklist

When you encounter a type error:

1. **Check the return type** - Look at the method signature
2. **Log the actual type** - `logger.debug(f"Type: {type(variable)}")`
3. **Check for tuples** - Many methods return `(object, extra_info)`
4. **Check for None** - Use `if obj:` before accessing attributes
5. **Read the error carefully** - "'tuple' object has no attribute" means unpacking needed
6. **Use IDE type checking** - Hover over variables to see inferred types
7. **Add type hints** - Makes errors visible before runtime

## Setting Up Pre-commit Hooks

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.5.1
    hooks:
      - id: mypy
        args: [--ignore-missing-imports]
        additional_dependencies: [types-all]
```

Then:
```bash
pip install pre-commit
pre-commit install
```

This will catch type errors before they're committed!