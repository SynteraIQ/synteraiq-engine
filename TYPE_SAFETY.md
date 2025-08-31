# Type Safety Guide - SynteraIQ Engine

## Type Checking Status

The project now includes comprehensive type checking integrated into the development workflow:
- **Automatic validation**: `task dev` runs type checks before starting
- **Manual check**: `python type_check.py` for detailed analysis
- **Import validation**: `python validate_imports.py` catches runtime errors at startup

## Common Type Safety Issues & Fixes

### 1. ServiceResult Iteration
```python
# ❌ WRONG - ServiceResult is not iterable
for item in result:
    process(item)

# ✅ CORRECT - Extract data first
for item in result.data:
    process(item)

# ✅ BETTER - Check success first
if not result.success:
    raise HTTPException(500, detail=result.message)
for item in result.data:
    process(item)
```

### 2. Missing Type Annotations
```python
# ❌ WRONG - Missing annotations
def process_data(data):
    return data["value"]

# ✅ CORRECT - Full annotations
def process_data(data: Dict[str, Any]) -> str:
    return data["value"]
```

### 3. Async/Await Patterns
```python
# ❌ WRONG - Missing await
result = service.get_data()  # Returns coroutine!

# ✅ CORRECT - Proper await
result = await service.get_data()
```

### 4. None Comparisons
```python
# ❌ WRONG - String comparison
if value == "None":
    return

# ✅ CORRECT - Proper None check
if value is None:
    return
```

### 5. Exception Handling
```python
# ❌ WRONG - Bare except hides errors
try:
    process()
except:
    pass

# ✅ CORRECT - Specific exception handling
try:
    process()
except ValueError as e:
    logger.error(f"Value error: {e}")
except Exception as e:
    logger.error(f"Unexpected error: {e}")
    raise
```

## Type Checking Tools

### mypy Configuration
The project uses strict mypy settings:
```toml
[tool.mypy]
python_version = "3.11"
disallow_untyped_defs = true
no_implicit_optional = true
warn_return_any = true
warn_unused_ignores = true
strict_equality = true
```

### Running Type Checks
```bash
# Full type check with all validations
task compile

# Type checking only
task check:types

# Import validation only  
task check:imports

# Common pattern checks
python type_check.py
```

## Priority Fixes Needed

### High Priority
1. **LLM Module**: Many missing type annotations in `llm/` directory
2. **Flow Module**: Enum type issues in workflow definitions
3. **Mappers**: Some optional type handling issues

### Medium Priority
1. **Return type annotations**: Add to all functions
2. **Generic types**: Use specific types instead of `Any` where possible
3. **Collection types**: Use `list[str]` instead of bare `list`

### Low Priority (False Positives)
1. **Dict[str, Any] assignments**: mypy sometimes incorrectly infers types
2. **Third-party libraries**: Missing stubs for some packages

## Best Practices

### 1. Always Type New Code
```python
from typing import Dict, List, Optional, Any, UUID
from datetime import datetime

async def create_proposal(
    data: Dict[str, Any],
    user_id: UUID,
    workspace_id: Optional[UUID] = None
) -> ServiceResult[Dict[str, Any]]:
    """Full type annotations for all parameters and return values."""
    pass
```

### 2. Use Type Guards
```python
def process_items(result: ServiceResult[Any]) -> List[str]:
    if not isinstance(result.data, list):
        raise ValueError("Expected list data")
    
    # Now mypy knows result.data is a list
    return [str(item) for item in result.data]
```

### 3. Leverage TypedDict for Complex Structures
```python
from typing import TypedDict

class ProposalData(TypedDict):
    id: UUID
    title: str
    amount: float
    status: str
    
def process_proposal(data: ProposalData) -> str:
    # Type checker knows exact structure
    return f"{data['title']}: ${data['amount']}"
```

## Integration with CI/CD

Future enhancements:
1. Add type checking to pre-commit hooks
2. Include in CI pipeline as required check
3. Generate type coverage reports
4. Auto-fix simple type issues

## Resources

- [mypy documentation](https://mypy.readthedocs.io/)
- [Python typing module](https://docs.python.org/3/library/typing.html)
- Run `task help:test` for all validation commands