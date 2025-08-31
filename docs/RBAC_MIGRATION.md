# 🔄 RBAC Service Migration Guide

## Overview

The monolithic `RbacService` has been **decomposed** into focused, single-responsibility services as part of our comprehensive authorization framework. This guide covers the migration process and new architecture.

## ✅ What Was Accomplished

### 🏗️ **New Architecture**

**Before (Monolithic):**
```
RbacService (1,230+ lines)
├── Role management
├── Permission checking
├── User-role assignments
├── Account/workspace management
├── System setup
├── API support methods
└── Cache management
```

**After (Distributed):**
```
PermissionService        - Permission checking & caching
RoleManagementService   - Role CRUD operations
UserRoleService         - User-role assignments
BaseAuthorizedService   - Authorization hooks
Authorization Middleware - FastAPI dependencies
```

### 📁 **Created Services**

1. **`PermissionService`** (`core_platform/services/auth/permission_service.py`)
   - Permission checking and resolution
   - Wildcard permission matching
   - Permission caching (5-minute TTL)
   - Batch permission checks
   - Critical permission logging

2. **`RoleManagementService`** (`core_platform/services/auth/role_management_service.py`)
   - Role CRUD operations
   - Permission assignment to roles
   - Role validation and constraints
   - System role protection

3. **`UserRoleService`** (`core_platform/services/auth/user_role_service.py`)
   - User-role assignments
   - Role scoping (global/account/workspace)
   - Role conflict detection
   - Audit trail for critical roles

4. **Enhanced Authorization Framework**
   - `BaseAuthorizedService` - Pre/post authorization hooks
   - `Authorization Middleware` - FastAPI dependencies
   - `AuthorizationChecker` - Complex authorization logic

## 🎯 **Key Benefits**

### 1. **Single Responsibility**
Each service has a focused purpose, making code easier to understand and maintain.

### 2. **Better Performance** 
- Batch permission checks reduce database queries
- Intelligent caching with TTL
- Optimized query patterns

### 3. **Enhanced Security**
- Critical permission logging
- Role conflict detection
- Audit trail for sensitive operations

### 4. **Improved Testing**
- Smaller, focused services are easier to test
- Better test isolation
- Mockable dependencies

### 5. **Framework Integration**
- Seamless integration with `BaseAuthorizedService`
- Router-level authorization dependencies
- Consistent ServiceResult patterns

## 🔄 **Migration Status**

### ✅ **Completed**
- [x] Created new focused services
- [x] Updated `BaseAuthorizedService`
- [x] Updated authorization middleware
- [x] Migrated example services and routers
- [x] Removed old `RbacService` (backed up)

### ⚠️ **Requires Manual Migration** (11 files)

Run the migration script to see current status:
```bash
python scripts/migrate_rbac_service.py
```

**Files still using old RbacService:**
1. `api_gateway/routers/core/user.py`
2. `api_gateway/routers/core/workspace.py`
3. `api_gateway/routers/finance/capex/autofill.py`
4. `api_gateway/routers/finance/capex/aop.py`
5. `api_gateway/routers/finance/capex/proposal.py`
6. `api_gateway/routers/finance/capex/approval.py`
7. `core_platform/services/core/user_service.py`
8. And others...

## 📝 **Migration Patterns**

### 1. **Import Changes**

**Before:**
```python
from core_platform.services.core.rbac_service import RbacService
```

**After:**
```python
from core_platform.services.auth.permission_service import PermissionService
from core_platform.services.auth.user_role_service import UserRoleService
```

### 2. **Service Instantiation**

**Before:**
```python
rbac_service = RbacService(
    session=session, 
    current_user_id=current_user.id
)
```

**After:**
```python
permission_service = PermissionService(session)
user_role_service = UserRoleService(session)
```

### 3. **Permission Checking**

**Before:**
```python
has_permission = await rbac_service.check_permission(
    user_id=user_id,
    permission_key="proposal.read"
)
```

**After:**
```python
result = await permission_service.check_permission(
    user_id=user_id,
    permission_key="proposal.read"
)
has_permission = result.success and result.data
```

### 4. **Role Checking**

**Before:**
```python
roles = await rbac_service.get_user_roles(user_id=user_id)
```

**After:**
```python
result = await user_role_service.get_user_roles(user_id=user_id)
roles = result.data if result.success else []
```

### 5. **Using Authorization Framework**

**Router Level (New Preferred Approach):**
```python
@router.get("/proposals")
async def list_proposals(
    _: bool = Depends(PermissionChecker("proposal.read")),
    current_user: CurrentUser = Depends(get_current_user)
):
    # Authorization already handled by dependency!
    service = CapExProposalService(session)
    return await service.list_proposals()
```

## 🚀 **Migration Steps**

### Step 1: Use New Services Directly

For simple cases, replace RbacService with focused services:

```python
# OLD
rbac = RbacService(session, current_user.id)
if await rbac.check_permission(user_id, "proposal.read"):
    # ... logic

# NEW  
permission_service = PermissionService(session)
result = await permission_service.check_permission(user_id, "proposal.read")
if result.success and result.data:
    # ... logic
```

### Step 2: Use Authorization Framework (Recommended)

For new endpoints, use the authorization framework:

```python
@router.get("/proposals")
async def list_proposals(
    _: bool = Depends(PermissionChecker("proposal.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    # No manual permission checks needed!
    service = MyAuthorizedService(session, current_user.id)
    return await service.list_proposals()
```

### Step 3: Update Service Layer

For business services, inherit from `BaseAuthorizedService`:

```python
class MyService(BaseAuthorizedService):
    RESOURCE_TYPE = "my_resource"
    PERMISSION_MAP = {
        "create_item": ["resource.create"],
        "admin_operation": ["resource.admin"]
    }
    
    @authorized_method(["resource.create"])
    async def create_item(self, data):
        # Authorization handled automatically
        return await self._create_logic(data)
```

## 🔧 **Migration Tools**

### 1. **Migration Analysis Script**
```bash
python scripts/migrate_rbac_service.py
```
Shows files that need migration and provides specific suggestions.

### 2. **Test Coverage**
Make sure to test each migrated endpoint:
```bash
# Test specific router
pytest tests/test_routers/test_proposal.py -v

# Test authorization
pytest tests/test_auth/ -v
```

## ⚠️ **Migration Considerations**

### 1. **Error Handling**
New services return `ServiceResult` - handle accordingly:
```python
result = await permission_service.check_permission(...)
if not result.success:
    # Handle error case
    logger.error(f"Permission check failed: {result.message}")
    return False
```

### 2. **Caching Behavior** 
- Old RbacService had request-scoped cache
- New PermissionService has 5-minute TTL cache
- Clear cache when roles change: `permission_service.clear_cache(user_id)`

### 3. **Method Signature Changes**
Some methods have different signatures - check documentation.

### 4. **Account/Workspace Context**
Ensure proper context is passed for multi-tenant permissions.

## 🎯 **Recommended Migration Order**

### Phase 1: Core Services ✅
- [x] Permission checking services
- [x] Authorization framework
- [x] Base service infrastructure

### Phase 2: High-Value Endpoints
1. **Start with new endpoints** - Use framework from day 1
2. **Migrate critical endpoints** - Approval, admin functions
3. **Update test coverage** - Ensure authorization works

### Phase 3: Remaining Endpoints
1. **Migrate remaining routers** - Use migration script
2. **Update documentation** - Code comments and API docs
3. **Performance testing** - Ensure no regressions

## 📚 **Additional Resources**

- [Authorization Framework Guide](./AUTHORIZATION_FRAMEWORK.md)
- [BaseAuthorizedService Examples](../core_platform/services/finance/capex/authorized_proposal_service.py)
- [Router Examples](../api_gateway/routers/finance/capex/proposal.py)
- [Migration Script](../scripts/migrate_rbac_service.py)

## 🆘 **Troubleshooting**

### Issue: "Permission service not working"
**Solution:** Check ServiceResult handling:
```python
# Wrong
has_permission = await permission_service.check_permission(...)

# Right  
result = await permission_service.check_permission(...)
has_permission = result.success and result.data
```

### Issue: "Roles not showing up"
**Solution:** Check account context:
```python
result = await user_role_service.get_user_roles(
    user_id=user_id,
    account_id=user.account_id,  # Don't forget this!
    include_inherited=True
)
```

### Issue: "Authorization framework not working"
**Solution:** Check dependency order:
```python
@router.get("/endpoint")
async def endpoint(
    # Authorization check FIRST
    _: bool = Depends(PermissionChecker("resource.read")),
    # Then other dependencies
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
```

## 🎉 **Next Steps**

1. **Run migration script** to see current status
2. **Pick one router** to migrate as a proof of concept
3. **Test thoroughly** to ensure functionality preserved
4. **Apply learnings** to remaining files
5. **Update team documentation** with new patterns

The new architecture provides much better separation of concerns, improved performance, and enhanced security. The migration effort will pay dividends in maintainability and developer experience!