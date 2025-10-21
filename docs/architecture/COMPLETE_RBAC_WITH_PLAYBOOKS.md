# Complete RBAC + Resource Authorization with Playbooks

## 🎯 The Complete Picture

```
Account (GMR)
├── Users & Roles (RBAC) ← Who can do what actions
├── Workspaces (Data Isolation) ← Which data can user see
├── Departments (Budget Tracking) ← Budget ownership
└── Playbooks (Business Solutions) ← Which playbooks can user access
    └── Resource Authorization ← Which resources within playbook
```

---

## 🔐 Five Layers of Access Control

### Layer 1: Account Membership
**Question**: Is user part of this account?

```sql
account_memberships
├── account_id
├── user_id
└── status

Check: Does user have active account membership?
```

---

### Layer 2: Role-Based Permissions (RBAC)
**Question**: What actions can user perform?

```sql
roles (account-scoped)
├── account_id
├── name
└── ...

role_permissions
├── role_id
├── permission_key  -- 'capex.proposals.create'

user_roles
├── user_id
├── role_id
├── account_id

Check: Does user have required permission?
```

**Permissions Examples**:
```
capex.proposals.create
capex.proposals.update
capex.approvals.approve
playbooks.create
playbooks.install
playbooks.manage
```

---

### Layer 3: Workspace Access (Data Isolation)
**Question**: Which workspace data can user see?

```sql
workspace_memberships
├── workspace_id (PK)
├── user_id (PK)
└── status

Check: Is user member of workspace?
```

---

### Layer 4: Playbook Access (Resource Authorization)
**Question**: Which playbooks can user access?

```sql
-- NEW TABLE
playbook_access
├── user_id (or role_id)
├── playbook_id  -- CapEx, PO Tracker, UCR, etc.
├── access_level  -- 'use', 'manage', 'admin'
└── granted_by

Check: Does user have access to this playbook?
```

**Access Levels**:
- **use**: Can use playbook (create records, use workflows)
- **manage**: Can customize playbook (config, settings)
- **admin**: Can delete, transfer ownership

---

### Layer 5: Department Access (Optional)
**Question**: Which departments can user manage?

```sql
department_memberships
├── department_id (PK)
├── user_id (PK)
├── role  -- 'member', 'lead'
└── status

Check: Is user member of department? (optional filtering)
```

---

## 📊 Complete Access Check Flow

### Example: Can user create a proposal in CapEx playbook?

```python
async def check_create_proposal(
    user_id: UUID,
    workspace_id: UUID,
    playbook_instance_id: UUID,
    department_id: Optional[UUID] = None
) -> AccessCheckResult:
    """Complete access check with all 5 layers"""

    # Layer 1: Account Membership
    account_id = await get_account_from_workspace(workspace_id)
    if not await has_account_membership(user_id, account_id):
        return AccessCheckResult(
            allowed=False,
            reason="Not a member of this account"
        )

    # Layer 2: RBAC - Permission Check
    if not await has_permission(user_id, account_id, "capex.proposals.create"):
        return AccessCheckResult(
            allowed=False,
            reason="Missing permission: capex.proposals.create"
        )

    # Layer 3: Workspace Access
    if not await has_workspace_access(user_id, workspace_id):
        return AccessCheckResult(
            allowed=False,
            reason="No access to workspace"
        )

    # Layer 4: Playbook Access
    playbook_id = await get_playbook_from_instance(playbook_instance_id)
    if not await has_playbook_access(user_id, playbook_id, access_level='use'):
        return AccessCheckResult(
            allowed=False,
            reason="No access to this playbook"
        )

    # Layer 5: Department Access (optional)
    if department_id:
        if not await has_department_access(user_id, department_id):
            return AccessCheckResult(
                allowed=False,
                reason="No access to this department"
            )

    # All checks passed!
    return AccessCheckResult(
        allowed=True,
        reason="Access granted"
    )
```

---

## 🗄️ Complete Database Schema

### Core RBAC Tables (Already Exist ✅)

```sql
-- Users (global)
users
├── id
├── email
└── ...

-- Account membership
account_memberships
├── account_id
├── user_id
└── status

-- Roles (account-scoped)
roles
├── id
├── account_id
├── name
└── ...

-- User roles (account-level)
user_roles
├── user_id
├── role_id
├── account_id
└── ...

-- Permissions
permissions
├── id
├── key
└── ...

-- Role permissions
role_permissions
├── role_id
├── permission_key
└── ...
```

---

### Workspace & Department (Already Exist ✅)

```sql
-- Workspaces
workspaces
├── id
├── account_id
└── ...

-- Workspace memberships
workspace_memberships
├── workspace_id (PK)
├── user_id (PK)
└── status

-- Departments
departments
├── id
├── account_id
└── ...

-- Department memberships
department_memberships
├── department_id (PK)
├── user_id (PK)
├── role
└── status
```

---

### Playbooks (New 🆕)

```sql
-- Playbook definitions
playbooks
├── id UUID PRIMARY KEY
├── account_id UUID  -- NULL = native, UUID = custom
├── name VARCHAR(255)
├── slug VARCHAR(100)
├── type VARCHAR(50)  -- 'native', 'custom'
├── manifest JSONB
└── ...

-- Playbook installations
playbook_instances
├── id UUID PRIMARY KEY
├── playbook_id UUID
├── workspace_id UUID
├── name VARCHAR(255)
├── config JSONB
└── ...
```

---

### Playbook Access (New 🆕)

```sql
-- User/Role access to playbooks
playbook_access
├── id UUID PRIMARY KEY
├── account_id UUID NOT NULL
├── subject_type VARCHAR(20) NOT NULL  -- 'user' or 'role'
├── subject_id UUID NOT NULL  -- user_id or role_id
├── playbook_id UUID NOT NULL  -- Which playbook
├── access_level VARCHAR(20) NOT NULL  -- 'use', 'manage', 'admin'
├── granted_by UUID
├── granted_at TIMESTAMP
├── created_at TIMESTAMP
└── updated_at TIMESTAMP

-- Indexes
CREATE INDEX idx_playbook_access_subject ON playbook_access(subject_type, subject_id);
CREATE INDEX idx_playbook_access_playbook ON playbook_access(playbook_id);
CREATE INDEX idx_playbook_access_account ON playbook_access(account_id);

-- Unique constraint
UNIQUE (subject_type, subject_id, playbook_id)
```

**Why subject_type + subject_id?**
- Grant access to individual users OR entire roles
- Example 1: User Alice can use CapEx playbook
- Example 2: Role "Finance Team" can use all finance playbooks

---

## 🎯 Permission Model

### Playbook-Specific Permissions

```
New Permission Category: playbooks.*

playbooks.create       -- Create new custom playbook
playbooks.install      -- Install playbook to workspace
playbooks.uninstall    -- Remove playbook from workspace
playbooks.manage       -- Manage playbook settings
playbooks.delete       -- Delete custom playbook
playbooks.publish      -- Publish private playbook (future)

Playbook-specific permissions:
capex.proposals.create     -- Use CapEx playbook (create proposals)
capex.proposals.update
capex.approvals.approve

po.records.create          -- Use PO Tracker playbook
po.records.view
po.alerts.configure

ucr.requests.create        -- Use UCR playbook
ucr.requests.approve
ucr.billing.manage
```

---

## 🎭 Common Access Patterns

### Pattern 1: Role-Based Playbook Access

```sql
-- Grant "Finance Team" role access to CapEx playbook
INSERT INTO playbook_access VALUES
('uuid', 'gmr-account', 'role', 'finance-team-role-id', 'capex-playbook-id', 'use', 'admin-user', now(), now());

-- Now ALL users with "Finance Team" role can use CapEx
```

---

### Pattern 2: User-Specific Playbook Access

```sql
-- Grant specific user access to custom UCR playbook
INSERT INTO playbook_access VALUES
('uuid', 'gmr-account', 'user', 'alice-user-id', 'ucr-playbook-id', 'manage', 'admin-user', now(), now());

-- Only Alice can manage this playbook
```

---

### Pattern 3: Default Access for Native Playbooks

```sql
-- All users with "capex.proposals.create" permission
-- automatically get access to CapEx playbook (native)

-- Check:
1. User has permission: "capex.proposals.create" ✅
2. Playbook is native ✅
3. Auto-grant access

-- No explicit playbook_access record needed for native playbooks!
```

---

### Pattern 4: Restrict Custom Playbook Access

```sql
-- Custom playbook requires explicit access grant
-- Even if user has permissions, still need playbook_access

-- Check:
1. User has permission: "ucr.requests.create" ✅
2. Playbook is custom ❗
3. Check playbook_access table
4. If not found → DENY ❌
```

---

## 🔍 Access Check Service

```python
class AccessControlService:
    """Complete access control with all 5 layers"""

    async def check_playbook_access(
        self,
        user_id: UUID,
        account_id: UUID,
        playbook_id: UUID,
        required_access_level: str = 'use'
    ) -> bool:
        """Check if user can access playbook"""

        # Get playbook info
        playbook = await self.playbook_repo.get_by_id(playbook_id)

        # Native playbooks: Check permission only
        if playbook.type == 'native':
            # Auto-grant if user has any permission for this playbook
            permissions = await self.get_user_permissions(user_id, account_id)
            playbook_perms = [p for p in permissions if p.startswith(playbook.slug)]
            if playbook_perms:
                return True

        # Custom playbooks: Check explicit access
        # 1. Check user-specific access
        user_access = await self.playbook_access_repo.get_access(
            subject_type='user',
            subject_id=user_id,
            playbook_id=playbook_id
        )
        if user_access and self._has_required_level(user_access.access_level, required_access_level):
            return True

        # 2. Check role-based access
        user_roles = await self.get_user_roles(user_id, account_id)
        for role in user_roles:
            role_access = await self.playbook_access_repo.get_access(
                subject_type='role',
                subject_id=role.id,
                playbook_id=playbook_id
            )
            if role_access and self._has_required_level(role_access.access_level, required_access_level):
                return True

        # No access found
        return False

    def _has_required_level(self, granted_level: str, required_level: str) -> bool:
        """Check if granted level meets required level"""
        levels = {'use': 1, 'manage': 2, 'admin': 3}
        return levels.get(granted_level, 0) >= levels.get(required_level, 0)

    async def check_complete_access(
        self,
        user_id: UUID,
        workspace_id: UUID,
        playbook_instance_id: UUID,
        action: str,  # e.g., 'capex.proposals.create'
        department_id: Optional[UUID] = None
    ) -> AccessCheckResult:
        """Complete 5-layer access check"""

        # Get context
        account_id = await self.get_account_from_workspace(workspace_id)
        playbook_id = await self.get_playbook_from_instance(playbook_instance_id)

        # Layer 1: Account Membership
        if not await self.has_account_membership(user_id, account_id):
            return AccessCheckResult(False, "No account access")

        # Layer 2: Permission (RBAC)
        if not await self.has_permission(user_id, account_id, action):
            return AccessCheckResult(False, f"Missing permission: {action}")

        # Layer 3: Workspace Access
        if not await self.has_workspace_access(user_id, workspace_id):
            return AccessCheckResult(False, "No workspace access")

        # Layer 4: Playbook Access
        if not await self.check_playbook_access(user_id, account_id, playbook_id, 'use'):
            return AccessCheckResult(False, "No playbook access")

        # Layer 5: Department Access (optional)
        if department_id:
            if not await self.has_department_access(user_id, department_id):
                return AccessCheckResult(False, "No department access")

        return AccessCheckResult(True, "Access granted")
```

---

## 🎨 UI: Role Management with Playbook Access

```typescript
function RoleForm({ role }: { role: Role }) {
  return (
    <Form>
      {/* Basic Info */}
      <Input label="Role Name" name="name" />

      {/* Permissions */}
      <Section title="Permissions">
        <PermissionTree permissions={allPermissions} />
      </Section>

      {/* Playbook Access (NEW) */}
      <Section title="Playbook Access">
        <div className="space-y-2">
          {playbooks.map(playbook => (
            <div key={playbook.id} className="flex items-center gap-4">
              <Checkbox
                label={playbook.name}
                checked={hasAccess(playbook.id)}
              />
              {hasAccess(playbook.id) && (
                <Select
                  value={getAccessLevel(playbook.id)}
                  options={[
                    { value: 'use', label: 'Use' },
                    { value: 'manage', label: 'Manage' },
                    { value: 'admin', label: 'Admin' }
                  ]}
                />
              )}
            </div>
          ))}
        </div>
      </Section>

      {/* Workspace Access */}
      <Section title="Workspace Access">
        <WorkspaceSelector />
      </Section>

      {/* Department Access */}
      <Section title="Department Access (Optional)">
        <DepartmentSelector />
      </Section>
    </Form>
  );
}
```

---

## 📊 Summary

### Complete Access Control Model

```
5 Layers:
1. Account Membership ✅ (exists)
2. Role Permissions ✅ (exists)
3. Workspace Access ✅ (exists)
4. Playbook Access 🆕 (new)
5. Department Access ✅ (exists)

New Tables Needed:
✅ playbooks (playbook definitions)
✅ playbook_instances (installations)
🆕 playbook_access (resource authorization)

New Permissions:
✅ playbooks.* (manage playbooks)
✅ {playbook}.* (use specific playbook)

Access Patterns:
✅ Native playbooks: Auto-grant based on permissions
✅ Custom playbooks: Explicit grant required
✅ Role-based: Grant access to entire role
✅ User-specific: Grant access to individual user
```

---

## 🚀 Implementation Priority

### Phase 1: Core RBAC (2 weeks) - Already ~70% done!
- ✅ Account memberships (exists)
- ✅ Roles (exists)
- ✅ Permissions (exists)
- ✅ Workspace memberships (exists)
- ✅ Department memberships (exists)
- ⚠️ Just need services layer

### Phase 2: Playbooks Foundation (2 weeks)
- 🆕 playbooks table
- 🆕 playbook_instances table
- 🆕 Add playbook_instance_id to entities
- 🆕 Migrate CapEx to playbook model

### Phase 3: Playbook Access (1 week)
- 🆕 playbook_access table
- 🆕 AccessControlService enhancements
- 🆕 Check playbook access in middleware

### Phase 4: Frontend (2 weeks)
- ✅ Workspace switcher
- 🆕 Playbook library
- 🆕 Role management with playbook access
- 🆕 User management with playbook access

**Total: 7 weeks for complete RBAC + Playbooks!**

---

Perfect! 🎯

This completes the RBAC + Resource Authorization + Playbooks architecture!

