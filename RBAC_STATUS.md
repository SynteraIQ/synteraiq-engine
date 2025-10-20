# RBAC + Data Isolation - Current Status

## ✅ What We Already Have

### 1. Membership Tables (All Exist!)
- ✅ **`workspace_memberships`** - Users to Workspaces (many-to-many)
  - Composite PK: `(workspace_id, user_id)`
  - Status: active, invited, suspended
  - Audit fields: created_at, updated_at, joined_at, created_by, updated_by
  - Indexes for performance
  - Migration: `0ccc54c6c4cf_002_rbac_and_memberships.py`

- ✅ **`account_memberships`** - Users to Accounts
  - Unique constraint on (account_id, user_id)
  - Soft delete support
  - Username scoped to account

- ✅ **`department_memberships`** - Users to Departments (for budget tracking)
  - Composite PK: `(department_id, user_id)`
  - Role field: member, lead, coordinator, viewer

### 2. Entity Relationships
```python
# User entity already has:
user.workspace_memberships  # List[WorkspaceMembership]
user.account_memberships    # List[AccountMembership]
user.department_memberships # List[DepartmentMembership]

# Workspace entity already has:
workspace.memberships  # List[WorkspaceMembership]
```

### 3. Permission System
- ✅ 60+ permissions in `permissions.json`
- ✅ Permission categories (account, user, role, capex, budget, field)
- ✅ Wildcard support (`system.admin`, `*.admin`)
- ✅ `PermissionChecker` middleware
- ✅ `PermissionService` with caching
- ✅ Role-Permission many-to-many relationships

### 4. RBAC Infrastructure
- ✅ `Role` entity with permissions
- ✅ `Permission` entity
- ✅ `RolePermission` join table
- ✅ `user_roles` join table
- ✅ Permission checking with wildcards
- ✅ Audit logging for role changes

---

## ❌ What We Need to Add

### 1. Workspace Context Switching (Linear-style)
**Problem**: Users can be in multiple workspaces, need to track "current" workspace.

**Solution**: NO default workspace column!
- User explicitly switches workspace in UI (like Linear)
- Frontend sends `X-Workspace-Id` header with API calls
- Backend reads header to determine workspace context
- If user has only 1 workspace → auto-use that one
- If user has multiple workspaces and no header → require selection
- Admins can select "All Workspaces" (no workspace filter)

**Advantage**: 
- Cleaner (no DB column needed)
- Explicit context (always know what workspace user is viewing)
- Matches Linear UX

### 2. WorkspaceMembershipService
**Problem**: No service layer for managing workspace memberships.

**What we need:**
```python
class WorkspaceMembershipService(BaseService):
    async def assign_workspace(user_id, workspace_id, created_by) -> WorkspaceMembership
    async def remove_workspace(user_id, workspace_id) -> bool
    async def get_user_workspaces(user_id, status='active') -> List[Workspace]
    async def get_user_workspace_ids(user_id, status='active') -> List[UUID]
    async def has_workspace_access(user_id, workspace_id) -> bool
    async def get_workspace_members(workspace_id, status='active') -> List[User]
```

### 3. CurrentUser Enhancement
**Problem**: JWT/CurrentUser doesn't include workspace data.

**What we need:**
```python
class CurrentUser(BaseModel):
    # ... existing fields ...
    workspace_ids: List[UUID] = Field(default_factory=list)  # All assigned workspaces (from JWT)
    current_workspace_id: Optional[UUID] = None   # Selected workspace (from X-Workspace-Id header)
```

**Where to load:**
- `create_access_token()` - encode workspace_ids into JWT
- `get_current_user()` - decode workspace_ids from JWT + read `X-Workspace-Id` header
- Validate header workspace_id is in user's workspace_ids
- If only 1 workspace and no header → auto-set as current
- If multiple workspaces and no header → current_workspace_id = None (require selection)

### 4. Data Filtering by Workspace
**Problem**: All users see all data in their account. No workspace-level isolation.

**What we need:**
a) **Permission Scope System**
```python
class DataScope(str, Enum):
    ACCOUNT = "account"      # See all data in account (admins)
    WORKSPACE = "workspace"  # See only data in assigned workspace(s)
    SELF = "self"            # See only own data

class PermissionCheckResult:
    has_permission: bool
    scope: DataScope
    workspace_ids: List[UUID]  # Empty for ACCOUNT scope
```

b) **Base Service Filter Method**
```python
async def apply_workspace_filter(
    query: Select,
    user_id: UUID,
    permission_key: str
) -> Select:
    """
    Apply workspace filter based on user's permission scope.
    - Admins (system.admin) → No filter (ACCOUNT scope)
    - Regular users → Filter by workspace_ids (WORKSPACE scope)
    - .own permissions → Filter by created_by (SELF scope)
    """
```

c) **Update All List Endpoints**
```python
# Before:
query = select(Proposal).where(Proposal.account_id == account_id)

# After:
query = select(Proposal).where(Proposal.account_id == account_id)
query = await self.apply_workspace_filter(query, user_id, "capex.proposals.read")
```

### 5. Workspace-Scoped Permissions
**Problem**: Permissions are binary (yes/no). No concept of scope.

**What we need in permissions.json:**
```json
{
  "key": "capex.proposals.read",
  "name": "View CapEx Proposals",
  "scope": "workspace",  // NEW FIELD
  "ui_visible": true
}
```

**Scope values:**
- `account` - Permission grants access to all data in account
- `workspace` - Permission grants access only to data in user's workspace(s)
- `self` - Permission grants access only to user's own data

**Add .own variants:**
```json
{
  "key": "capex.proposals.update.own",
  "name": "Update Own Proposals",
  "scope": "self",
  "ui_visible": true
}
```

### 6. Entity workspace_id Columns
**Problem**: Need to verify all playbook entities have `workspace_id`.

**Entities to check:**
- [ ] `capex_proposals` - has workspace_id?
- [ ] `capex_projects` - has workspace_id?
- [ ] `capex_approvals` - has workspace_id?
- [ ] `workflow_runs` - has workspace_id?
- [ ] `documents` - has workspace_id?
- [ ] `budget_allocations` - has workspace_id?

**Add migration if missing:**
```sql
ALTER TABLE <table> ADD COLUMN workspace_id UUID REFERENCES workspaces(id);
CREATE INDEX ix_<table>_workspace_id ON <table>(workspace_id);
```

---

## 🎯 Implementation Order

### Phase 1: Foundation (2-3 hours)
1. ✅ Check if `workspace_memberships` table exists (DONE - it does!)
2. ~~Add default_workspace_id~~ SKIP (Linear-style context switching)
3. Create `WorkspaceMembershipService` 
4. Update `CurrentUser` to include `workspace_ids` + `current_workspace_id`
5. Update JWT encoding/decoding
6. Add `X-Workspace-Id` header parsing in `get_current_user()`

### Phase 2: Data Filtering (2-3 hours)
6. Add `scope` field to permissions.json
7. Add `.own` permission variants
8. Create `PermissionCheckResult` class
9. Update `PermissionService.check_permission_with_scope()`
10. Add `apply_workspace_filter()` to base service

### Phase 3: Apply Filters (2-3 hours)
11. Check all entities have `workspace_id` column
12. Add missing `workspace_id` columns (migration)
13. Update ProposalService list/get methods
14. Update ProjectService list/get methods
15. Update ApprovalService list/get methods
16. Update other services as needed

### Phase 4: UI Integration (2-3 hours)
17. Update frontend `CurrentUser` type
18. Add workspace selector to TopBar
19. Store selected workspace in localStorage
20. Send `X-Workspace-Id` header with API calls
21. Update breadcrumb to show workspace
22. Add workspace field to create forms

---

## 🧪 Testing Checklist

### Unit Tests
- [ ] `WorkspaceMembershipService` methods
- [ ] Permission scope checking
- [ ] JWT with workspace data
- [ ] Workspace filter application

### Integration Tests
- [ ] User A in Workspace 1 cannot see User B's data (Workspace 2)
- [ ] Admin can see all data across workspaces
- [ ] User with multiple workspaces sees combined data
- [ ] Switching workspace filters data correctly

### E2E Tests
- [ ] Login → workspace assigned → data filtered
- [ ] Switch workspace in UI → data updates
- [ ] Create proposal → auto-assigns to current workspace
- [ ] Admin sees "All Workspaces" option

---

## 📊 Current vs Target Architecture

### Current (No Isolation):
```
Account
├── Users (see ALL data)
├── Roles
├── Workspaces (exist but not used for filtering)
└── Proposals (all visible to all users)
```

### Target (With Isolation):
```
Account
├── Users
│   ├── Assigned to Workspace(s)
│   ├── Has Default Workspace
│   └── Permission Scope determines visibility
├── Roles
│   └── Permissions have scope (account/workspace/self)
├── Workspaces
│   ├── Has Members (via workspace_memberships)
│   └── Contains Data (proposals, projects, etc.)
└── Data filtered by:
    ├── Account (always)
    ├── Workspace (if not admin)
    └── Owner (if .own permission)
```

---

## 🚀 Next Steps

**Ready to start Phase 1?**

1. Check current migration status
2. Add `default_workspace_id` to User entity
3. Create migration
4. Create WorkspaceMembershipService
5. Test workspace assignment

Let's begin! 🎯

