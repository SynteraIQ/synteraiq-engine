# Implementation Roadmap - Small PRs Approach

## 🎯 Philosophy: Small, Incremental, Non-Breaking Changes

Each PR should:
- ✅ Be independently reviewable (< 500 lines)
- ✅ Be deployable without breaking existing functionality
- ✅ Have clear tests
- ✅ Have clear rollback plan
- ✅ Take < 1 day to implement

---

## 📊 Current State Assessment

### ✅ What We Already Have
1. **Users Table** - Global user identity
2. **Accounts Table** - Tenant boundary
3. **WorkspaceMembership Table** - Already exists!
4. **Departments Table** - Already exists
5. **Basic RBAC** - Permission system exists
6. **Playbook Structure** - CapEx, Budget, Field Ops

### ❌ What We Need to Add
1. **AccountMembership Table** - Link users to accounts
2. **Roles Table** (account-scoped) - Currently might be global
3. **UserRoles Table** (with account_id) - Account-level role assignment
4. **RolePermissions Table** - Link roles to permissions
5. **RoleResourceAccess Table** - RLAC implementation
6. **DepartmentMembership Table** - Optional dept associations
7. **Entity Migrations** - Add workspace_id, department_id to entities
8. **CurrentUser Enhancement** - Add workspace context
9. **Permission Service** - Check account + workspace + resource access
10. **Workspace Switching** - Frontend + Backend

---

## 🗓️ Phase 1: Foundation (Week 1-2)

### PR 1.1: Add AccountMembership Table
**Goal**: Link users to accounts

**Changes**:
```python
# Migration
CREATE TABLE account_memberships (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL REFERENCES accounts(id),
    user_id UUID NOT NULL REFERENCES users(id),
    username VARCHAR(255),
    status VARCHAR(50) DEFAULT 'active',
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    UNIQUE(account_id, user_id)
);
```

**Files Changed**:
- `alembic/versions/xxx_add_account_memberships.py` (migration)
- `core_platform/models/user.py` (add AccountMembership model)
- **Lines**: ~150

**Tests**:
- Create account membership
- Query user's accounts
- Query account's users

**Risk**: Low (additive only)

---

### PR 1.2: Seed Existing Users into AccountMemberships
**Goal**: Backfill data for existing users

**Changes**:
```python
# Data migration
INSERT INTO account_memberships (account_id, user_id, status)
SELECT account_id, id, 'active'
FROM users
WHERE account_id IS NOT NULL;
```

**Files Changed**:
- `alembic/versions/xxx_seed_account_memberships.py`
- **Lines**: ~100

**Tests**:
- Verify all users have account membership
- Verify no duplicates

**Risk**: Low (data migration only, reversible)

---

### PR 1.3: Add account_id to Roles Table
**Goal**: Make roles account-scoped

**Changes**:
```python
# Migration
ALTER TABLE roles ADD COLUMN account_id UUID REFERENCES accounts(id);
CREATE INDEX idx_roles_account_id ON roles(account_id);
```

**Files Changed**:
- `alembic/versions/xxx_add_account_id_to_roles.py`
- `core_platform/models/rbac.py` (update Role model)
- **Lines**: ~100

**Tests**:
- Create account-scoped role
- Query roles by account

**Risk**: Low (nullable column, backward compatible)

---

### PR 1.4: Create UserRoles Table (Account-Level)
**Goal**: Link users to roles at account level

**Changes**:
```python
# Migration
CREATE TABLE user_roles (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL REFERENCES accounts(id),
    user_id UUID NOT NULL REFERENCES users(id),
    role_id UUID NOT NULL REFERENCES roles(id),
    assigned_by UUID REFERENCES users(id),
    assigned_at TIMESTAMP,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    UNIQUE(account_id, user_id, role_id)
);
```

**Files Changed**:
- `alembic/versions/xxx_create_user_roles.py`
- `core_platform/models/rbac.py` (add UserRole model)
- **Lines**: ~150

**Tests**:
- Assign role to user
- Query user's roles in account
- Revoke role from user

**Risk**: Low (new table, doesn't affect existing code)

---

### PR 1.5: Seed Existing Role Assignments
**Goal**: Migrate existing role assignments to new table

**Changes**:
```python
# Data migration - depends on current structure
# If you have user.roles relationship, migrate it
```

**Files Changed**:
- `alembic/versions/xxx_migrate_role_assignments.py`
- **Lines**: ~150

**Tests**:
- Verify all role assignments migrated
- Verify no data loss

**Risk**: Medium (data migration, need careful testing)

---

## 🗓️ Phase 2: Enhanced RBAC (Week 3-4)

### PR 2.1: Create RolePermissions Table
**Goal**: Link roles to permissions explicitly

**Changes**:
```python
CREATE TABLE role_permissions (
    id UUID PRIMARY KEY,
    role_id UUID NOT NULL REFERENCES roles(id),
    permission_key VARCHAR(255) NOT NULL,
    created_at TIMESTAMP,
    UNIQUE(role_id, permission_key)
);
```

**Files Changed**:
- `alembic/versions/xxx_create_role_permissions.py`
- `core_platform/models/rbac.py`
- **Lines**: ~100

**Risk**: Low (new table)

---

### PR 2.2: Update PermissionService to Use Account Context
**Goal**: Check permissions with account scope

**Changes**:
```python
class PermissionService:
    async def check_permission(
        self,
        user_id: UUID,
        account_id: UUID,  # NEW
        permission: str
    ) -> bool:
        # Get user's roles in THIS account
        # Check if roles have permission
```

**Files Changed**:
- `core_platform/services/permission_service.py`
- **Lines**: ~200

**Tests**:
- User has permission in account A
- User doesn't have permission in account B
- Admin wildcard works

**Risk**: Medium (changes core permission logic, need feature flag)

---

### PR 2.3: Add Feature Flag for Account-Level RBAC
**Goal**: Deploy new RBAC behind feature flag

**Changes**:
```python
if feature_flags.account_level_rbac:
    # Use new permission service
else:
    # Use old permission service
```

**Files Changed**:
- `core_platform/configuration/feature_flags.py`
- Update all permission checks to use flag
- **Lines**: ~300

**Risk**: Low (feature flag ensures safe rollout)

---

### PR 2.4: Update CurrentUser to Include Account Context
**Goal**: Add account_id to CurrentUser

**Changes**:
```python
class CurrentUser(BaseModel):
    id: UUID
    email: str
    account_id: UUID  # NEW
    account_slug: str  # NEW
    permissions: List[str]  # From account roles
```

**Files Changed**:
- `core_platform/models/current_user.py`
- `api_gateway/dependencies/auth.py` (populate from JWT)
- **Lines**: ~150

**Risk**: Low (additive only)

---

## 🗓️ Phase 3: Workspace Enhancement (Week 5-6)

### PR 3.1: Verify WorkspaceMembership Table Exists
**Goal**: Document current workspace membership structure

**Changes**:
- Document current schema
- Add indexes if missing
- Add tests

**Files Changed**:
- Documentation update
- Possible index additions
- **Lines**: ~100

**Risk**: Very Low (verification only)

---

### PR 3.2: Add current_workspace_id to CurrentUser
**Goal**: Track selected workspace in user context

**Changes**:
```python
class CurrentUser(BaseModel):
    # ... existing fields
    workspace_ids: List[UUID]  # All accessible workspaces
    current_workspace_id: Optional[UUID]  # From X-Workspace-Id header
```

**Files Changed**:
- `core_platform/models/current_user.py`
- `api_gateway/dependencies/auth.py` (read from header)
- **Lines**: ~100

**Risk**: Low (additive only)

---

### PR 3.3: Create WorkspaceMembershipService
**Goal**: Service to check workspace access

**Changes**:
```python
class WorkspaceMembershipService:
    async def has_workspace_access(
        self, user_id: UUID, workspace_id: UUID
    ) -> bool:
        # Check workspace_memberships table

    async def get_user_workspaces(
        self, user_id: UUID, account_id: UUID
    ) -> List[Workspace]:
        # Get all workspaces user can access
```

**Files Changed**:
- `core_platform/services/workspace_membership_service.py`
- **Lines**: ~200

**Tests**:
- Check workspace access
- Get user's workspaces
- Handle inactive memberships

**Risk**: Low (new service)

---

### PR 3.4: Add Workspace Filtering to Query Service
**Goal**: Filter data by workspace_id

**Changes**:
```python
class BaseQueryService:
    def apply_workspace_filter(
        self, query, current_user: CurrentUser
    ):
        if current_user.current_workspace_id:
            query = query.filter(
                workspace_id == current_user.current_workspace_id
            )
        return query
```

**Files Changed**:
- `core_platform/services/base_query_service.py`
- **Lines**: ~100

**Risk**: Medium (affects data queries, need careful testing)

---

### PR 3.5: Add workspace_id to Proposal Entity
**Goal**: Start entity migrations with Proposal

**Changes**:
```python
ALTER TABLE capex_proposals
ADD COLUMN workspace_id UUID REFERENCES workspaces(id);

CREATE INDEX idx_capex_proposals_workspace_id
ON capex_proposals(workspace_id);
```

**Files Changed**:
- `alembic/versions/xxx_add_workspace_to_proposals.py`
- `playbooks/capex/models/proposal.py`
- **Lines**: ~150

**Risk**: Low (nullable column, backward compatible)

---

### PR 3.6-3.X: Add workspace_id to Other Entities
**Goal**: Migrate remaining entities one by one

**Entities** (one PR each):
- Approvals
- Projects
- AOP Uploads
- Documents
- Workflows
- Templates

**Pattern**: Same as PR 3.5
**Lines per PR**: ~150
**Risk**: Low (one entity at a time)

---

## 🗓️ Phase 4: Department Enhancement (Week 7-8)

### PR 4.1: Create DepartmentMembership Table
**Goal**: Link users to departments

**Changes**:
```python
CREATE TABLE department_memberships (
    department_id UUID REFERENCES departments(id),
    user_id UUID REFERENCES users(id),
    role VARCHAR(50), -- member, lead, coordinator
    status VARCHAR(50) DEFAULT 'active',
    created_at TIMESTAMP,
    PRIMARY KEY (department_id, user_id)
);
```

**Files Changed**:
- `alembic/versions/xxx_create_department_memberships.py`
- `core_platform/models/department.py`
- **Lines**: ~150

**Risk**: Low (new table, optional feature)

---

### PR 4.2: Add department_id to Entities
**Goal**: Allow department tagging (optional)

**Pattern**: Similar to workspace_id migration
**Entities**: Proposals, Documents, AOP Uploads
**Lines per PR**: ~100
**Risk**: Low (nullable, optional)

---

## 🗓️ Phase 5: Resource Access Control (Week 9-10)

### PR 5.1: Create RoleResourceAccess Table
**Goal**: Implement RLAC

**Changes**:
```python
CREATE TABLE role_resource_access (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL REFERENCES accounts(id),
    role_id UUID NOT NULL REFERENCES roles(id),
    resource_type VARCHAR(50), -- playbook, department, workflow, etc.
    resource_id VARCHAR(255),
    access_level VARCHAR(50), -- read, write, admin
    created_at TIMESTAMP,
    UNIQUE(account_id, role_id, resource_type, resource_id)
);
```

**Files Changed**:
- `alembic/versions/xxx_create_role_resource_access.py`
- `core_platform/models/rbac.py`
- **Lines**: ~150

**Risk**: Low (new table, optional)

---

### PR 5.2: Create ResourceAccessService
**Goal**: Check resource-level access

**Changes**:
```python
class ResourceAccessService:
    async def check_playbook_access(
        self, user_id: UUID, playbook_id: str
    ) -> bool:
        # Check via user's roles

    async def check_department_access(
        self, user_id: UUID, department_id: UUID
    ) -> bool:
        # Check via user's roles
```

**Files Changed**:
- `core_platform/services/resource_access_service.py`
- **Lines**: ~250

**Risk**: Low (new service, behind feature flag)

---

### PR 5.3: Integrate RLAC into Permission Checks
**Goal**: Add resource checks to access control

**Changes**:
```python
async def check_complete_access(
    user_id, account_id, permission, resource_context
):
    # 1. Check RBAC
    if not await check_permission(user_id, account_id, permission):
        return False

    # 2. Check RLAC
    if resource_context.get("department_id"):
        if not await check_department_access(...):
            return False

    return True
```

**Files Changed**:
- `core_platform/services/permission_service.py`
- Behind feature flag
- **Lines**: ~200

**Risk**: Medium (changes access control)

---

## 🗓️ Phase 6: Frontend Integration (Week 11-12)

### PR 6.1: Add Workspace Switcher Component
**Goal**: UI for workspace selection

**Changes**:
- Create WorkspaceSwitcher component
- Shows user's workspaces
- Updates X-Workspace-Id header

**Files Changed**:
- `synteraiq-ui/packages/design-system/components/WorkspaceSwitcher/`
- **Lines**: ~200

**Risk**: Low (UI only)

---

### PR 6.2: Add Workspace Context to API Client
**Goal**: Send X-Workspace-Id header

**Changes**:
```typescript
const apiClient = axios.create({
  headers: {
    'X-Workspace-Id': getCurrentWorkspaceId()
  }
});
```

**Files Changed**:
- `synteraiq-ui/apps/admin/lib/api-client.ts`
- **Lines**: ~50

**Risk**: Low (header addition)

---

### PR 6.3: Update Navigation to Show Workspace Context
**Goal**: Display current workspace in UI

**Files Changed**:
- Sidebar/TopNav to show workspace name
- **Lines**: ~100

**Risk**: Low (UI only)

---

### PR 6.4: Add Role Management UI
**Goal**: Admin can manage roles and permissions

**Changes**:
- Create/Edit Role dialog
- Assign permissions
- Assign resource access

**Files Changed**:
- `synteraiq-ui/apps/admin/app/[slug]/account/roles/`
- **Lines**: ~500 (but can split into multiple PRs)

**Risk**: Low (UI only)

---

### PR 6.5: Add User Management Enhancement
**Goal**: Assign roles and workspaces to users

**Changes**:
- Update User dialog
- Role selection
- Workspace access selection

**Files Changed**:
- `synteraiq-ui/packages/compliance-iq/src/ui/user/`
- **Lines**: ~300

**Risk**: Low (UI only)

---

## 🗓️ Phase 7: Testing & Refinement (Week 13-14)

### PR 7.1: Integration Tests
- End-to-end access control tests
- Multi-account scenarios
- Workspace switching tests

### PR 7.2: Performance Optimization
- Index optimization
- Query optimization
- Caching strategies

### PR 7.3: Documentation
- API documentation
- User guides
- Migration guides

### PR 7.4: Feature Flag Cleanup
- Remove feature flags
- Make new system default
- Deprecate old code

---

## 📊 Summary

### Total Timeline: ~14 Weeks (3.5 Months)

**Phase 1**: Foundation (2 weeks) - 5 PRs
**Phase 2**: Enhanced RBAC (2 weeks) - 4 PRs
**Phase 3**: Workspace Enhancement (2 weeks) - 8+ PRs
**Phase 4**: Department Enhancement (2 weeks) - 4+ PRs
**Phase 5**: Resource Access Control (2 weeks) - 3 PRs
**Phase 6**: Frontend Integration (2 weeks) - 5 PRs
**Phase 7**: Testing & Refinement (2 weeks) - 4 PRs

**Total PRs**: ~33+ small PRs
**Average PR Size**: 100-200 lines
**Each PR**: < 1 day implementation

---

## 🎯 Critical Success Factors

### 1. Feature Flags Everywhere
```python
if feature_flags.account_level_rbac:
    # New code
else:
    # Old code (fallback)
```

### 2. Backward Compatibility
- All new columns nullable initially
- Gradual data migrations
- Dual-write period for critical data

### 3. Rollback Plans
- Each PR can be reverted independently
- Feature flags allow instant disable
- Data migrations are reversible

### 4. Testing Strategy
- Unit tests for each PR
- Integration tests at phase boundaries
- E2E tests before production

### 5. Monitoring
- Log all permission checks
- Monitor query performance
- Alert on access denials

---

## 🚀 Quick Start

### Week 1 - Day 1:
Start with **PR 1.1**: Add AccountMembership Table
- Low risk
- Foundation for everything else
- Can deploy immediately

### Parallel Work:
- Backend team: PRs 1.1-5.3
- Frontend team: Can start 6.1 once backend APIs ready
- Can work in parallel after Phase 2

---

## ✅ Rollout Strategy

### Stage 1: Internal (Weeks 1-8)
- Deploy behind feature flags
- Test with internal accounts
- Iterate based on feedback

### Stage 2: Beta (Weeks 9-12)
- Enable for select beta customers
- Monitor closely
- Fix issues quickly

### Stage 3: General Availability (Weeks 13-14)
- Enable for all accounts
- Remove feature flags
- Full documentation

---

Perfect incremental approach! 🎯

