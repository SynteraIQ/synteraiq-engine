# API Response Model Pattern

## Clean Architecture for API Endpoints

### ✅ CORRECT Pattern

All API endpoints must follow this architectural pattern:

#### 1. **Contracts** (`api_gateway/contracts/v1/`)
Define all request and response models as Pydantic classes:

```python
# api_gateway/contracts/v1/health.py
from pydantic import BaseModel, Field

class HealthResponse(BaseModel):
    """Health check response model."""
    status: str = Field(..., description="Service health status")
    timestamp: str = Field(..., description="Current timestamp")
    uptime_seconds: int = Field(..., description="Service uptime")
```

#### 2. **Routers** (`api_gateway/routers/`)
Import contracts and use them as response models:

```python
# api_gateway/routers/health.py
from api_gateway.contracts.v1.health import HealthResponse

@router.get("", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now().isoformat(),
        uptime_seconds=100
    )
```

#### 3. **Mappers** (`api_gateway/mappers/`)
Transform service layer data to response contracts (when complex transformation needed):

```python
# api_gateway/mappers/finance/budget_mapper.py
class BudgetMapper:
    @staticmethod
    def to_overview_response(data: Dict[str, Any]) -> Dict[str, Any]:
        """Transform service data to response format with display values."""
        return {
            "total_budget": data["total_budget"],
            "total_budget_display": format_currency(data["total_budget"])
        }
```

### ❌ WRONG Patterns to Avoid

1. **Don't define models in routers:**
```python
# WRONG - Models should be in contracts
@router.get("/health")
async def health_check():
    class HealthResponse(BaseModel):  # NO! Move to contracts
        status: str
```

2. **Don't return Dict[str, Any]:**
```python
# WRONG - Causes Swagger to show additionalProp
@router.get("/health")
async def health_check() -> Dict[str, Any]:  # NO! Use typed response
    return {"status": "healthy"}
```

3. **Don't put business logic in mappers:**
```python
# WRONG - Mappers only transform, not calculate
class BudgetMapper:
    def calculate_budget():  # NO! This belongs in service layer
        pass
```

## Key Benefits

1. **Proper Swagger Documentation**: No `additionalProp` fields
2. **Type Safety**: Full IDE support and type checking
3. **Clean Separation**: Clear boundaries between layers
4. **Maintainability**: Easy to find and update contracts

## Quick Reference

| Component | Location | Purpose |
|-----------|----------|---------|
| Request/Response Models | `api_gateway/contracts/v1/` | Define API interface |
| Routers | `api_gateway/routers/` | Handle HTTP routing |
| Mappers | `api_gateway/mappers/` | Transform data for responses |
| Services | `core_platform/services/` | Business logic |

## Examples in Codebase

- ✅ Health endpoints: `contracts/v1/health.py` + `routers/health.py`
- ✅ Auth endpoints: `contracts/v1/core/auth.py` + `routers/core/auth.py`
- ✅ Budget endpoints: `contracts/finance/budget_contracts.py` + `routers/finance/budget/`

## Migration Checklist

When fixing an endpoint that returns `Dict[str, Any]`:

1. [ ] Create Pydantic model in appropriate contracts file
2. [ ] Import model in router
3. [ ] Add `response_model=` parameter to route decorator
4. [ ] Change return type annotation to the model
5. [ ] Return instance of the model instead of dict
6. [ ] Test Swagger documentation shows correct fields