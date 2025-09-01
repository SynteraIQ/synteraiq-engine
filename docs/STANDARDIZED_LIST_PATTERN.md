# Standardized List Pattern Documentation

## Overview

This document defines the **mandatory** pattern for implementing list endpoints across all routers and services in the SynteraIQ platform. All list operations MUST follow these standards to ensure consistency, maintainability, and optimal user experience.

## 🚨 ENFORCEMENT

**This pattern is ENFORCED via automated checks in `task dev`:**
- Non-compliant list endpoints will trigger warnings
- Missing pagination will cause errors
- Inconsistent response formats will be flagged

## Architecture

```
Client Request
     ↓
Router (with standard params)
     ↓
ListHandler (optional helper)
     ↓
Service (extends BaseListService)
     ↓
Repository (standard queries)
     ↓
Database
```

## 1. Router Layer Standards

### Required Imports

```python
from api_gateway.contracts.v1.common.pagination import (
    PaginationParams,
    SearchParams, 
    SortParams,
    ListResponse
)
from api_gateway.contracts.v1.finance.filters import ProposalFilters  # Entity-specific
```

### Standard Endpoint Pattern

```python
@router.get("", response_model=ListResponse[ItemResponseType])
async def list_items(
    # REQUIRED: Standard parameters
    pagination: PaginationParams = Depends(),
    search: SearchParams = Depends(),
    sort: SortParams = Depends(),
    
    # Entity-specific filters
    filters: EntityFilters = Depends(),
    
    # REQUIRED: Standard dependencies
    _: bool = Depends(PermissionChecker("entity.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> ListResponse[ItemResponseType]:
```

### Query Parameters

| Parameter | Type | Default | Validation | Description |
|-----------|------|---------|------------|-------------|
| `page` | int | 1 | 1-1000 | Page number (1-based) |
| `page_size` | int | 20 | 1-100 | Items per page |
| `search` | string | null | max 100 chars | Search term |
| `search_fields` | array | null | - | Fields to search |
| `sort_by` | string | created_at | valid field | Sort field |
| `sort_order` | string | desc | asc/desc | Sort direction |

## 2. Service Layer Standards

### Required Base Class

All services with list operations MUST extend `BaseListService`:

```python
from core_platform.services.base_list_service import BaseListService

class YourService(BaseListService[YourEntity]):
    def get_entity_class(self) -> type[YourEntity]:
        return YourEntity
    
    def get_base_query(self, account_id: UUID, workspace_id: Optional[UUID]) -> Select:
        # MUST include tenant isolation
        pass
    
    def apply_search(self, query: Select, search_term: str, search_fields: Optional[List[str]]) -> Select:
        # Implement search logic
        pass
    
    async def enrich_items(self, items: List[YourEntity], include_details: bool = False) -> List[Dict]:
        # Add computed fields, relationships
        pass
```

### Service Method Signature

```python
async def list_items(
    self,
    account_id: UUID,
    workspace_id: Optional[UUID] = None,
    
    # Pagination (REQUIRED)
    page: int = 1,
    page_size: int = 20,
    
    # Search (REQUIRED)
    search: Optional[str] = None,
    search_fields: Optional[List[str]] = None,
    
    # Sorting (REQUIRED)
    sort_by: Optional[str] = None,
    sort_order: str = "desc",
    
    # Standard filters
    created_by: Optional[UUID] = None,
    updated_by: Optional[UUID] = None,
    is_active: Optional[bool] = None,
    
    # Entity-specific filters
    **additional_filters
) -> ServiceResult[Dict[str, Any]]:
```

## 3. Response Format Standards

### Required Response Structure

```json
{
  "success": true,
  "message": "Retrieved 20 items",
  "items": [...],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total": 150,
    "total_pages": 8,
    "has_next": true,
    "has_prev": false
  },
  "filters_applied": {
    "status": "active",
    "search": "test"
  }
}
```

### Item Structure

Each item in the `items` array must include:
- All entity fields
- Computed properties
- Related entity names (not just IDs)
- Workflow progress (if applicable)

## 4. Filter Implementation

### Creating Entity-Specific Filters

```python
# api_gateway/contracts/v1/[module]/filters.py
from api_gateway.contracts.v1.common.pagination import BaseListFilters

class EntityFilters(BaseListFilters):
    status: Optional[str] = None
    category: Optional[str] = None
    # Add entity-specific filters
```

### Applying Filters in Service

```python
def apply_entity_filters(self, query: Select, **filters) -> Select:
    if filters.get('status'):
        query = query.where(Entity.status == filters['status'])
    # Apply other filters
    return query
```

## 5. Search Implementation

### Default Search Fields

Each entity should define default search fields:

```python
DEFAULT_SEARCH_FIELDS = {
    "proposals": ["name", "description", "proposal_no"],
    "projects": ["name", "code", "description"],
    "users": ["email", "full_name", "employee_id"]
}
```

### Search Query Pattern

```python
def apply_search(self, query: Select, search_term: str, search_fields: Optional[List[str]]) -> Select:
    if not search_fields:
        search_fields = DEFAULT_SEARCH_FIELDS.get(self.entity_name, ["name"])
    
    conditions = []
    for field in search_fields:
        if hasattr(self.entity_class, field):
            column = getattr(self.entity_class, field)
            conditions.append(func.lower(column).contains(search_term.lower()))
    
    if conditions:
        query = query.where(or_(*conditions))
    
    return query
```

## 6. Sorting Implementation

### Allowed Sort Fields

Define sortable fields per entity:

```python
SORTABLE_FIELDS = {
    "proposals": ["created_at", "updated_at", "amount", "priority", "status"],
    "projects": ["created_at", "name", "budget", "start_date"]
}
```

### Sort Validation

```python
def apply_sorting(self, query: Select, sort_by: str, sort_order: str) -> Select:
    if sort_by not in SORTABLE_FIELDS.get(self.entity_name, []):
        sort_by = "created_at"  # Default
    
    column = getattr(self.entity_class, sort_by)
    if sort_order == "asc":
        query = query.order_by(column.asc())
    else:
        query = query.order_by(column.desc())
    
    return query
```

## 7. Performance Optimization

### Required Optimizations

1. **Eager Loading**: Always use joinedload/selectinload for relationships
2. **Count Query**: Use separate optimized count query
3. **Index Usage**: Ensure filters use indexed columns
4. **Limit Results**: Enforce maximum page_size of 100

### Example Optimized Query

```python
# Base query with eager loading
query = select(Entity).options(
    joinedload(Entity.department),
    selectinload(Entity.attachments)
)

# Separate count query (without joins)
count_query = select(func.count(Entity.id)).where(...)
```

## 8. Migration Guide

### For Existing Routers

1. Add standard parameters:
```python
# Before
async def list_proposals(status: str = None, page: int = 1):

# After
async def list_proposals(
    pagination: PaginationParams = Depends(),
    search: SearchParams = Depends(),
    filters: ProposalFilters = Depends()
):
```

2. Update response format:
```python
# Before
return {"data": items}

# After
return ListResponse[ItemType](
    items=items,
    pagination=PaginationMeta.from_request(page, page_size, total)
)
```

### For Existing Services

1. Extend BaseListService:
```python
# Before
class ProposalService:
    async def get_proposals(self, ...):

# After
class ProposalService(BaseListService[Proposal]):
    # Implement required methods
```

2. Rename methods:
```python
# Before
async def get_proposals(...)
async def list_all_proposals(...)

# After
async def list_items(...)  # Standard name
```

## 9. Testing Requirements

### Required Test Coverage

Each list endpoint MUST have tests for:
- ✅ Pagination (first, middle, last page)
- ✅ Search (single field, multiple fields)
- ✅ Sorting (asc, desc, multiple fields)
- ✅ Filters (individual and combined)
- ✅ Empty results
- ✅ Maximum page_size enforcement
- ✅ Invalid parameters

### Example Test

```python
async def test_list_with_pagination():
    response = await client.get("/api/v1/proposals?page=2&page_size=10")
    assert response.status_code == 200
    data = response.json()
    assert data["pagination"]["page"] == 2
    assert len(data["items"]) <= 10
```

## 10. Common Mistakes to Avoid

### ❌ DON'T

1. Return raw database entities
2. Skip pagination for "small" datasets
3. Use different response formats
4. Implement custom pagination logic
5. Forget tenant isolation
6. Use synchronous database queries
7. Load all data then filter in memory

### ✅ DO

1. Always return enriched data
2. Always paginate (even for single items)
3. Use ListResponse consistently
4. Extend BaseListService
5. Filter by account_id first
6. Use async/await throughout
7. Filter in database queries

## 11. Checklist for Implementation

- [ ] Router extends standard parameters
- [ ] Service extends BaseListService
- [ ] Response uses ListResponse format
- [ ] Pagination is implemented
- [ ] Search is implemented
- [ ] Sorting is implemented
- [ ] Filters are defined
- [ ] Tenant isolation is enforced
- [ ] Eager loading is used
- [ ] Tests are written
- [ ] Documentation is updated

## 12. Enforcement and Monitoring

### Automated Checks

The following checks run automatically:

```python
# In task dev
- Check for PaginationParams in list endpoints
- Verify ListResponse return type
- Validate ServiceResult structure
- Ensure tenant isolation in queries
```

### Metrics to Track

- Average response time per page_size
- Most used search fields
- Most used sort fields
- Filter usage patterns
- Page size distribution

## Support

For questions or issues with the standardized list pattern:
1. Check this documentation
2. Review examples in `/examples/standardized_list_example.py`
3. Contact the platform team

---

**Remember**: Consistency across the platform improves developer experience and reduces bugs. Always follow these standards for list operations.