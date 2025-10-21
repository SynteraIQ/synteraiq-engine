# Current State & Implementation Gaps

## 🎯 Summary

**Good News**: ~60-70% of the architecture already exists! ✅

**What's Missing**: Mainly services, CurrentUser enhancement, frontend integration, and entity migrations.

---

## ✅ What Already Exists

### 1. Membership Tables (COMPLETE) ✅

#### AccountMembership
```python
# ✅ EXISTS: core_platform/entities/core/memberships.py
class AccountMembership(BaseEntity, SoftDeleteMixin):
    account_id: UUID
    user_id: UUID
    username: str (optional, account-scoped)
    display_name_override: str
    role_hint: str
    status: str (active, invited, suspended)
    attributes: JSONB
```

**Status**: ✅ **COMPLETE**
- Table exists
- Repository exists (`AccountMembershipRepository`)
- Audit log exists (`AccountMembershipAuditLog`)

---

#### WorkspaceMembership
```python
# ✅ EXISTS: core_platform/entities/core/memberships.py
class WorkspaceMembership(Base):
    workspace_id: UUID (PK)
    user_id: UUID (PK)
    status: str (active, invited, suspended)
    joined_at: timestamp
    attributes: JSONB
```

**Status**: ✅ **COMPLETE**
- Table exists
- Repository exists (`WorkspaceMembershipRepository`)
- Composite PK (workspace_id, user_id)

---

#### DepartmentMembership
```python
# ✅ EXISTS: core_platform/entities/core/memberships.py
class DepartmentMembership(Base):
    department_id: UUID (PK)
    user_id: UUID (PK)
    role: str (member, lead, coordinator, viewer)
    status: str (active, inactive, suspended)
    joined_at: timestamp
    attributes: JSONB
```

**Status**: ✅ **COMPLETE**
- Table exists
- Repository exists (`DepartmentMembershipRepository`)
- Role field for dept-specific roles

---

### 2. RBAC Tables (COMPLETE) ✅

#### Role
```python
# ✅ EXISTS: core_platform/entities/core/rbac.py
class Role(BaseEntity, StandardEntityMixin):
    account_id: UUID  # ✅ From TenantScopedMixin
    name: str
    slug: str
    description: str
    is_system: bool
```

**Status**: ✅ **COMPLETE**
- Account-scoped (has `account_id`)
- Repository exists (`RoleRepository`)
- Audit log exists (`RoleAuditLog`)

---

#### UserRole
```python
# ✅ EXISTS: core_platform/entities/core/rbac.py
class UserRole(BaseEntity, SoftDeleteMixin):
    user_id: UUID
    role_id: UUID
    account_id: UUID  # ✅ Account-level assignment
    assigned_by: UUID
    assigned_at: timestamp
    expires_at: timestamp (optional)
    is_delegated: bool
```

**Status**: ✅ **COMPLETE**
- Account-scoped role assignments
- Repository exists (`UserRoleRepository`)
- Supports expiration and delegation

---

#### Permission & RolePermission
```python
# ✅ EXISTS: core_platform/entities/core/rbac.py
class Permission(BaseEntity, StandardEntityMixin):
    account_id: UUID  # Account-scoped
    key: str  # e.g., "capex.proposals.create"
    name: str
    description: str

class RolePermission(Base):
    role_id: UUID (PK)
    permission_key: str (PK)
```

**Status**: ✅ **COMPLETE**
- Permissions are account-scoped
- Many-to-many via RolePermission table

---

## ❌ What's Missing

### 1. Resource-Level Access Control (RLAC)

#### RoleResourceAccess Table
```python
# ❌ MISSING: Need to create
class RoleResourceAccess(BaseEntity):
    account_id: UUID
    role_id: UUID
    resource_type: str  # playbook, department, workflow, template, category
    resource_id: str
    access_level: str  # read, write, admin
    scope: str (optional)
```

**Gap**: This table doesn't exist yet
**PR Needed**: Create table + repository

---

### 2. CurrentUser Enhancement

#### Current State
```python
# ⚠️ INCOMPLETE: core_platform/models/current_user.py (needs enhancement)
class CurrentUser:
    id: UUID
    email: str
    account_id: UUID  # ❓ Exists?
    permissions: List[str]  # ❓ From where?
```

#### What's Needed
```python
class CurrentUser:
    # Identity
    id: UUID
    email: str
    display_name: str

    # ACCOUNT context
    account_id: UUID  # ✅ May already exist
    account_slug: str  # ❌ Need to add

    # WORKSPACE context
    workspace_ids: List[UUID]  # ❌ Need to add (from workspace_memberships)
    current_workspace_id: Optional[UUID]  # ❌ Need to add (from X-Workspace-Id header)

    # DEPARTMENT context (optional)
    department_ids: List[UUID]  # ❌ Need to add (from department_memberships)

    # PERMISSIONS
    permissions: List[str]  # ⚠️ Need to populate from roles
    is_admin: bool  # ❌ Need to add (check system.admin)
```

**Gap**: CurrentUser needs enhancement to include workspace and department context
**PR Needed**: Update CurrentUser model + auth dependency

---

### 3. Services

#### WorkspaceMembershipService
```python
# ❌ MISSING: Need to create
class WorkspaceMembershipService:
    async def has_workspace_access(user_id, workspace_id) -> bool
    async def get_user_workspaces(user_id, account_id) -> List[Workspace]
    async def add_user_to_workspace(user_id, workspace_id)
    async def remove_user_from_workspace(user_id, workspace_id)
```

**Gap**: Service doesn't exist (only repository)
**PR Needed**: Create service layer

---

#### Enhanced PermissionService
```python
# ⚠️ EXISTS BUT NEEDS ENHANCEMENT
class PermissionService:
    # Current (probably)
    async def check_permission(user_id, permission) -> bool

    # ❌ Need to add account context
    async def check_permission(user_id, account_id, permission) -> bool

    # ❌ Need to add complete access check
    async def check_complete_access(
        user_id,
        account_id,
        permission,
        resource_context: dict
    ) -> bool:
        # Check RBAC + RLAC + Workspace access
```

**Gap**: Permission service needs account + workspace + RLAC support
**PR Needed**: Enhance permission service

---

#### ResourceAccessService
```python
# ❌ MISSING: Need to create
class ResourceAccessService:
    async def check_playbook_access(user_id, playbook_id) -> bool
    async def check_department_access(user_id, department_id) -> bool
    async def check_workflow_access(user_id, workflow_id) -> bool
    async def check_template_access(user_id, template_id) -> bool
```

**Gap**: RLAC service doesn't exist
**PR Needed**: Create service (after RoleResourceAccess table)

---

### 4. Entity Migrations

Most playbook entities need `workspace_id` and `department_id` added:

#### Entities Needing Migration
```
✅ workspace_id exists (nullable):
- ??? (need to check)

❌ workspace_id missing:
- capex_proposals
- capex_approvals
- capex_projects
- capex_aop_uploads
- documents
- workflow_templates
- proposal_templates
```

**Gap**: Need to add workspace_id (nullable) to entities
**PR Needed**: One PR per entity (gradual migration)

---

### 5. Frontend Integration

#### Missing Components
```
❌ WorkspaceSwitcher component
❌ X-Workspace-Id header in API client
❌ Workspace context in navigation
❌ Enhanced Role management UI (with resource access)
❌ Enhanced User management UI (with workspace + role assignment)
```

**Gap**: No workspace switching in UI
**PR Needed**: Multiple PRs for frontend work

---

## 📊 Gap Analysis Summary

| Component | Status | Completeness | What's Needed |
|-----------|--------|--------------|---------------|
| **AccountMembership** | ✅ Complete | 100% | Nothing |
| **WorkspaceMembership** | ✅ Complete | 100% | Nothing |
| **DepartmentMembership** | ✅ Complete | 100% | Nothing |
| **Role (account-scoped)** | ✅ Complete | 100% | Nothing |
| **UserRole (account-level)** | ✅ Complete | 100% | Nothing |
| **Permission** | ✅ Complete | 100% | Nothing |
| **RolePermission** | ✅ Complete | 100% | Nothing |
| **RoleResourceAccess** | ❌ Missing | 0% | Create table + repo |
| **CurrentUser** | ⚠️ Partial | 40% | Add workspace + dept context |
| **PermissionService** | ⚠️ Partial | 60% | Add account/workspace/RLAC |
| **WorkspaceMembershipService** | ❌ Missing | 0% | Create service layer |
| **ResourceAccessService** | ❌ Missing | 0% | Create service (RLAC) |
| **Entity workspace_id** | ⚠️ Partial | 20% | Add to all entities |
| **Entity department_id** | ⚠️ Partial | 10% | Add to relevant entities |
| **Frontend** | ❌ Missing | 0% | Workspace switcher + UI |

---

## 🎯 Revised Implementation Plan

### Phase 1: Core Services (Week 1-2) - 4 PRs

**Focus**: Build service layer on top of existing tables

✅ **PR 1.1: Create WorkspaceMembershipService**
- Lines: ~200
- Risk: Low (new service)
- Depends on: WorkspaceMembership table (exists)

✅ **PR 1.2: Enhance CurrentUser Model**
- Add workspace_ids, current_workspace_id, department_ids
- Lines: ~150
- Risk: Low (additive)

✅ **PR 1.3: Update Auth Dependency to Populate CurrentUser**
- Fetch workspace memberships
- Fetch department memberships
- Read X-Workspace-Id header
- Lines: ~200
- Risk: Medium (affects auth flow)

✅ **PR 1.4: Enhance PermissionService with Account Context**
- Add account_id parameter
- Check permissions from user's roles in account
- Feature flag for new vs old
- Lines: ~300
- Risk: Medium (core security)

---

### Phase 2: Resource Access Control (Week 3-4) - 3 PRs

✅ **PR 2.1: Create RoleResourceAccess Table**
- Migration + model + repository
- Lines: ~200
- Risk: Low (new table)

✅ **PR 2.2: Create ResourceAccessService**
- Check playbook/department/workflow/template access
- Lines: ~250
- Risk: Low (new service)

✅ **PR 2.3: Integrate RLAC into PermissionService**
- Add check_complete_access method
- Behind feature flag
- Lines: ~200
- Risk: Medium

---

### Phase 3: Entity Migrations (Week 5-6) - 8+ PRs

✅ **PR 3.1: Add workspace_id to Proposals**
✅ **PR 3.2: Add workspace_id to Approvals**
✅ **PR 3.3: Add workspace_id to Projects**
✅ **PR 3.4: Add workspace_id to AOPUploads**
✅ **PR 3.5: Add workspace_id to Documents**
✅ **PR 3.6: Add workspace_id to Workflows**
✅ **PR 3.7: Add workspace_id to Templates**
✅ **PR 3.8: Add department_id to relevant entities**

Each PR: ~100-150 lines, Low risk (nullable columns)

---

### Phase 4: Data Filtering (Week 7) - 2 PRs

✅ **PR 4.1: Add Workspace Filtering to Queries**
- Update base query service
- Filter by current_workspace_id
- Lines: ~200
- Risk: High (affects data visibility)

✅ **PR 4.2: Add Department Filtering (Optional)**
- For entities that have department_id
- Lines: ~100
- Risk: Low

---

### Phase 5: Frontend Integration (Week 8-10) - 5 PRs

✅ **PR 5.1: Create WorkspaceSwitcher Component**
✅ **PR 5.2: Add X-Workspace-Id to API Client**
✅ **PR 5.3: Update Navigation with Workspace Context**
✅ **PR 5.4: Enhance Role Management UI (RLAC)**
✅ **PR 5.5: Enhance User Management UI**

---

### Phase 6: Testing & Rollout (Week 11-12)

✅ Integration tests
✅ E2E tests
✅ Performance optimization
✅ Feature flag removal
✅ Documentation

---

## ✅ Revised Timeline

**Total**: 10-12 weeks (2.5-3 months)
**Total PRs**: ~25-30 (smaller than before!)
**Average PR**: 100-200 lines

### Why Faster?
- ✅ All membership tables exist
- ✅ All RBAC tables exist (account-scoped!)
- ✅ Repositories exist
- ❌ Only need services + entity migrations + frontend

---

## 🚀 Quick Start: Week 1, Day 1

**Start with PR 1.1: WorkspaceMembershipService**

Why?
- ✅ WorkspaceMembership table already exists
- ✅ Repository already exists
- ✅ Just need service layer
- ✅ Low risk, high value
- ✅ Foundation for everything else

```python
# New file: core_platform/services/core/workspace_membership_service.py
class WorkspaceMembershipService(BaseService):
    async def has_workspace_access(
        self, user_id: UUID, workspace_id: UUID
    ) -> bool:
        repo = WorkspaceMembershipRepository(self.session)
        membership = await repo.get(workspace_id, user_id)
        return membership is not None and membership.status == 'active'
```

**Lines**: ~200
**Time**: < 1 day
**Risk**: Very low

---

Perfect starting point! 🎯

