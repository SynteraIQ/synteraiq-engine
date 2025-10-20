# RBAC + Data Isolation Implementation Plan

## 🎯 Goal
Implement **Role-Based Access Control (RBAC)** with **Data Isolation** to ensure:
1. Users only see data they have access to
2. Permissions control what actions users can perform
3. Workspaces/Organizations provide data boundaries
4. Department-level data filtering where applicable

---

## 📊 Current State

### ✅ What We Have
1. **Permissions System**
   - `permissions.json` with 60+ permissions
   - Account, User, Role, CapEx, Budget, Field permissions
   - Wildcard support (`system.admin`, `*.admin`)
   - Permission categories and UI display

2. **RBAC Infrastructure**
   - `PermissionChecker` middleware for route protection
   - `PermissionService` for permission validation
   - `RoleService` for role management
   - User-Role-Permission relationships (many-to-many)

3. **Entity Structure**
   - Users belong to Accounts
   - Roles belong to Accounts
   - Workspaces (Organizations) belong to Accounts
   - Proposals, Projects, AOPs have `account_id`

### ❌ What's Missing
1. **Data Isolation**
   - No workspace-level filtering on list endpoints
   - No department-level filtering
   - All users see all data within their account

2. **Workspace Context**
   - `CurrentUser` has `workspace_id` but it's not used for filtering
   - No "current workspace" concept in UI
   - No workspace switching mechanism

3. **Permission Granularity**
   - Permissions are binary (yes/no)
   - No concept of "own vs all" (e.g., "edit own proposals" vs "edit all proposals")
   - No concept of "workspace-scoped" vs "account-scoped" permissions

---

## 🏗️ Architecture Design

### Data Hierarchy
```
Account
├── Users
├── Roles
├── Workspaces (Organizations)
│   ├── Type: Business Unit, Department, Other
│   ├── Users (assigned)
│   └── Data (proposals, projects, etc.)
└── Departments (Budget Categories)
    └── Used for budget tracking only
```

### Permission Scopes
```
1. Account-Scoped (Global)
   - system.admin → All data, all workspaces
   - account.admin → All data in account

2. Workspace-Scoped (Filtered)
   - capex.proposals.read → Only proposals in user's workspace(s)
   - capex.proposals.create → Create in user's workspace(s)

3. Self-Scoped (Own Data)
   - capex.proposals.update.own → Update own proposals only
   - capex.proposals.delete.own → Delete own proposals only
```

### Data Isolation Rules

#### Rule 1: Account Boundary (Always Enforced)
- Users NEVER see data from other accounts
- Enforced in every query: `WHERE account_id = current_user.account_id`

#### Rule 2: Workspace Boundary (Conditionally Enforced)
- If user has `*.admin` or `system.admin` → See all data in account
- If user has workspace-scoped role → See only data in assigned workspace(s)
- Enforced: `WHERE workspace_id IN (user's workspace IDs)`

#### Rule 3: Ownership Boundary (Finest Grain)
- If permission ends with `.own` → See only own data
- Enforced: `WHERE created_by = current_user.id`

---

## 🛠️ Implementation Strategy

### Phase 1: Foundation (Today)
**Goal**: Set up workspace assignment and context

✅ **ALREADY EXISTS**: `WorkspaceMembership` table!
- ✅ `workspace_memberships` table exists with composite PK
- ✅ Many-to-many: users can be in multiple workspaces
- ✅ Status field: 'active', 'invited', 'suspended'
- ✅ Relationships already defined on User and Workspace entities
- ✅ Indexes for performance
- ✅ Audit fields (created_by, updated_by, joined_at)

**What we need to do:**

1. **CurrentUser Enhancement**
   - Add `workspace_ids: List[UUID]` to `CurrentUser`
   - Add `current_workspace_id: Optional[UUID]` to `CurrentUser` (from UI selection or header)
   - Load workspace IDs during authentication
   - NO default workspace - user explicitly switches like Linear

2. **Create WorkspaceMembershipService**
   - CRUD operations for memberships
   - Get user's workspaces
   - Check if user has workspace access
   - Get workspace members

3. **Workspace Context via Header/UI**
   - Support `X-Workspace-Id` header for workspace context
   - If not provided and user has multiple workspaces → require selection
   - If user has only 1 workspace → auto-use that one
   - Admins can select "All Workspaces" (no workspace_id filter)

4. **Database Updates**
   - Ensure all playbook entities have `workspace_id` column
   - Add migration for missing `workspace_id` columns
   - Add indexes on `workspace_id` for performance

### Phase 2: Permission Granularity (Today)
**Goal**: Add scope awareness to permissions

1. **Update permissions.json**
   - Add `.own` variants for relevant permissions
   - Example: `capex.proposals.update.own`
   - Add `scope` field: `account`, `workspace`, `self`

2. **Update PermissionService**
   - New method: `check_permission_with_scope()`
   - Return not just bool, but also `allowed_workspace_ids`
   - Handle wildcard admin permissions

3. **Add Scope Helper**
   ```python
   class DataScope:
       ACCOUNT = "account"  # All data in account
       WORKSPACE = "workspace"  # Data in assigned workspaces
       SELF = "self"  # Only own data

   def get_user_data_scope(user_id, permission_key) -> (DataScope, List[UUID]):
       # Returns scope and workspace IDs
   ```

### Phase 3: Data Filtering (Today/Tomorrow)
**Goal**: Apply filters to all list endpoints

1. **Base Service Enhancement**
   - Add `apply_workspace_filter()` to `BaseAuthorizedService`
   - Automatically apply based on permission scope
   - Override for account-level admins

2. **Update List Endpoints**
   - **CapEx Proposals**: Filter by workspace_id
   - **CapEx Projects**: Filter by workspace_id
   - **CapEx Approvals**: Filter by workspace_id
   - **Budget Allocations**: Filter by department_id + workspace_id

3. **Update Single Item Endpoints**
   - Check workspace access on GET/UPDATE/DELETE
   - Return 404 if not in user's workspace (not 403 - security)

### Phase 4: UI Integration (Tomorrow)
**Goal**: Show workspace context in UI

1. **Workspace Selector**
   - Top bar: "Current Workspace" dropdown
   - Switch between assigned workspaces
   - "All Workspaces" option for admins

2. **Breadcrumb Enhancement**
   - Show current workspace in breadcrumb
   - Filter data based on selected workspace

3. **Create/Edit Forms**
   - Auto-populate workspace_id from current context
   - Allow workspace selection for admins

---

## 📝 Detailed Tasks

### Backend Tasks

#### Task 1: User-Workspace Assignment (SIMPLIFIED - Table exists!)
- [x] ~~Create `workspace_memberships` table~~ ✅ Already exists!
- [ ] Check if table exists in database (migration status)
- [ ] NO default workspace column needed (Linear-style context switching)
- [ ] Create `WorkspaceMembershipService`:
  - `assign_workspace(user_id, workspace_id, created_by)`
  - `remove_workspace(user_id, workspace_id)`
  - `get_user_workspaces(user_id, status='active')` → List[Workspace]
  - `get_user_workspace_ids(user_id, status='active')` → List[UUID]
  - `has_workspace_access(user_id, workspace_id)` → bool
  - `get_workspace_members(workspace_id, status='active')` → List[User]

#### Task 2: CurrentUser Enhancement (Linear-style)
- [ ] Update `CurrentUser` model in `auth_helper.py`:
  ```python
  workspace_ids: List[UUID] = Field(default_factory=list)  # All assigned workspaces
  current_workspace_id: Optional[UUID] = None  # From X-Workspace-Id header or UI
  ```
- [ ] Update `create_access_token()` to include workspace_ids in JWT
- [ ] Update `get_current_user()` to:
  - Decode workspace_ids from JWT
  - Read `X-Workspace-Id` header for current context
  - Validate header workspace_id is in user's workspace_ids
- [ ] Add header parsing logic

#### Task 3: Add workspace_id to Entities
- [ ] Check which entities are missing `workspace_id`
- [ ] Add `workspace_id` column to:
  - `capex_proposals` (if missing)
  - `capex_projects` (if missing)
  - `capex_approvals` (if missing)
  - `workflow_runs` (if missing)
  - `documents` (if missing)
- [ ] Create Alembic migrations
- [ ] Add indexes: `CREATE INDEX idx_<table>_workspace ON <table>(workspace_id)`

#### Task 4: Update permissions.json
- [ ] Add `scope` field to each permission
- [ ] Add `.own` variants:
  ```json
  {
    "key": "capex.proposals.update.own",
    "name": "Update Own Proposals",
    "description": "Update proposals created by you",
    "category": "capex.proposals",
    "scope": "self"
  }
  ```
- [ ] Document scope meanings in permission descriptions

#### Task 5: Permission Service Enhancement
- [ ] Add `check_permission_with_scope()` method
- [ ] Return `PermissionCheckResult`:
  ```python
  class PermissionCheckResult:
      has_permission: bool
      scope: DataScope
      workspace_ids: List[UUID]  # Empty for ACCOUNT scope
  ```
- [ ] Update wildcard logic to return scope
- [ ] Add caching for scope results

#### Task 6: Base Service Filtering
- [ ] Add to `BaseAuthorizedService`:
  ```python
  async def apply_data_filters(
      self,
      query: Select,
      permission_key: str,
      user_id: UUID,
      account_id: UUID,
      workspace_id: Optional[UUID] = None
  ) -> Select:
      # Apply account filter (always)
      query = query.where(Entity.account_id == account_id)

      # Check permission scope
      scope_result = await permission_service.check_permission_with_scope(...)

      if scope_result.scope == DataScope.WORKSPACE:
          query = query.where(Entity.workspace_id.in_(scope_result.workspace_ids))
      elif scope_result.scope == DataScope.SELF:
          query = query.where(Entity.created_by == user_id)

      return query
  ```

#### Task 7: Update List Endpoints
- [ ] **ProposalService**:
  - Update `list_proposals()` to call `apply_data_filters()`
  - Update `get_proposal()` to check workspace access
- [ ] **ProjectService**:
  - Update `list_projects()` to call `apply_data_filters()`
  - Update `get_project()` to check workspace access
- [ ] **ApprovalService**:
  - Update `list_approvals()` to call `apply_data_filters()`
  - Update `get_approval()` to check workspace access

#### Task 8: Create/Update Validation
- [ ] When creating entities, validate:
  - User has access to target workspace
  - Workspace belongs to user's account
- [ ] Auto-populate `workspace_id` from user's default workspace if not provided
- [ ] For updates, validate workspace hasn't changed (or user has permission)

### Frontend Tasks

#### Task 9: Auth Context Enhancement
- [ ] Update `CurrentUser` type to include:
  ```typescript
  workspace_ids: string[];
  default_workspace_id?: string;
  current_workspace_id?: string; // Selected by user
  ```
- [ ] Add workspace info to JWT decode logic
- [ ] Store current workspace in `localStorage`

#### Task 10: Workspace Context Provider
- [ ] Create `WorkspaceContext`:
  ```typescript
  interface WorkspaceContextType {
    currentWorkspaceId?: string;
    availableWorkspaces: Workspace[];
    switchWorkspace: (workspaceId: string) => void;
    canAccessAllWorkspaces: boolean;
  }
  ```
- [ ] Provide context at app level
- [ ] Persist selection in localStorage

#### Task 11: Workspace Selector UI
- [ ] Add to TopBar (next to account name)
- [ ] Dropdown with available workspaces
- [ ] Show "All Workspaces" for admins
- [ ] Icon/badge to indicate current workspace

#### Task 12: Update API Calls
- [ ] Add `workspace_id` query param to list endpoints
- [ ] Update `useFetchProposals` to include workspace filter
- [ ] Update `useFetchProjects` to include workspace filter
- [ ] Update create/edit forms to include workspace field

#### Task 13: Breadcrumb Enhancement
- [ ] Show workspace name in breadcrumb
- [ ] Link to workspace overview page
- [ ] Highlight when filtered by workspace

---

## 🧪 Testing Strategy

### Unit Tests
- [ ] Test `check_permission_with_scope()` with different roles
- [ ] Test `apply_data_filters()` with different scopes
- [ ] Test workspace assignment/unassignment
- [ ] Test JWT encoding/decoding with workspace data

### Integration Tests
- [ ] Create 2 workspaces, 2 users in different workspaces
- [ ] Verify User A cannot see User B's proposals
- [ ] Verify admin can see all proposals
- [ ] Verify user can be assigned to multiple workspaces

### End-to-End Tests
- [ ] Login as workspace user, verify filtered data
- [ ] Login as admin, verify all data visible
- [ ] Switch workspace in UI, verify data updates
- [ ] Create proposal in workspace A, verify not visible to workspace B user

---

## 📋 Example: Proposal List with Data Isolation

### Before (Current):
```python
async def list_proposals(self, account_id: UUID, filters: ProposalFilters):
    query = select(Proposal).where(Proposal.account_id == account_id)
    # All users see all proposals in account
```

### After (With Isolation):
```python
async def list_proposals(
    self,
    account_id: UUID,
    user_id: UUID,
    filters: ProposalFilters
):
    query = select(Proposal).where(Proposal.account_id == account_id)

    # Apply workspace filter based on user's permissions
    query = await self.apply_data_filters(
        query=query,
        permission_key="capex.proposals.read",
        user_id=user_id,
        account_id=account_id
    )

    # User now only sees proposals they have access to
```

---

## 🎯 Success Criteria

### Backend
- [ ] All list endpoints filter by workspace (unless admin)
- [ ] Users cannot access data outside their workspace
- [ ] Admins can access all data
- [ ] Permission check performance < 50ms (with caching)
- [ ] All existing tests pass

### Frontend
- [ ] Workspace selector visible in TopBar
- [ ] Data refreshes when workspace changes
- [ ] Create forms populate workspace_id
- [ ] Admins see "All Workspaces" option
- [ ] Current workspace shown in breadcrumb

### Security
- [ ] Cannot bypass filters via API manipulation
- [ ] 404 (not 403) for unauthorized access (security through obscurity)
- [ ] Audit log captures workspace context
- [ ] JWT includes workspace data

---

## 📅 Timeline

### Today (4-6 hours)
- [ ] Phase 1: User-Workspace assignment (1-2h)
- [ ] Phase 2: Permission granularity (1-2h)
- [ ] Phase 3: Start data filtering (2h)

### Tomorrow (4-6 hours)
- [ ] Phase 3: Complete data filtering (2h)
- [ ] Phase 4: UI integration (2-3h)
- [ ] Testing and bug fixes (1-2h)

---

## 🚀 Next Steps

**Let's start with Phase 1: Foundation**

1. Create `user_workspaces` table
2. Update `CurrentUser` model
3. Test workspace assignment

Ready to start? 🎯

