# Architecture Rules - NEVER VIOLATE

**These are ABSOLUTE rules. No exceptions!**

---

## 🚫 NEVER DO THIS

### 1. Router NEVER talks to Database/Repository

**❌ WRONG:**
```python
@router.get("/items")
async def get_items(session: AsyncSession = Depends(get_async_session)):
    # WRONG! Router doing DB query
    stmt = select(Item).where(Item.status == 'active')
    result = await session.execute(stmt)
    items = result.scalars().all()
    return items
```

**✅ CORRECT:**
```python
@router.get("/items")
async def get_items(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    handler = ServiceHandler(session, current_user)
    
    # Delegate to service layer
    service_result = await handler.execute_service(
        service_class=ItemService,
        method_name="get_active_items"
    )
    
    if not service_result.success:
        handler.error_response(message=service_result.message)
    
    return handler.success_response(data=service_result.data)
```

### 2. Router NEVER calls session.commit()

**❌ WRONG:**
```python
@router.post("/items")
async def create_item(session: AsyncSession = Depends(get_async_session)):
    item = Item(name="test")
    session.add(item)
    await session.commit()  # WRONG! Router managing transactions
    return item
```

**✅ CORRECT:**
```python
@router.post("/items")
async def create_item(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    handler = ServiceHandler(session, current_user)
    
    # ServiceHandler manages commit/rollback
    service_result = await handler.execute_service(
        service_class=ItemService,
        method_name="create_item",
        name="test"
    )
    
    return handler.success_response(data=service_result.data)
```

### 3. Router NEVER imports Entity classes for queries

**❌ WRONG:**
```python
@router.get("/items")
async def get_items(session: AsyncSession = Depends(get_async_session)):
    from core_platform.entities import Item  # WRONG!
    stmt = select(Item)  # WRONG!
    ...
```

**✅ CORRECT:**
```python
@router.get("/items")
async def get_items(...):
    # No entity imports!
    # No select() statements!
    # Only ServiceHandler and service calls!
    service_result = await handler.execute_service(...)
```

### 4. Router NEVER imports Repository classes

**❌ WRONG:**
```python
@router.get("/items")
async def get_items(session: AsyncSession = Depends(get_async_session)):
    from core_platform.repositories import ItemRepository  # WRONG!
    repo = ItemRepository(session)  # WRONG!
    items = await repo.find_all()  # WRONG!
```

**✅ CORRECT:**
```python
# Service layer uses repositories
class ItemService:
    def __init__(self, session: AsyncSession):
        self.repo = ItemRepository(session)
    
    async def get_all_items(self):
        return await self.repo.find_all()
```

---

## ✅ ALWAYS DO THIS

### Router Layer Responsibilities

**ONLY:**
1. HTTP request/response handling
2. Permission checks (`PermissionChecker`)
3. Dependency injection (`Depends`)
4. Call `ServiceHandler.execute_service()`
5. Transform response format (if needed)

**Example Template:**
```python
@router.post("/resource", summary="Create resource")
async def create_resource(
    request_body: ResourceCreate,
    _: bool = Depends(PermissionChecker("resource.create")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Create a new resource.
    
    Requires permission: resource.create
    
    Note: Service layer handles all business logic and transactions.
    """
    handler = ServiceHandler(session, current_user)
    
    # All business logic in service
    service_result = await handler.execute_service(
        service_class=ResourceService,
        method_name="create_resource",
        **request_body.model_dump()
    )
    
    # Handle errors
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "CREATE_ERROR"
        )
    
    # Transform if needed
    resource = service_result.data
    response_data = {
        "id": str(resource.id),
        "name": resource.name,
        # ... more fields
    }
    
    return handler.success_response(
        data=response_data,
        message="Resource created successfully"
    )
```

### Service Layer Responsibilities

**ONLY:**
1. Business logic
2. Validation
3. Call repositories for data operations
4. Return `ServiceResult` (for methods called via ServiceHandler)
5. Transaction boundaries defined here

**Example:**
```python
class ResourceService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = ResourceRepository(session)
    
    async def create_resource(self, name: str) -> Resource:
        # Validation
        if not name:
            raise ValidationException("Name is required")
        
        # Business logic
        resource = await self.repo.create(name=name)
        
        # More business logic...
        
        return resource
```

### ServiceHandler Responsibilities

**ONLY:**
1. Execute service method
2. Automatic transaction commit on success
3. Automatic rollback on error
4. Consistent error responses
5. Logging

**DO NOT modify ServiceHandler!**

---

## 🏗️ Clean Architecture Layers

```
┌─────────────────────────────────────────────┐
│  Router Layer (HTTP)                        │
│  - FastAPI endpoints                        │
│  - Permission checks                        │
│  - Request/Response transformation          │
│  - NO database, NO business logic           │
└──────────────────┬──────────────────────────┘
                   │ calls
                   ▼
┌─────────────────────────────────────────────┐
│  ServiceHandler (Transaction Management)    │
│  - execute_service()                        │
│  - Automatic commit/rollback                │
│  - Error handling                           │
│  - DO NOT modify this!                      │
└──────────────────┬──────────────────────────┘
                   │ delegates to
                   ▼
┌─────────────────────────────────────────────┐
│  Service Layer (Business Logic)             │
│  - Validation                               │
│  - Business rules                           │
│  - Orchestration                            │
│  - Calls repositories                       │
└──────────────────┬──────────────────────────┘
                   │ uses
                   ▼
┌─────────────────────────────────────────────┐
│  Repository Layer (Data Access)             │
│  - CRUD operations                          │
│  - Query building                           │
│  - NO business logic                        │
└──────────────────┬──────────────────────────┘
                   │ queries
                   ▼
┌─────────────────────────────────────────────┐
│  Database                                   │
└─────────────────────────────────────────────┘
```

---

## 🔍 Code Review Checklist

Before committing, check:

- [ ] Router only has HTTP handling?
- [ ] No `select()` in router?
- [ ] No `session.commit()` in router?
- [ ] No entity imports in router?
- [ ] No repository imports in router?
- [ ] Using `ServiceHandler.execute_service()`?
- [ ] Service returns proper data?
- [ ] Business logic in service, not router?
- [ ] Transactions managed by ServiceHandler?

**If ANY is violated → REFACTOR!**

---

## 📝 Common Violations & Fixes

### Violation 1: Router doing query

**Problem:**
```python
@router.get("/items")
async def get_items(session: AsyncSession = Depends(get_async_session)):
    stmt = select(Item).where(Item.status == 'active')
    result = await session.execute(stmt)
    return result.scalars().all()
```

**Fix:**
1. Add service method: `ItemService.get_active_items()`
2. Router calls via ServiceHandler
3. Service does the query

### Violation 2: Router calling repository

**Problem:**
```python
@router.get("/items")
async def get_items(session: AsyncSession = Depends(get_async_session)):
    repo = ItemRepository(session)
    return await repo.find_all()
```

**Fix:**
1. Service already has repository
2. Router calls service via ServiceHandler
3. Remove repository import from router

### Violation 3: Router managing transactions

**Problem:**
```python
@router.post("/items")
async def create_item(session: AsyncSession = Depends(get_async_session)):
    item = Item(name="test")
    session.add(item)
    await session.commit()
    return item
```

**Fix:**
1. Remove `session.commit()`
2. Use ServiceHandler which manages transactions
3. Service does the creation

---

## 💡 Why These Rules Matter

**Maintainability:**
- Clear separation of concerns
- Easy to test each layer independently
- Changes don't ripple across layers

**Reusability:**
- Service methods can be called from multiple routers
- Business logic not tied to HTTP

**Transaction Safety:**
- ServiceHandler ensures proper commit/rollback
- No half-committed transactions
- Consistent error handling

**Code Quality:**
- Routers stay thin (just HTTP handling)
- Services contain all business logic
- Repositories focus on data access

---

## 🚀 Summary

**Router = HTTP only**
- ✅ `PermissionChecker`
- ✅ `ServiceHandler.execute_service()`
- ✅ Transform response
- ❌ NO database
- ❌ NO transactions
- ❌ NO business logic

**Service = Business logic only**
- ✅ Validation
- ✅ Business rules
- ✅ Call repositories
- ✅ Return data
- ❌ NO HTTP handling

**Follow these rules ALWAYS!** 🎯

