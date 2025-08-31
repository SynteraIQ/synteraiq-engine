# Validation & Quality Assurance Summary

## Available Validation Tools

### 1. Type Safety Validation
```bash
# Full type checking with static analysis
task compile

# Detailed type checking only
task check:types

# Import validation only
task check:imports

# Run type check directly
python type_check.py
```

**What it catches:**
- Missing type annotations
- Type mismatches
- Missing await on async methods
- Wrong None comparisons
- Iterating on non-lists (ServiceResult.data)
- Bare except clauses

### 2. Architecture Validation
```bash
# Run all architecture checks
task validate:architecture

# Check circular imports only
task validate:circular

# Check entity-mapper consistency
task validate:mappers

# Run scripts directly
python scripts/circular_import_detector.py
python scripts/entity_mapper_validator.py
```

**What it catches:**
- Circular import dependencies
- Layer violation (e.g., router → repository)
- Entity fields not mapped in mappers
- Mapper accessing non-existent entity fields
- Contract fields missing from mappers

### 3. Import Validation
```bash
# Validate all imports load at startup
task validate:imports

# Run directly
python validate_imports.py
```

**What it catches:**
- Runtime imports (imports inside functions)
- Missing modules
- Import errors that only fail at runtime
- Circular import chains

## Key Architecture Rules

### Layer Dependencies (STRICT)
```
api_gateway/routers     → contracts, mappers, services
api_gateway/mappers     → contracts, entities  
api_gateway/contracts   → (no internal dependencies)
core_platform/services  → repositories, entities
core_platform/repositories → entities
core_platform/entities  → (base layer)
```

### Common Violations & Fixes

#### 1. Circular Imports
```python
# ❌ BAD - Circular dependency
# user_service.py
from .account_service import AccountService

# account_service.py  
from .user_service import UserService

# ✅ GOOD - Dependency injection
class UserService:
    def __init__(self, account_service=None):
        self.account_service = account_service

# ✅ GOOD - Late import
def get_account_service():
    from .account_service import AccountService
    return AccountService()

# ✅ GOOD - Type checking only
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .account_service import AccountService
```

#### 2. Runtime Imports
```python
# ❌ BAD - Import fails at runtime
async def process():
    from some_module import Something  # FAILS AT RUNTIME!
    
# ✅ GOOD - Import at module level
from some_module import Something

async def process():
    # Use Something here
```

#### 3. ServiceResult Iteration
```python
# ❌ BAD - ServiceResult is not iterable
for item in result:
    process(item)

# ✅ GOOD - Extract data first
if not result.success:
    raise HTTPException(500, detail=result.message)
    
for item in result.data:
    process(item)
```

#### 4. Layer Violations
```python
# ❌ BAD - Router accessing repository
@router.get("/users")
async def get_users(session: AsyncSession = Depends(get_async_session)):
    from core_platform.repositories.user import UserRepository
    repo = UserRepository(session)  # NO!
    users = await repo.list_all()   # NO!

# ✅ GOOD - Router uses service
@router.get("/users")
async def get_users(session: AsyncSession = Depends(get_async_session)):
    service = UserService(session)
    result = await service.list_users()
    if not result.success:
        raise HTTPException(500, detail=result.message)
    return result.data
```

## Validation Workflow

### During Development
```bash
# Before starting work
task validate:architecture  # Check architecture integrity

# While coding
task compile              # Type check as you code

# Before committing
task check:types          # Full type validation
task validate:circular    # No new circular imports
task validate:mappers     # Entity-mapper consistency
```

### In CI/CD Pipeline
```yaml
# .github/workflows/validate.yml
- name: Type Checking
  run: task check:types
  
- name: Import Validation
  run: task check:imports
  
- name: Architecture Validation
  run: task validate:architecture
```

### Pre-commit Hooks
```yaml
# .pre-commit-config.yaml
- id: type-check
  name: Type checking
  entry: task check:types
  language: system
  
- id: circular-imports
  name: Circular import check
  entry: task validate:circular
  language: system
```

## Quick Diagnostics

### If you see this error...

**"TypeError: 'ServiceResult' object is not iterable"**
- Check router code for missing `.data` access
- Run: `grep -r "for.*result[^.]" api_gateway/routers/`

**"ImportError: cannot import name 'X'"**
- Check for circular imports: `task validate:circular`
- Check import at module level: `task check:imports`

**"No AsyncSession found for method"**
- Remove @transactional() if method doesn't have session parameter
- Or add session: AsyncSession as first parameter

**"AttributeError: 'Entity' object has no attribute 'field'"**
- Run entity-mapper validation: `task validate:mappers`
- Check if field exists in entity definition

## Best Practices Summary

1. **Always run `task compile` before `task dev`** - Catches errors early
2. **Fix imports immediately** - Runtime imports are time bombs
3. **Follow layer dependencies** - Router → Service → Repository → Entity
4. **Type everything** - Full annotations prevent runtime errors
5. **Validate regularly** - Run `task validate:architecture` daily

## Monitoring & Metrics

Track these metrics over time:
- Number of type errors: `task check:types | grep "error:" | wc -l`
- Circular imports: `task validate:circular | grep "Cycle" | wc -l`
- Layer violations: Should be 0
- Runtime imports: Should be 0

## Resources

- `TYPE_SAFETY.md` - Detailed type safety guide
- `ARCHITECTURE_VALIDATION.md` - Full architecture validation guide
- `FIX_IMPORTS.md` - Import fixing quick reference
- `CLAUDE_CONCISE.md` - Development quick reference