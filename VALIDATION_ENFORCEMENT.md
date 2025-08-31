# Validation Enforcement in task dev

## Overview
`task dev` runs comprehensive validation checks before starting the development server.
Critical violations **BLOCK** server startup, while warnings are informational.

## 🚨 BLOCKING Violations (Server Won't Start)

### 1. Type Errors (validate:types)
**What blocks:**
- Mypy type checking errors (incompatible types, missing annotations on critical paths)

**What warns but doesn't block:**
- Missing return type annotations (non-critical)
- Common Python patterns (bare except, etc.)
- Missing function signatures

### 2. Import Errors (validate:imports)
**What blocks:**
- Failed imports that would cause runtime errors
- Missing modules or packages
- Circular import dependencies that break initialization

**What warns but doesn't block:**
- Runtime imports (imports inside functions)
- Import organization issues

### 3. Architecture Violations (validate:architecture)
**What blocks:**
- **Router violations:**
  - Direct database operations (`session.commit()`, `select()`, etc.)
  - Repository imports in routers
  - Accessing service internals (`service._repo`, `service.repo`)
  - Starlette Response parameters (causes FastAPI runtime errors)
  
- **Service violations:**
  - Public repository properties (should be private with `_`)
  - Returning raw dicts/lists instead of ServiceResult (critical methods)
  - Raising exceptions instead of returning ServiceResult.error_result
  
- **Repository violations:**
  - Importing from routers or services (layering violation)
  - Raising HTTP exceptions instead of business exceptions
  
- **Entity violations:**
  - Business logic in entities (complex calculations)
  - Async operations in entities
  - Importing services or repositories

**What warns but doesn't block:**
- Missing docstrings on public methods
- Missing return type annotations on non-critical methods

## Command Flow

```bash
task dev
  ├── services:up (Start Docker containers)
  ├── compile (Run all validations)
  │   ├── validate:types (Block on mypy errors)
  │   ├── validate:imports (Block on failed imports)
  │   └── validate:architecture (Block on architecture violations)
  └── run_api_gateway.py (Only runs if all validations pass)
```

## Exit Codes

- **0**: All checks passed or only warnings found
- **1**: Critical violations found - development blocked

## How to Fix Violations

### Type Errors
```bash
task check:types  # See all type issues
# Fix the errors shown, focusing on mypy errors first
```

### Import Errors
```bash
task check:imports  # See all import issues
# Fix missing imports, circular dependencies
```

### Architecture Violations
```bash
task check:architecture  # See all violations with details
python3 scripts/check_architecture.py --critical  # See only blocking violations
```

## Examples of Blocking Violations

### ❌ Router with DB operation (BLOCKS)
```python
@router.post("/items")
async def create_item(session: AsyncSession):
    await session.commit()  # BLOCKS: Direct DB operation
```

### ❌ Router with Response parameter (BLOCKS)
```python
@router.get("/data")
async def get_data(response: Optional[Response] = None):  # BLOCKS: FastAPI error
    return {"data": []}
```

### ❌ Service with public repository (BLOCKS)
```python
class MyService:
    def __init__(self):
        self.repo = MyRepository()  # BLOCKS: Should be self._repo
```

### ✅ Correct patterns
```python
# Router delegates to service
@router.post("/items")
async def create_item(session: AsyncSession):
    service = ItemService(session)
    return await service.create_item(...)

# Service with private repository
class ItemService:
    def __init__(self):
        self._repo = ItemRepository()  # Private property
        
    async def create_item(self, data):
        return ServiceResult.success_result(...)
```

## Summary

The validation chain ensures:
1. **Type safety** - No runtime type errors
2. **Import integrity** - All imports work at startup
3. **Architecture compliance** - Clean layered architecture
4. **Runtime stability** - No FastAPI parameter errors

All critical violations must be fixed before the development server will start.
This catches errors at compile time that would otherwise fail at runtime.