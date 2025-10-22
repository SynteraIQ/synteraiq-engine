# Simplified RBAC Implementation

## Overview

We've implemented a clean, industry-standard RBAC system with workspace-level data isolation.

## Architecture (3 Layers)

```
┌─────────────────────────────────────────────┐
│ 1. Router Layer (FastAPI)                  │
│    - Permission check                       │
│    - PermissionChecker("capex.proposal.read")│
└─────────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────────┐
│ 2. RBAC Middleware                          │
│    - Validates workspace access             │
│    - Simple: Can user access workspace Y?   │
└─────────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────────┐
│ 3. Service Layer                            │
│    - Auto-filters by workspace              │
│    - Auto-filters by department             │
│    - Entity-specific business rules         │
└─────────────────────────────────────────────┘
```

## Data Isolation Levels

### 1. Account Level
- **Scope:** All data across all workspaces
- **Access:** Requires `system.admin` permission
- **Usage:** `workspace_id=None`

### 2. Workspace Level
- **Scope:** Data within a specific workspace
- **Access:** Requires workspace membership OR `system.admin`
- **Usage:** `workspace_id=<UUID>`

### 3. Department Filtering (Service Layer)
- **Scope:** Automatic filtering by user's departments
- **Access:** Based on department membership
- **Implementation:** Auto-applied in service layer

## Implementation

### Router Example

```python
@router.get("/proposals")
async def list_proposals(
    workspace_id: Optional[UUID] = Query(None),  # None = account-level
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    # RBAC: Validate workspace access
    rbac = RBACAccessMiddleware(session)
    await rbac.validate_workspace_access(
        user_id=current_user.id,
        workspace_id=workspace_id
    )

    # Service handles filtering
    service = CapExProposalService(session, current_user.id)
    return await service.list_proposals(
        account_id=current_user.account_id,
        workspace_id=workspace_id
    )
```

### Middleware (Already Implemented)

```python
class RBACAccessMiddleware:
    async def validate_workspace_access(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID]
    ) -> bool:
        """
        Validates:
        1. workspace_id=None → Requires system.admin
        2. workspace_id=UUID → Requires membership or system.admin
        """
```

### Service Layer (TODO)

```python
class CapExProposalService:
    async def list_proposals(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        ...
    ):
        # Get user context for filtering
        user_workspaces = await self._get_user_workspaces()
        user_departments = await self._get_user_departments()
        is_admin = await self._is_admin()

        # Build base query
        query = select(Proposal).where(Proposal.account_id == account_id)

        # Workspace filtering
        if workspace_id:
            # Specific workspace requested
            query = query.where(Proposal.workspace_id == workspace_id)
        elif not is_admin:
            # Regular user, no workspace specified → filter by accessible workspaces
            query = query.where(Proposal.workspace_id.in_(user_workspaces))

        # Department filtering (AUTOMATIC for non-admin)
        if not is_admin and user_departments:
            query = query.where(
                or_(
                    Proposal.department_id.in_(user_departments),
                    Proposal.department_id.is_(None)  # Allow unassigned
                )
            )

        return await self.session.execute(query)
```

## Completed

✅ **RBACAccessMiddleware** - Simple workspace validation
✅ **UserContextService** - User permission and membership queries
✅ **Router Integration** - Added to proposals list endpoint
✅ **Clean Architecture** - Proper separation of concerns

## Next Steps

1. ✅ Test the proposals endpoint with RBAC
2. 🔲 Add department auto-filtering to service layer
3. 🔲 Apply RBAC to other endpoints (get, create, update, delete)
4. 🔲 Apply to other resources (projects, approvals, etc.)

## Testing

### Test as Admin
```bash
GET /proposals?workspace_id=null
# Should work - admin can see account-level
```

### Test as Regular User
```bash
GET /proposals?workspace_id=null
# Should fail - 403 Forbidden

GET /proposals?workspace_id=<user's workspace>
# Should work - user is member

GET /proposals?workspace_id=<other workspace>
# Should fail - 403 Forbidden
```

## Key Benefits

✅ **Simple** - Clear separation of concerns
✅ **Secure** - Workspace validation prevents unauthorized access
✅ **Scalable** - Easy to add department filtering
✅ **Standard** - Follows industry best practices
✅ **Clean** - No confusing "effective_workspace_id" logic

