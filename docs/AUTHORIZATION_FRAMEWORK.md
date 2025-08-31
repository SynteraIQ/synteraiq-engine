# 🔐 Authorization Framework Documentation

## Overview

This document describes the comprehensive authorization framework implemented for the SynteraIQ Engine, providing consistent, maintainable, and secure permission checking across all services and API endpoints.

## Architecture Components

### 1. **BaseAuthorizedService** (`core_platform/services/base_authorized_service.py`)

Base service class with built-in RBAC authorization hooks.

**Key Features:**
- Pre-call authorization hooks
- Post-call audit hooks
- Resource-level permission checking
- Cached permission evaluation
- Flexible authorization policies

**Usage Example:**
```python
class AuthorizedCapExProposalService(BaseAuthorizedService):
    RESOURCE_TYPE = "proposal"
    
    PERMISSION_MAP = {
        "create_proposal": ["proposal.create"],
        "update_proposal": ["proposal.update"],
        "approve_proposal": ["proposal.approve"]
    }
    
    @authorized_method(["proposal.create"])
    async def create_proposal(self, data: Dict[str, Any]):
        # Authorization handled by decorator
        return await self.proposal_service.create(data)
```

### 2. **Authorization Middleware** (`api_gateway/middleware/authorization.py`)

FastAPI dependencies and decorators for endpoint authorization.

**Components:**
- `PermissionChecker`: Check specific permissions
- `RoleChecker`: Check user roles
- `ResourceOwnerChecker`: Check resource ownership
- `AuthorizationChecker`: Complex authorization logic
- Decorators: `@require_permission`, `@require_any_permission`

**Usage Examples:**

#### Simple Permission Check
```python
@router.get("/proposals")
async def list_proposals(
    _: bool = Depends(PermissionChecker("proposal.read")),
    current_user: CurrentUser = Depends(get_current_user)
):
    # User has proposal.read permission
    ...
```

#### Role-Based Check
```python
@router.post("/admin/bulk-update")
async def bulk_update(
    _: bool = Depends(RequireAdmin),
    current_user: CurrentUser = Depends(get_current_user)
):
    # User has admin role
    ...
```

#### Complex Authorization
```python
@router.post("/reassign")
async def reassign(
    _: bool = Depends(
        AuthorizationChecker(
            permissions=["workflow.reassign"],
            roles=["manager"],
            require_any=False  # AND logic
        )
    )
):
    # User has reassign permission AND manager role
    ...
```

## Authorization Patterns

### 1. **Service-Level Authorization**

Services inherit from `BaseAuthorizedService` to get automatic authorization:

```python
class MyAuthorizedService(BaseAuthorizedService):
    RESOURCE_TYPE = "my_resource"
    ENFORCE_AUTHORIZATION = True
    
    PERMISSION_MAP = {
        "sensitive_operation": ["resource.admin", "resource.sensitive"]
    }
    
    async def check_resource_permission(self, auth_context):
        # Custom resource-level checks
        if resource.owner_id == auth_context.user_id:
            return ServiceResult.success_result()
        ...
```

### 2. **Router-Level Authorization**

Three approaches for router authorization:

#### Dependency Injection
```python
@router.get("/endpoint")
async def endpoint(
    _: bool = Depends(PermissionChecker("permission.key"))
):
    ...
```

#### Decorator Pattern
```python
@router.get("/endpoint")
@require_permission("permission.key")
async def endpoint(...):
    ...
```

#### Manual Check
```python
@router.get("/endpoint")
async def endpoint(session: AsyncSession, current_user: CurrentUser):
    rbac = RbacService(session, current_user.id)
    if not await rbac.check_permission(...):
        raise HTTPException(403)
    ...
```

### 3. **Resource-Level Authorization**

For operations on specific resources:

```python
auth_context = AuthorizationContext(
    user_id=current_user.id,
    resource_id=proposal_id,
    resource_type="proposal",
    action="update"
)

# Service checks:
# 1. User has general permission
# 2. User owns resource OR has admin permission
# 3. Specific field-level permissions
```

## Permission Hierarchy

### Standard Permissions Pattern
```
resource.create    - Create new resources
resource.read      - View resources
resource.update    - Modify resources
resource.delete    - Remove resources
resource.approve   - Approve/reject resources
resource.export    - Export data
resource.admin     - Full admin access
```

### Example: Proposal Permissions
```
proposal.create         - Create proposals
proposal.read          - View proposals
proposal.update        - Edit proposals
proposal.delete        - Delete proposals
proposal.submit        - Submit for approval
proposal.approve       - Approve/reject
proposal.withdraw      - Withdraw from workflow
proposal.export        - Export to Excel/CSV
proposal.bulk_update   - Bulk operations
proposal.admin         - Override all checks
```

## Implementation Guidelines

### 1. **Service Implementation**

```python
class MyService(BaseAuthorizedService):
    RESOURCE_TYPE = "my_resource"
    
    # Define permission mappings
    PERMISSION_MAP = {
        "create_resource": ["resource.create"],
        "admin_operation": ["resource.admin"]
    }
    
    # Override for custom resource checks
    async def check_resource_permission(self, auth_context):
        # Check ownership, workspace, etc.
        ...
    
    # Use decorator for automatic checks
    @authorized_method(["resource.update"])
    async def update_resource(self, resource_id, data):
        ...
```

### 2. **Router Implementation**

```python
router = APIRouter(prefix="/api/resources")

# Simple permission check
@router.get("/", dependencies=[Depends(PermissionChecker("resource.read"))])
async def list_resources(...):
    ...

# Role-based endpoint
@router.post("/admin", dependencies=[Depends(RequireAdmin)])
async def admin_action(...):
    ...

# Complex requirements
@router.put("/{id}")
async def update_resource(
    id: UUID,
    _: bool = Depends(
        AuthorizationChecker(
            permissions=["resource.update"],
            custom_check=check_resource_owner
        )
    )
):
    ...
```

## Benefits of This Framework

### 1. **Separation of Concerns**
- Authorization logic separated from business logic
- Routers handle HTTP, services handle business, RBAC handles permissions

### 2. **Consistency**
- Same authorization patterns across all services
- Standardized permission naming
- Uniform error messages

### 3. **Maintainability**
- Central permission definitions
- Easy to audit and update
- Clear authorization flow

### 4. **Performance**
- Permission caching within request
- Batch permission checks
- Efficient database queries

### 5. **Security**
- Defense in depth (router + service checks)
- Resource-level authorization
- Audit trail for critical operations

### 6. **Flexibility**
- Multiple authorization patterns
- Custom authorization logic
- Override capabilities for admins

## Migration Strategy

### Phase 1: New Endpoints
- All new endpoints use the framework
- Use `proposal.py` as reference (already migrated)

### Phase 2: Critical Endpoints
- Migrate approval endpoints
- Migrate admin endpoints
- Add resource-level checks

### Phase 3: Remaining Endpoints
- Gradually migrate all endpoints
- Deprecate old patterns
- Update documentation

## Testing Authorization

### Unit Tests
```python
async def test_authorized_service():
    service = MyService(
        session,
        current_user_id=user_id,
        bypass_authorization=True  # For testing
    )
    ...
```

### Integration Tests
```python
async def test_endpoint_authorization():
    # Test without permission
    response = await client.get("/endpoint")
    assert response.status_code == 403
    
    # Test with permission
    # Grant permission to test user
    response = await client.get("/endpoint")
    assert response.status_code == 200
```

## Common Patterns

### 1. **Owner or Admin**
```python
if resource.owner_id == user_id or has_admin_permission:
    return authorized
```

### 2. **Workspace Member**
```python
if user.workspace_id == resource.workspace_id and has_read_permission:
    return authorized
```

### 3. **Approval Chain**
```python
if user_id in workflow.current_approvers or has_override_permission:
    return authorized
```

### 4. **Hierarchical Permissions**
```python
if has_permission("resource.admin"):
    return authorized
elif has_permission("resource.update") and is_owner:
    return authorized
elif has_permission("resource.read") and is_workspace_member:
    return authorized
```

## Best Practices

1. **Always use the framework** for new code
2. **Define permissions clearly** in service PERMISSION_MAP
3. **Implement resource checks** for sensitive operations
4. **Use caching** for repeated permission checks
5. **Log authorization failures** for security monitoring
6. **Test authorization** thoroughly
7. **Document special permissions** in code comments
8. **Use ServiceResult** for consistent responses
9. **Avoid hardcoding** permission strings
10. **Consider performance** with batch checks

## Troubleshooting

### Permission Denied
1. Check user has required role
2. Verify permission assignment
3. Check resource ownership
4. Review workspace/account scope

### Performance Issues
1. Enable permission caching
2. Use batch permission checks
3. Optimize database queries
4. Review authorization logic

### Complex Requirements
1. Use AuthorizationChecker
2. Implement custom_check function
3. Combine multiple patterns
4. Document the logic clearly

## Future Enhancements

1. **Dynamic Permissions**: Load from database
2. **Permission Templates**: Predefined permission sets
3. **Delegation**: Temporary permission delegation
4. **Audit Improvements**: Enhanced audit trail
5. **Performance Monitor**: Track authorization performance
6. **Policy Engine**: Rule-based authorization
7. **OAuth Integration**: External authorization servers
8. **GraphQL Support**: Authorization for GraphQL endpoints