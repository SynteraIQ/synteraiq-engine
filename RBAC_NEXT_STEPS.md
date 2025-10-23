# RBAC & Resource Permissions - Next Steps

## ✅ What We Have (Completed)

### 1. Membership Management ✅
- **Department Membership**: Users → Departments (roles: member, lead, coordinator, viewer)
- **Workspace Membership**: Users → Workspaces (status: active, invited, suspended)
- **Account Membership**: Users → Accounts (roles: owner, admin, member, viewer)
- **Full Stack**: Services + APIs + UI (24 endpoints, 12 hooks, 2 dialogs)

### 2. Basic RBAC Infrastructure ✅
- **Roles**: Database tables, repository, service
- **Permissions**: Catalog (permissions.json), auto-creation
- **User-Role Assignment**: Can assign roles to users
- **Permission Checking**: `PermissionChecker` middleware in API

### 3. Clean Architecture ✅
- Services use repositories only
- No direct SQL queries
- Consistent patterns
- KISS model

---

## 🎯 What's Next: RBAC & Resource Permissions Roadmap

### Phase 1: Data Isolation (HIGH PRIORITY) 🔴

**Goal**: Ensure users only see data they have access to

#### 1.1 Workspace-Level Data Filtering
**Status**: Partially implemented (middleware exists, needs integration)

**Tasks**:
- [ ] Integrate `RBACAccessMiddleware` into all CapEx endpoints
  - Proposals list/create/update
  - Projects list/create/update
  - Approvals list/actions
  - AOP Upload
- [ ] Add workspace filtering to service layer
  - Filter by user's workspace memberships
  - Admins see all workspaces
- [ ] Test end-to-end workspace isolation
  - User A in Workspace 1 sees only WS1 data
  - User B in Workspace 2 sees only WS2 data
  - Admin sees all data

**Deliverable**: Users can only access data from workspaces they belong to

---

#### 1.2 Department-Level Data Filtering (Optional)
**Status**: Not implemented

**Use Case**: Filter proposals/projects by department
- Finance users see Finance proposals
- IT users see IT proposals
- Depends on business requirements

**Tasks**:
- [ ] Add department filtering to service queries
- [ ] Respect department memberships
- [ ] Add UI filters by department

**Deliverable**: Optional department-level filtering

---

### Phase 2: Resource-Level Permissions (MEDIUM PRIORITY) 🟡

**Goal**: Control access to specific resources (Playbooks, Templates, Workflows, etc.)

#### 2.1 Playbook Permissions
**Status**: Tables exist, not implemented

**Current Schema**:
```sql
playbook_permissions (
    id, playbook_id, entity_type, entity_id,
    permission_type, granted_at, granted_by
)
```

**Tasks**:
- [ ] Implement `PlaybookPermissionService`
  - Check if user can access playbook
  - Check if workspace can access playbook
  - Check if department can access playbook
- [ ] Add API endpoints
  - GET `/playbooks/{id}/permissions`
  - POST `/playbooks/{id}/permissions`
  - DELETE `/playbooks/{id}/permissions/{permission_id}`
- [ ] Integrate with playbook endpoints
  - Filter playbooks by user permissions
  - Check permissions before playbook operations
- [ ] Add UI for managing playbook access

**Use Cases**:
- Marketing playbook → Only Marketing department
- Executive playbook → Only Admin role
- Shared playbook → Multiple workspaces

**Deliverable**: Playbooks can be restricted to specific users/workspaces/departments

---

#### 2.2 Workflow Permissions
**Status**: Not implemented

**Tasks**:
- [ ] Add permission checks to workflow execution
  - Can user submit to this workflow?
  - Can user approve in this workflow?
- [ ] Workflow step-level permissions
  - Finance approval step → Finance users only
  - Manager approval → Managers only
- [ ] Add UI indicators for permission status

**Deliverable**: Workflows respect user roles and permissions

---

#### 2.3 Template Permissions
**Status**: Not implemented

**Tasks**:
- [ ] Template access control
  - Public templates (everyone)
  - Private templates (creator only)
  - Shared templates (specific workspaces/departments)
- [ ] Add permission checking to template endpoints
- [ ] UI for template sharing

**Deliverable**: Templates can be shared selectively

---

#### 2.4 Document Category Permissions
**Status**: Not implemented

**Tasks**:
- [ ] Category-level access control
  - Finance category → Finance department only
  - Public categories → Everyone
- [ ] Add permission checks to document endpoints
- [ ] UI for managing category access

**Deliverable**: Document categories respect permissions

---

### Phase 3: Advanced RBAC Features (LOW PRIORITY) 🟢

#### 3.1 Dynamic Role Assignment
**Status**: Not implemented

**Tasks**:
- [ ] Context-aware roles
  - User can be "Admin" in Workspace A
  - User can be "Member" in Workspace B
- [ ] Resource-scoped roles
  - "Owner" of specific playbook
  - "Approver" for specific workflow
- [ ] Update permission checker to handle scoped roles

**Deliverable**: Roles can vary by context (workspace, resource)

---

#### 3.2 Permission Inheritance
**Status**: Not implemented

**Concept**:
```
Account Admin
  → Has admin permissions in all workspaces
  → Has admin permissions in all departments
  → Can access all resources

Workspace Admin
  → Has admin permissions in that workspace only
  → Can access workspace resources only
```

**Tasks**:
- [ ] Define inheritance rules
- [ ] Implement in `UserContextService`
- [ ] Update permission checking logic
- [ ] Document inheritance hierarchy

**Deliverable**: Permissions cascade logically through hierarchy

---

#### 3.3 Audit & Compliance
**Status**: Partially implemented (audit log exists)

**Tasks**:
- [ ] Log all permission checks
  - Who accessed what, when
  - Access denied events
  - Permission changes
- [ ] Permission usage reports
  - Most accessed resources
  - Permission violations
  - Unused permissions
- [ ] Compliance dashboard
  - Current access levels
  - Permission changes over time
  - Risk indicators

**Deliverable**: Complete audit trail for compliance

---

#### 3.4 Delegation & Temporary Permissions
**Status**: Not implemented

**Use Cases**:
- Temporary admin access during vacation
- Delegate approval authority
- Emergency access grants

**Tasks**:
- [ ] Add delegation table
  - Delegator, delegatee, permission, expiry
- [ ] Service for delegation management
- [ ] Check delegation in permission middleware
- [ ] Auto-revoke on expiry
- [ ] UI for delegation management

**Deliverable**: Users can delegate permissions temporarily

---

## 🎯 Recommended Implementation Order (KISS)

### Sprint 1: Data Isolation (2-3 days)
**Priority**: HIGH - This is critical for multi-tenant security

1. ✅ Complete workspace filtering integration
   - Update all CapEx endpoints
   - Test thoroughly
   
2. ✅ Department filtering (if needed)
   - Add service-level filtering
   - Test with real scenarios

**Success Metric**: User A cannot see User B's workspace data

---

### Sprint 2: Basic Resource Permissions (3-4 days)
**Priority**: MEDIUM - Needed for playbook marketplace

1. ✅ Playbook permissions
   - Service + API + UI
   - Test access control
   
2. ✅ Template permissions
   - Share/unshare templates
   - Test visibility

**Success Metric**: Playbooks can be restricted to specific groups

---

### Sprint 3: Advanced Features (4-5 days)
**Priority**: LOW - Nice to have, not blocking

1. ✅ Dynamic role assignment
   - Context-aware roles
   - Test role switching
   
2. ✅ Permission inheritance
   - Define rules
   - Implement logic
   - Test cascading

**Success Metric**: Permissions work correctly across contexts

---

## 📋 Immediate Next Steps (Start Today)

### Step 1: Workspace Data Filtering (2 hours)
```python
# In proposal_service.py
async def list_proposals(self, workspace_id: Optional[UUID], ...):
    # Filter by workspace_id from user context
    if workspace_id:
        proposals = await self._proposal_repo.list_by_workspace(workspace_id)
    else:
        # Admin: see all
        proposals = await self._proposal_repo.list_by_account(account_id)
```

### Step 2: Update API Endpoints (1 hour)
```python
# In proposal.py router
@router.get("/proposals")
async def list_proposals(
    workspace_id: Optional[UUID] = None,
    current_user: CurrentUser = Depends(get_current_user),
    ...
):
    # Validate workspace access
    rbac = RBACAccessMiddleware(session, user_context_service)
    await rbac.validate_workspace_access(current_user.id, workspace_id)
    
    # Filter by workspace
    proposals = await service.list_proposals(workspace_id=workspace_id)
```

### Step 3: Test End-to-End (1 hour)
1. Create 2 workspaces
2. Create 2 users (one per workspace)
3. Login as User 1 → verify only Workspace 1 data visible
4. Login as User 2 → verify only Workspace 2 data visible
5. Login as Admin → verify all data visible

---

## 🤔 Questions for Consideration

### Business Logic Questions
1. **Department Filtering**: Do users need department-level data isolation?
   - Yes → Implement department filtering
   - No → Keep workspace-level only (simpler)

2. **Playbook Access**: Who should control playbook permissions?
   - Playbook creator
   - Workspace admin
   - Account admin
   - All of the above?

3. **Default Permissions**: What are the defaults?
   - New playbook → Private to creator?
   - New playbook → Shared with workspace?
   - New playbook → Public to account?

4. **Permission Granularity**: How fine-grained?
   - Playbook-level only (simpler)
   - Section-level within playbook
   - Field-level within forms

### Technical Questions
1. **Performance**: How to optimize permission checks?
   - Cache permissions in memory?
   - Use Redis for permission lookups?
   - Preload permissions on login?

2. **Permission Model**: Which approach?
   - Role-based (roles have permissions) ✅ Current
   - Attribute-based (rules evaluate attributes)
   - Relationship-based (access through relationships)

3. **Conflict Resolution**: What if multiple permissions conflict?
   - Most permissive wins?
   - Most restrictive wins?
   - Explicit deny overrides allow?

---

## 📚 References

### Existing Code
- `core_platform/middleware/rbac_access_middleware.py` - Workspace validation
- `core_platform/services/core/user_context_service.py` - User permissions
- `core_platform/entities/core/rbac.py` - Permission entities
- `permissions.json` - Permission catalog

### Documentation
- `RBAC_MANUAL_TEST_CASES.md` - Testing scenarios
- `MEMBERSHIP_TESTING_GUIDE.md` - Membership testing
- `USER_MEMBERSHIP_MODEL.md` - Architecture docs

---

## ✅ Decision Log

Track key decisions here as we implement:

| Date | Decision | Rationale |
|------|----------|-----------|
| 2025-10-23 | Use KISS model for membership | Simplicity, maintainability |
| 2025-10-23 | Workspace-level isolation first | Critical for multi-tenancy |
| _TBD_ | Department filtering approach | _Pending business requirements_ |
| _TBD_ | Playbook permission model | _Pending use case analysis_ |

---

## 🎯 Success Criteria

### Must Have (MVP)
- [x] Membership management (all 3 types)
- [ ] Workspace data isolation working
- [ ] Admin can see all, users see their workspace only
- [ ] Basic playbook permissions

### Should Have
- [ ] Department-level filtering
- [ ] Template permissions
- [ ] Workflow permissions
- [ ] Audit logging for access

### Nice to Have
- [ ] Dynamic role assignment
- [ ] Permission inheritance
- [ ] Delegation
- [ ] Compliance dashboard

---

**Next Action**: Start with Sprint 1 - Workspace Data Isolation! 🚀

