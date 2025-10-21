# RBAC Implementation Plan (Without Playbooks)

## 🎯 Goal: Complete RBAC + Data Isolation

**Focus**: Get RBAC working for current CapEx system
**Timeline**: 4-6 weeks
**Playbooks**: Defer to Phase 2 (after RBAC is stable)

---

## 📊 Current State (What Exists) ✅

### Tables Already Exist:
```sql
✅ users
✅ accounts
✅ account_memberships
✅ workspaces
✅ workspace_memberships
✅ departments
✅ department_memberships
✅ roles (account-scoped)
✅ user_roles
✅ permissions
✅ role_permissions
```

**~70% of foundation is ready!**

---

## 🎯 What We Need to Build

### 1. Services Layer
- WorkspaceMembershipService
- DepartmentMembershipService
- PermissionService (enhanced)
- AccessControlService

### 2. Department Permissions (NEW) 🆕
- Define what department permissions mean
- Check department access
- Filter data by department

### 3. CurrentUser Enhancement
- Add workspace context
- Add department context
- Add permissions list

### 4. Middleware
- Check workspace access
- Check department access
- Check permissions

### 5. Frontend
- Workspace switcher
- Role management (with department access)
- User management

---

## 🔐 Department Permissions Model

### What Are Department Permissions?

**Department Membership ≠ Department Permissions**

```
Department Membership (exists):
├── user_id, department_id
├── role (member, lead, coordinator)
└── Indicates: "User is part of this department"

Department Permissions (new):
├── Controls: "Which departments can user ACCESS for specific actions"
└── Example: "User can view proposals for IT & Marketing departments only"
```

---

### Option 1: Implicit (Based on Membership) ✅ **Simple**

```python
# User can only access departments they're member of
async def check_department_access(user_id, department_id):
    # Check if user is member
    membership = await dept_membership_repo.get(user_id, department_id)
    return membership is not None and membership.status == 'active'

# When querying proposals:
user_departments = await get_user_departments(user_id)
proposals = await get_proposals(
    workspace_id=workspace_id,
    department_id__in=user_departments  # Filter by user's departments
)
```

**Benefits:**
- ✅ Simple (no additional tables)
- ✅ Just use department_memberships
- ✅ Easy to understand

**Use Case:**
- User in IT dept can only see IT proposals
- User in Marketing dept can only see Marketing proposals
- User in both can see both

---

### Option 2: Explicit (Role-Based) ⚠️ **Complex**

```sql
-- New table
role_department_access
├── role_id UUID
├── department_id UUID
├── access_level VARCHAR ('read', 'write', 'admin')
└── scope VARCHAR ('proposals', 'budget', 'all')

-- Example:
-- "Finance Manager" role has access to ALL departments
INSERT INTO role_department_access VALUES
('finance-manager-role', NULL, 'read', 'all');  -- NULL = all departments

-- "IT Manager" role has access to IT department only
INSERT INTO role_department_access VALUES
('it-manager-role', 'it-dept-id', 'admin', 'all');
```

**Benefits:**
- ✅ Fine-grained control
- ✅ Role-based (not user-specific)

**Drawbacks:**
- ❌ More complex
- ❌ Additional table
- ❌ More configuration

---

### 🎯 Recommendation: Start with Option 1 (Implicit)

**Why:**
- ✅ KISS principle
- ✅ Uses existing department_memberships table
- ✅ Intuitive: "If you're in IT dept, you see IT data"
- ✅ Can upgrade to Option 2 later if needed

---

## 📋 Complete Access Check Flow (With Departments)

```python
async def check_access(
    user_id: UUID,
    account_id: UUID,
    workspace_id: UUID,
    action: str,  # 'capex.proposals.create'
    department_id: Optional[UUID] = None
) -> bool:
    """5-layer access check"""

    # Layer 1: Account Membership
    if not await has_account_membership(user_id, account_id):
        return False

    # Layer 2: Permission (RBAC)
    if not await has_permission(user_id, account_id, action):
        return False

    # Layer 3: Workspace Access
    if not await has_workspace_access(user_id, workspace_id):
        return False

    # Layer 4: Department Access (if department specified)
    if department_id:
        if not await has_department_access(user_id, department_id):
            return False

    # Layer 5: Admin Override
    if await is_admin(user_id, account_id):
        return True  # Admin can access everything

    return True

async def has_department_access(user_id: UUID, department_id: UUID) -> bool:
    """Check if user can access this department"""
    membership = await dept_membership_repo.get(
        user_id=user_id,
        department_id=department_id
    )
    return membership is not None and membership.status == 'active'
```

---

## 🗄️ Database Schema (No Changes Needed!)

### Existing Tables (Use As-Is):

```sql
-- Department memberships (already exists)
department_memberships
├── department_id (PK)
├── user_id (PK)
├── role VARCHAR ('member', 'lead', 'coordinator')
├── status VARCHAR ('active', 'inactive')
└── ...

-- Just use this for department access!
-- No new tables needed for Option 1
```

---

## 🎯 Implementation Phases

### Phase 1: Core Services (Week 1-2)

**PR 1.1: WorkspaceMembershipService**
```python
class WorkspaceMembershipService(BaseService):
    async def has_access(self, user_id: UUID, workspace_id: UUID) -> bool:
        membership = await self.repo.get(user_id, workspace_id)
        return membership is not None and membership.status == 'active'

    async def get_user_workspaces(self, user_id: UUID, account_id: UUID) -> List[Workspace]:
        return await self.repo.get_workspaces_for_user(user_id, account_id)

    async def add_user(self, user_id: UUID, workspace_id: UUID, added_by: UUID):
        return await self.repo.create(...)
```
**Lines**: ~200
**Time**: 1 day

---

**PR 1.2: DepartmentMembershipService**
```python
class DepartmentMembershipService(BaseService):
    async def has_access(self, user_id: UUID, department_id: UUID) -> bool:
        membership = await self.repo.get(user_id, department_id)
        return membership is not None and membership.status == 'active'

    async def get_user_departments(self, user_id: UUID, account_id: UUID) -> List[Department]:
        return await self.repo.get_departments_for_user(user_id, account_id)

    async def add_user(
        self,
        user_id: UUID,
        department_id: UUID,
        role: str = 'member'
    ):
        return await self.repo.create(...)
```
**Lines**: ~200
**Time**: 1 day

---

**PR 1.3: Enhanced PermissionService**
```python
class PermissionService(BaseService):
    async def check_permission(
        self,
        user_id: UUID,
        account_id: UUID,
        permission: str
    ) -> bool:
        """Check if user has permission in account"""

        # Get user's roles in this account
        roles = await self.user_role_repo.get_user_roles(user_id, account_id)

        # Get all permissions from roles
        permissions = []
        for role in roles:
            role_perms = await self.role_permission_repo.get_permissions(role.id)
            permissions.extend(role_perms)

        # Check exact match or wildcard
        return (
            permission in permissions or
            'system.admin' in permissions or
            f"{permission.split('.')[0]}.*" in permissions
        )

    async def get_user_permissions(
        self,
        user_id: UUID,
        account_id: UUID
    ) -> List[str]:
        """Get all permissions for user in account"""
        roles = await self.user_role_repo.get_user_roles(user_id, account_id)
        permissions = set()
        for role in roles:
            role_perms = await self.role_permission_repo.get_permissions(role.id)
            permissions.update(role_perms)
        return list(permissions)
```
**Lines**: ~250
**Time**: 2 days

---

**PR 1.4: AccessControlService (Complete Check)**
```python
class AccessControlService(BaseService):
    async def check_complete_access(
        self,
        user_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        action: str,
        department_id: Optional[UUID] = None
    ) -> AccessCheckResult:
        """Complete 5-layer access check"""

        # 1. Account membership
        if not await self.account_membership_service.has_access(user_id, account_id):
            return AccessCheckResult(False, "No account access")

        # 2. Permission
        if not await self.permission_service.check_permission(user_id, account_id, action):
            return AccessCheckResult(False, f"Missing permission: {action}")

        # 3. Workspace access
        if not await self.workspace_membership_service.has_access(user_id, workspace_id):
            return AccessCheckResult(False, "No workspace access")

        # 4. Department access (if specified)
        if department_id:
            if not await self.department_membership_service.has_access(user_id, department_id):
                return AccessCheckResult(False, "No department access")

        # 5. Admin override (check last for performance)
        if await self.permission_service.is_admin(user_id, account_id):
            return AccessCheckResult(True, "Admin access")

        return AccessCheckResult(True, "Access granted")
```
**Lines**: ~300
**Time**: 2 days

---

### Phase 2: CurrentUser Enhancement (Week 3)

**PR 2.1: Enhance CurrentUser Model**
```python
class CurrentUser(BaseModel):
    # Identity
    id: UUID
    email: str
    display_name: str

    # Account context
    account_id: UUID
    account_slug: str

    # Workspace context (NEW)
    workspace_ids: List[UUID]  # All workspaces user can access
    current_workspace_id: Optional[UUID]  # From X-Workspace-Id header

    # Department context (NEW)
    department_ids: List[UUID]  # All departments user is member of

    # Permissions
    permissions: List[str]
    is_admin: bool

    # Helper methods
    def has_permission(self, permission: str) -> bool:
        return permission in self.permissions or self.is_admin

    def can_access_workspace(self, workspace_id: UUID) -> bool:
        return workspace_id in self.workspace_ids or self.is_admin

    def can_access_department(self, department_id: UUID) -> bool:
        return department_id in self.department_ids or self.is_admin
```
**Lines**: ~150
**Time**: 1 day

---

**PR 2.2: Update Auth Dependency**
```python
async def get_current_user(
    token: str = Depends(oauth2_scheme),
    request: Request
) -> CurrentUser:
    """Build CurrentUser with complete context"""

    # Decode JWT
    payload = decode_token(token)
    user_id = payload['user_id']
    account_id = payload['account_id']

    # Get user
    user = await user_service.get(user_id)

    # Get workspaces
    workspaces = await workspace_membership_service.get_user_workspaces(user_id, account_id)
    workspace_ids = [w.id for w in workspaces]

    # Get current workspace from header
    current_workspace_id = request.headers.get('X-Workspace-Id')
    if current_workspace_id:
        current_workspace_id = UUID(current_workspace_id)

    # Get departments
    departments = await department_membership_service.get_user_departments(user_id, account_id)
    department_ids = [d.id for d in departments]

    # Get permissions
    permissions = await permission_service.get_user_permissions(user_id, account_id)
    is_admin = 'system.admin' in permissions

    return CurrentUser(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        account_id=account_id,
        account_slug=payload['account_slug'],
        workspace_ids=workspace_ids,
        current_workspace_id=current_workspace_id,
        department_ids=department_ids,
        permissions=permissions,
        is_admin=is_admin
    )
```
**Lines**: ~200
**Time**: 1 day

---

### Phase 3: Data Filtering (Week 4)

**PR 3.1: Add Workspace Filtering to Queries**
```python
class ProposalService(BaseService):
    async def list_proposals(
        self,
        current_user: CurrentUser,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None
    ) -> List[Proposal]:
        """List proposals with access control"""

        # Use current workspace if not specified
        if workspace_id is None:
            workspace_id = current_user.current_workspace_id

        # Check workspace access
        if workspace_id and not current_user.can_access_workspace(workspace_id):
            raise PermissionError("No access to workspace")

        # Build query
        query = select(Proposal).where(
            Proposal.account_id == current_user.account_id
        )

        # Filter by workspace
        if workspace_id:
            query = query.where(Proposal.workspace_id == workspace_id)

        # Filter by department (if user is not admin)
        if not current_user.is_admin:
            query = query.where(
                Proposal.department_id.in_(current_user.department_ids)
            )

        # Override department filter if specified
        if department_id:
            if not current_user.can_access_department(department_id):
                raise PermissionError("No access to department")
            query = query.where(Proposal.department_id == department_id)

        return await self.repo.execute(query)
```
**Lines**: ~300
**Time**: 2 days

---

### Phase 4: Frontend (Week 5-6)

**PR 4.1: Workspace Switcher**
```typescript
<WorkspaceSwitcher
  workspaces={user.workspaces}
  currentWorkspace={currentWorkspace}
  onSwitch={(workspace) => {
    // Update X-Workspace-Id header
    setCurrentWorkspace(workspace);
    // Refresh data
    refetch();
  }}
/>
```
**Lines**: ~200
**Time**: 2 days

---

**PR 4.2: Role Management with Department Access**
```typescript
<RoleForm>
  <Section title="Permissions">
    <PermissionTree />
  </Section>

  <Section title="Department Access">
    <p>Users with this role can access:</p>
    <Select multiple options={departments}>
      {/* Select which departments this role can access */}
    </Select>

    {/* OR */}
    <Checkbox>
      ☑ All Departments (for admin roles)
    </Checkbox>
  </Section>
</RoleForm>
```
**Lines**: ~300
**Time**: 3 days

---

## 📊 Summary

### Timeline: 6 Weeks

| Week | Focus | PRs | Status |
|------|-------|-----|--------|
| 1-2 | Core Services | 4 PRs | Services layer |
| 3 | CurrentUser | 2 PRs | Enhanced context |
| 4 | Data Filtering | 1 PR | Query filtering |
| 5-6 | Frontend | 2 PRs | UI components |

### Total PRs: ~9-10 PRs
### Average: 200-300 lines per PR
### Total Lines: ~2,000 lines

---

## ✅ Success Criteria

**After 6 weeks:**
- ✅ Users can switch workspaces
- ✅ Data filtered by workspace
- ✅ Data filtered by user's departments
- ✅ Admins can see everything
- ✅ Non-admins see only their departments
- ✅ Complete access control working
- ✅ Role management includes department access

---

## 🎯 Then: Playbooks (Phase 2, Optional)

**After RBAC is stable:**
- Introduce playbooks concept
- Migrate CapEx to playbook model
- Test with Field IQ
- Build playbook builder
- Timeline: 8-10 weeks

**But only if needed!** Current RBAC might be sufficient!

---

Perfect KISS approach! 🎯

