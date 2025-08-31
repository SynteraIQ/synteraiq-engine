# Comprehensive Validation System

## Overview

SynteraIQ Engine implements a multi-layered validation system that catches errors at development time rather than runtime. This prevents common issues like "ServiceResult object is not subscriptable" from reaching production.

## Validation Layers

### 1. **Smart Validation** (`scripts/smart_validation.py`)
- **Purpose**: Validates only modified files for fast feedback
- **Runs**: Automatically before `task dev` starts
- **Checks**:
  - Type safety (mypy)
  - Import validation
  - Architecture compliance
  - ServiceResult patterns

### 2. **Type Checking** (`scripts/type_check.py`)
- **Purpose**: Ensures type safety across the codebase
- **Features**:
  - 30-second timeout to prevent hanging
  - Focuses on critical errors
  - Ignores missing imports for optional dependencies
- **Run**: `task validate:types`

### 3. **Architecture Compliance** (`scripts/check_architecture.py`)
- **Purpose**: Enforces clean architecture patterns
- **Critical Violations** (block development):
  - Direct DB operations in routers
  - Repository imports in routers
  - Service internal access from routers
  - Public repository exposure in services
- **Run**: `task check:architecture`

### 4. **ServiceResult Validation** (`scripts/check_service_results.py`)
- **Purpose**: Prevents runtime errors from improper ServiceResult handling
- **Critical Violations**:
  - Returning ServiceResult objects directly from routers
  - Not extracting data from ServiceResult
  - Missing success checks
- **Run**: `task validate:serviceresults`

### 5. **Import Validation** (`scripts/validate_imports.py`)
- **Purpose**: Ensures all imports are valid
- **Features**:
  - Dynamic module discovery
  - Skips test and migration files
  - Reports circular dependencies
- **Run**: `task validate:imports`

## Common Patterns and Fixes

### ServiceResult Pattern (CRITICAL)

**❌ WRONG - Will cause runtime error:**
```python
@router.post("/upload")
async def upload_file(...):
    service = UploadService(session)
    result = await service.upload(...)
    return result  # ERROR: Returns ServiceResult object
```

**✅ CORRECT - Proper handling:**
```python
@router.post("/upload")
async def upload_file(...):
    service = UploadService(session)
    result = await service.upload(...)
    
    # Handle ServiceResult properly
    if not result.success:
        raise HTTPException(
            status_code=400,
            detail={
                "message": result.message,
                "errors": result.errors
            }
        )
    
    # Extract and return the data
    return result.data if result.data else {}
```

### Architecture Pattern

**❌ WRONG - Violates clean architecture:**
```python
# In router file
from core_platform.repositories import SomeRepository

@router.get("/items")
async def get_items(session: AsyncSession = Depends(get_async_session)):
    repo = SomeRepository(session)  # NO! Router accessing repository
    items = await repo.get_all()
    return items
```

**✅ CORRECT - Proper layering:**
```python
# In router file
from core_platform.services import ItemService

@router.get("/items")
async def get_items(session: AsyncSession = Depends(get_async_session)):
    service = ItemService(session)
    result = await service.get_items()
    
    if not result.success:
        raise HTTPException(400, detail=result.message)
    
    return result.data
```

## Development Workflow

### 1. Pre-commit Validation
When you run `task dev`, the system automatically:
1. Checks modified files for type errors
2. Validates architecture compliance
3. Checks ServiceResult patterns
4. Validates imports

### 2. Manual Validation Commands
```bash
# Run all validations on modified files
task compile

# Run full validation on entire codebase
task validate:full

# Check specific aspects
task validate:types           # Type checking
task validate:imports         # Import validation
task validate:architecture    # Architecture compliance
task validate:serviceresults  # ServiceResult patterns
```

### 3. Fix Common Issues

#### "ServiceResult object is not subscriptable"
This runtime error occurs when a router returns a ServiceResult directly:
1. Run `task validate:serviceresults` to find violations
2. Fix by extracting data: `return result.data`
3. Always check `result.success` first

#### "No repository access from routers"
This architecture violation prevents tight coupling:
1. Run `task check:architecture` to find violations
2. Move repository calls to service layer
3. Router should only call service methods

#### Type errors
1. Run `task validate:types` to find issues
2. Add proper type hints
3. Handle None values with Optional types

## Validation Rules Summary

### Critical (Block Development)
- ❌ ServiceResult returned directly from router
- ❌ Repository imported in router
- ❌ Direct DB operations in router
- ❌ Service internals exposed (public repos)
- ❌ Missing type hints for public methods

### Warnings (Should Fix)
- ⚠️ Missing result.success check
- ⚠️ Missing docstrings
- ⚠️ Unused imports
- ⚠️ Complex cyclomatic complexity

## Adding New Validations

To add a new validation check:

1. Create a script in `scripts/` directory
2. Follow the pattern of existing validators
3. Return exit code 0 for success, 1 for failure
4. Add to `smart_validation.py` for incremental checking
5. Add a task in `Taskfile.yml`

Example:
```python
#!/usr/bin/env python3
"""New validation check"""

def check_something(file_path):
    violations = []
    # Check logic here
    return violations

def main():
    violations = check_all_files()
    if violations:
        print(f"❌ Found {len(violations)} violations")
        return 1
    print("✅ All checks passed")
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

## Performance Optimization

### Smart Validation
- Uses git history to check only modified files
- Caches last validated commit in `.last_validated_commit`
- Runs in parallel where possible
- Timeout limits prevent hanging

### Incremental Checking
```bash
# Force full validation
rm .last_validated_commit
task compile

# Check specific files
python scripts/check_service_results.py path/to/file.py
```

## Troubleshooting

### Validation hangs
- Type checking has 30-second timeout
- Kill hanging processes: `pkill -f mypy`
- Check for infinite loops in code

### False positives
- ServiceResult validator improved to reduce false positives
- Check if 'result' is actually a local dict, not ServiceResult
- Architecture checker excludes test files

### Performance issues
- Use smart validation for development
- Run full validation in CI/CD only
- Cache validation results

## Best Practices

1. **Always handle ServiceResult properly**
   - Check success before using data
   - Extract data before returning
   - Never return ServiceResult directly

2. **Follow layered architecture**
   - Router → Service → Repository → Entity
   - Never skip layers
   - Keep business logic in services

3. **Type everything**
   - Add type hints to all public methods
   - Use Optional for nullable values
   - Return types prevent surprises

4. **Run validation frequently**
   - Before committing code
   - After major refactoring
   - When adding new features

## Integration with CI/CD

Add to your CI pipeline:
```yaml
- name: Run validations
  run: |
    task validate:full
    task check:architecture
    task validate:serviceresults
```

## Summary

This comprehensive validation system catches errors early:
- **Type errors**: Caught by mypy
- **Import errors**: Caught by import validator
- **Architecture violations**: Caught by architecture checker
- **ServiceResult errors**: Caught by pattern validator
- **All integrated**: Into development workflow

Result: Fewer runtime errors, better code quality, faster development.