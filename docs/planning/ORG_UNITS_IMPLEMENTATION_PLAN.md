# OrgUnit Architecture - Incremental Implementation Plan

## 🎯 Goal
Replace Workspace + Department model with simplified OrgUnit (Organizational Unit) architecture.

**Key Changes:**
- ❌ Remove: Workspaces, WorkspaceMembership, DepartmentMembership
- ✅ Add: OrgUnits (hierarchical, flexible)
- ✅ Simplify: One membership (AccountMembership), playbooks at account level
- ✅ Reference: `chore/bu-cleanup-phase1` branch for styling patterns

---

## 📋 Work Breakdown (Small Atomic Tasks)

### **PHASE 1: Backend Foundation (Days 1-2)**

#### **Task 1.1: Create OrgUnit Entity** (2 hours)
**File:** `core_platform/entities/core/org_unit.py`
**Description:** Create new OrgUnit entity with all fields
**Testing:** Can create table, basic CRUD
**Commit:** `feat(backend): add OrgUnit entity with hierarchical structure`

**Checklist:**
- [ ] Create org_unit.py with full entity definition
- [ ] Fields: account_id, code, name, type, parent_id, manager_id, budget
- [ ] Unique constraint: (account_id, code)
- [ ] Indexes: account_id, type, parent_id, manager_id
- [ ] Relationships: account, parent, children, manager
- [ ] Properties: full_path, level
- [ ] Test: Entity can be instantiated

**Code Reference:**
```python
# Copy structure from: core_platform/entities/core/department.py
# Rename to OrgUnit
# Add type field (location, division, department, team, function, cost_center)
# Remove workspace_id (not needed!)
```

---

#### **Task 1.2: Create Migration for OrgUnit** (1 hour)
**File:** `alembic/versions/xxx_add_org_units_table.py`
**Description:** Create org_units table
**Testing:** Migration runs successfully
**Commit:** `feat(backend): add org_units table migration`

**Checklist:**
- [ ] Create migration file
- [ ] Create org_units table
- [ ] Add all columns, constraints, indexes
- [ ] Test: `alembic upgrade head` works
- [ ] Test: Can rollback with `alembic downgrade -1`

---

#### **Task 1.3: Create OrgUnit Repository** (1.5 hours)
**File:** `core_platform/repositories/org_unit_repository.py`
**Description:** CRUD operations for OrgUnits
**Testing:** Can create, read, update, delete OrgUnits
**Commit:** `feat(backend): add OrgUnit repository with CRUD operations`

**Checklist:**
- [ ] Create org_unit_repository.py
- [ ] Methods: create, get_by_id, get_by_code, list, update, delete
- [ ] Method: get_hierarchy (return tree structure)
- [ ] Method: get_children (get all descendants)
- [ ] Test: All CRUD operations work

**Code Reference:**
```python
# Copy from: core_platform/repositories/department_repository.py
# Simplify (no workspace_id filtering needed)
```

---

#### **Task 1.4: Create OrgUnit Service** (2 hours)
**File:** `core_platform/services/core/org_unit_service.py`
**Description:** Business logic for OrgUnits
**Testing:** Service methods work with validation
**Commit:** `feat(backend): add OrgUnit service with business logic`

**Checklist:**
- [ ] Create org_unit_service.py
- [ ] create_org_unit: Validate code unique, parent exists
- [ ] update_org_unit: Prevent circular hierarchy
- [ ] delete_org_unit: Check if has children
- [ ] get_org_unit_tree: Return hierarchical structure
- [ ] Validation: Parent must be in same account
- [ ] Test: Business rules enforced

**Code Reference:**
```python
# Copy from: core_platform/services/core/department_service.py
# Remove workspace validation (simpler!)
```

---

#### **Task 1.5: Create OrgUnit API Contracts** (1 hour)
**File:** `api_gateway/contracts/v1/core/org_unit.py`
**Description:** Request/Response Pydantic models
**Testing:** Models validate correctly
**Commit:** `feat(backend): add OrgUnit API contracts`

**Checklist:**
- [ ] OrgUnitCreateRequest
- [ ] OrgUnitUpdateRequest
- [ ] OrgUnitResponse
- [ ] OrgUnitListResponse
- [ ] OrgUnitFilters (page, page_size, search, type, parent_id)
- [ ] Field validators for code, name
- [ ] Test: Validation works

**Code Reference:**
```python
# Copy from: api_gateway/contracts/v1/core/department.py
# Remove workspace_id
# Add type field with enum
```

---

#### **Task 1.6: Create OrgUnit Mapper** (30 min)
**File:** `api_gateway/mappers/core/org_unit.py`
**Description:** Entity to response mapping
**Testing:** Mapper transforms entities correctly
**Commit:** `feat(backend): add OrgUnit mapper`

**Checklist:**
- [ ] to_response_dict: Entity → Dict
- [ ] to_list_response_dict: List[Entity] → List[Dict]
- [ ] Enrich with: full_path, level, manager_name, children_count
- [ ] Test: Mapping works

---

#### **Task 1.7: Create OrgUnit Router** (2 hours)
**File:** `api_gateway/routers/core/org_unit.py`
**Description:** REST API endpoints
**Testing:** All endpoints work
**Commit:** `feat(backend): add OrgUnit API endpoints`

**Checklist:**
- [ ] POST /org-units (create)
- [ ] GET /org-units (list with filters)
- [ ] GET /org-units/{id} (get by id)
- [ ] PUT /org-units/{id} (update)
- [ ] DELETE /org-units/{id} (delete)
- [ ] GET /org-units/tree (hierarchical tree)
- [ ] Permission checks
- [ ] Test: All endpoints work

**Code Reference:**
```python
# Copy from: api_gateway/routers/core/department.py
# Simplify (no workspace scoping)
# Use router → contract → mapper → service → repository pattern
```

---

#### **Task 1.8: Register OrgUnit Router** (5 min)
**File:** `api_gateway/main.py`
**Description:** Add router to FastAPI app
**Testing:** Endpoints accessible
**Commit:** `feat(backend): register OrgUnit router`

**Checklist:**
- [ ] Import org_unit router
- [ ] app.include_router(org_unit_router, prefix=f"{API_V1_STR}/core")
- [ ] Test: GET /api/v1/core/org-units returns 200

---

#### **Task 1.9: Enhance AccountMembership** (1 hour)
**File:** `core_platform/entities/core/memberships.py`
**Description:** Add primary_org_unit_id field
**Testing:** Can set primary org unit
**Commit:** `feat(backend): add primary_org_unit_id to AccountMembership`

**Checklist:**
- [ ] Add primary_org_unit_id field (nullable, FK to org_units)
- [ ] Add relationship to OrgUnit
- [ ] Migration: alter account_memberships
- [ ] Test: Can set and retrieve primary org unit

---

#### **Task 1.10: Add enabled_playbooks to Account** (1 hour)
**File:** `core_platform/entities/core/account.py`
**Description:** Move playbooks from workspace to account level
**Testing:** Accounts have playbooks
**Commit:** `feat(backend): add enabled_playbooks to Account`

**Checklist:**
- [ ] Add enabled_playbooks JSONB field
- [ ] Default: ['capex_iq', 'field_iq', 'knowledge_hub']
- [ ] Migration: alter accounts
- [ ] Seed: Set playbooks for existing accounts
- [ ] Test: Can read/write playbooks

---

### **PHASE 2: Frontend Foundation (Days 3-4)**

#### **Task 2.1: Add OrgUnit TypeScript Types** (30 min)
**File:** `packages/compliance-iq/src/client/types.ts`
**Description:** TypeScript interfaces for OrgUnit
**Testing:** Types compile
**Commit:** `feat(frontend): add OrgUnit TypeScript types`

**Checklist:**
- [ ] OrgUnit interface
- [ ] OrgUnitQueryParams
- [ ] CreateOrgUnitRequest
- [ ] UpdateOrgUnitRequest
- [ ] OrgUnitListResponse
- [ ] Test: Types are valid

**Code:**
```typescript
export interface OrgUnit {
    id: string;
    account_id: string;
    code: string;
    name: string;
    description?: string;
    type: 'location' | 'division' | 'department' | 'team' | 'function' | 'cost_center';
    parent_id?: string | null;
    manager_id?: string | null;
    manager_name?: string;
    annual_budget?: number;
    cost_center?: string;
    is_active: boolean;
    full_path?: string;
    level?: number;
    children_count?: number;
    created_at: string;
    updated_at?: string;
}

export interface OrgUnitQueryParams {
    page?: number;
    page_size?: number;
    search?: string;
    type?: string;
    parent_id?: string | null;
    include_inactive?: boolean;
}

export interface CreateOrgUnitRequest {
    code: string;
    name: string;
    description?: string;
    type: 'location' | 'division' | 'department' | 'team' | 'function' | 'cost_center';
    parent_id?: string | null;
    manager_id?: string | null;
    annual_budget?: number;
    cost_center?: string;
}

export interface UpdateOrgUnitRequest {
    name?: string;
    description?: string;
    parent_id?: string | null;
    manager_id?: string | null;
    annual_budget?: number;
    is_active?: boolean;
}
```

---

#### **Task 2.2: Create OrgUnit API Hooks** (1.5 hours)
**Files:**
- `apps/admin/src/features/org-units/api/use-fetch-org-units.ts`
- `apps/admin/src/features/org-units/api/use-mutate-create-org-unit.ts`
- `apps/admin/src/features/org-units/api/use-mutate-update-org-unit.ts`
- `apps/admin/src/features/org-units/api/use-delete-org-unit.ts`

**Description:** React Query hooks for API calls
**Testing:** Hooks fetch data
**Commit:** `feat(frontend): add OrgUnit API hooks`

**Checklist:**
- [ ] useFetchOrgUnits (with filters)
- [ ] useMutateCreateOrgUnit
- [ ] useMutateUpdateOrgUnit
- [ ] useDeleteOrgUnit
- [ ] Proper query keys for caching
- [ ] Error handling
- [ ] Test: API calls work

**Code Reference:**
```typescript
// Copy from: apps/admin/src/features/auth/api/useFetchDepartments.ts
// Update endpoints to /org-units
```

---

#### **Task 2.3: Create OrgUnitsContext** (1 hour)
**File:** `apps/admin/src/providers/OrgUnitsContext.tsx`
**Description:** Context provider for state management
**Testing:** Context provides state
**Commit:** `feat(frontend): add OrgUnitsContext provider`

**Checklist:**
- [ ] State: pagination, search, typeFilter
- [ ] useFetchOrgUnits integration
- [ ] Memoized callbacks
- [ ] Export useOrgUnits hook
- [ ] Test: Context works

**Code Reference:**
```typescript
// Copy from: apps/admin/src/providers/DepartmentsIQContext.tsx (current branch!)
// Remove workspace filter
// Add type filter
```

---

#### **Task 2.4: Create OrgUnitsList Component** (1.5 hours)
**File:** `apps/admin/src/features/org-units/ui/OrgUnitsList.tsx`
**Description:** DataTable component for listing org units
**Testing:** List renders correctly
**Commit:** `feat(frontend): add OrgUnitsList component`

**Checklist:**
- [ ] DataTable with columns: name, type, hierarchy, manager, budget, status
- [ ] Type badge with colors (location=blue, division=purple, dept=green, team=orange)
- [ ] Hierarchy column (parent info)
- [ ] Edit/Delete actions
- [ ] Empty state
- [ ] Test: Renders with data

**Code Reference:**
```typescript
// Copy from: apps/admin/src/features/departments/ui/DepartmentsList.tsx (current branch!)
// Update columns for type badge
// Remove workspace column
```

---

#### **Task 2.5: Create AddOrgUnitDialog** (1.5 hours)
**File:** `apps/admin/src/features/org-units/ui/AddOrgUnitDialog.tsx`
**Description:** Dialog for creating org units
**Testing:** Can create org units
**Commit:** `feat(frontend): add AddOrgUnitDialog`

**Checklist:**
- [ ] Form fields: code, name, description, type, parent, manager, budget
- [ ] Type selector with icons
- [ ] Parent selector (filtered by account)
- [ ] Manager selector
- [ ] Validation
- [ ] Test: Dialog submits correctly

**Code Reference:**
```typescript
// Copy from: apps/admin/src/features/departments/ui/AddDepartmentDialog.tsx (current branch!)
// Remove workspace_id field
// Add type selector
```

---

#### **Task 2.6: Create EditOrgUnitDialog** (1 hour)
**File:** `apps/admin/src/features/org-units/ui/EditOrgUnitDialog.tsx`
**Description:** Dialog for editing org units
**Testing:** Can edit org units
**Commit:** `feat(frontend): add EditOrgUnitDialog`

**Checklist:**
- [ ] Pre-populated with org unit data
- [ ] Code readonly (can't change after creation)
- [ ] Type readonly (can't change after creation)
- [ ] Can update: name, description, parent, manager, budget
- [ ] Test: Updates work

**Code Reference:**
```typescript
// Copy from: apps/admin/src/features/departments/ui/EditDepartmentDialog.tsx (current branch!)
// Remove workspace field
// Add type field (readonly)
```

---

#### **Task 2.7: Create OrgUnitsListView** (2 hours)
**File:** `apps/admin/app/[slug]/account/org-units/views/OrgUnitsListView.tsx`
**Description:** Main list view page
**Testing:** Page renders and works
**Commit:** `feat(frontend): add OrgUnitsListView page`

**Checklist:**
- [ ] Use OrgUnitsContext
- [ ] HeaderWithContext with breadcrumbs
- [ ] Info alert (explain org units)
- [ ] Type filter dropdown
- [ ] Search input
- [ ] OrgUnitsList component
- [ ] Add/Edit/Delete dialogs integration
- [ ] Empty state
- [ ] Test: Full CRUD works

**Code Reference:**
```typescript
// Copy from: apps/admin/app/[slug]/account/departments/views/DepartmentsListView.tsx (current branch!)
// Remove workspace filter
// Add type filter
// Update styling (tokens.layout)
```

---

#### **Task 2.8: Create OrgUnits Page** (30 min)
**File:** `apps/admin/app/[slug]/account/org-units/page.tsx`
**Description:** Page wrapper with provider
**Testing:** Page accessible via route
**Commit:** `feat(frontend): add OrgUnits page route`

**Checklist:**
- [ ] Import OrgUnitsContext provider
- [ ] Import OrgUnitsListView
- [ ] Setup IQPanel structure
- [ ] Export default page
- [ ] Test: Navigate to /[slug]/account/org-units

**Code Reference:**
```typescript
// Copy from: apps/admin/app/[slug]/account/departments/page.tsx (current branch!)
// Replace Departments with OrgUnits
```

---

### **PHASE 3: Account-Level Playbooks (Day 5)**

#### **Task 3.1: Add enabled_playbooks Migration** (30 min)
**File:** `alembic/versions/xxx_add_account_enabled_playbooks.py`
**Description:** Add enabled_playbooks to accounts table
**Testing:** Field exists and works
**Commit:** `feat(backend): add enabled_playbooks to Account`

**Checklist:**
- [ ] Add enabled_playbooks JSONB column
- [ ] Set default: ['capex_iq', 'field_iq', 'knowledge_hub']
- [ ] Migration for existing accounts
- [ ] Test: Can read/write playbooks

---

#### **Task 3.2: Update Account Entity** (15 min)
**File:** `core_platform/entities/core/account.py`
**Description:** Add enabled_playbooks field
**Testing:** Entity has field
**Commit:** `feat(backend): add enabled_playbooks field to Account entity`

---

#### **Task 3.3: Update Account API** (30 min)
**File:** `api_gateway/routers/core/account.py`
**Description:** Return enabled_playbooks in account response
**Testing:** API returns playbooks
**Commit:** `feat(backend): include enabled_playbooks in Account API response`

---

#### **Task 3.4: Update Frontend Account Types** (15 min)
**File:** `packages/compliance-iq/src/client/types.ts`
**Description:** Add enabled_playbooks to Account type
**Testing:** Types compile
**Commit:** `feat(frontend): add enabled_playbooks to Account type`

---

### **PHASE 4: Update Users Page (Day 6)**

#### **Task 4.1: Update AccountMembership Types** (15 min)
**File:** `packages/compliance-iq/src/client/types.ts`
**Description:** Add primary_org_unit_id
**Testing:** Types compile
**Commit:** `feat(frontend): add primary_org_unit_id to AccountMembership types`

---

#### **Task 4.2: Update Users Dialogs** (1 hour)
**Files:**
- `packages/compliance-iq/src/ui/user/AddUserDialog.tsx`
- `packages/compliance-iq/src/ui/user/InviteUserDialog.tsx`
- `packages/compliance-iq/src/ui/user/EditUserDialog.tsx`

**Description:** Replace workspace/dept with org_unit selector
**Testing:** Dialogs work with org units
**Commit:** `feat(frontend): update user dialogs to use OrgUnits`

**Checklist:**
- [ ] Remove workspace_ids field
- [ ] Remove department_ids field
- [ ] Add primary_org_unit_id field (optional)
- [ ] Add org unit selector dropdown
- [ ] Test: Can create/edit users with org unit

**Code Reference:**
```typescript
// Already have clean dialogs in current branch!
// Just replace workspace selector with org_unit selector
```

---

#### **Task 4.3: Update UsersIQView** (30 min)
**File:** `apps/admin/app/[slug]/account/users/views/UsersIQView.tsx`
**Description:** Remove workspace/dept, add org unit
**Testing:** User CRUD works
**Commit:** `feat(frontend): simplify UsersIQView with OrgUnits`

**Checklist:**
- [ ] Replace useFetchWorkspaces with useFetchOrgUnits
- [ ] Pass orgUnits to dialogs
- [ ] Update submit handlers
- [ ] Test: User creation/editing works

---

### **PHASE 5: Simplify Landing Pages (Day 7)**

#### **Task 5.1: Remove Workspace Enablement** (1 hour)
**File:** `apps/admin/app/[slug]/account/views/AccountIQLanding.tsx`
**Description:** Show all playbooks immediately, no workspace enablement
**Testing:** Playbooks always visible
**Commit:** `feat(frontend): show all playbooks at account level`

**Checklist:**
- [ ] Remove "Enable in Workspace" dialog
- [ ] Show all account.enabled_playbooks
- [ ] Click playbook → go directly to it
- [ ] Test: Can access playbooks immediately

---

#### **Task 5.2: Update LeftNav** (2 hours)
**File:** `apps/admin/src/ui/LeftNav/LeftNav.tsx`
**Description:** Remove workspace logic, show playbooks directly
**Testing:** Nav shows playbooks
**Commit:** `feat(frontend): simplify LeftNav - remove workspace logic`

**Checklist:**
- [ ] Remove workspace selector
- [ ] Show all enabled playbooks
- [ ] Remove workspace enablement flow
- [ ] Optional: Add org unit filter
- [ ] Test: Nav works correctly

**Code Reference:**
```typescript
// Can reference old LeftNav from reference branch
// Simplify heavily
```

---

### **PHASE 6: Update Playbook Pages (Day 8)**

#### **Task 6.1: Update Proposals Page** (1 hour)
**File:** `apps/admin/app/capex-proposal/ProposalsList.tsx`
**Description:** Replace workspace filter with org unit filter
**Testing:** Filtering works
**Commit:** `feat(frontend): add org unit filter to proposals`

**Checklist:**
- [ ] Remove workspace filter
- [ ] Add org unit filter
- [ ] Update API params
- [ ] Test: Can filter by org unit

---

#### **Task 6.2: Update Knowledge Pages** (1 hour)
**Files:** Multiple knowledge pages
**Description:** Replace workspace filter with org unit filter
**Testing:** Filtering works
**Commit:** `feat(frontend): add org unit filter to knowledge pages`

---

#### **Task 6.3: Update Analytics Pages** (1 hour)
**Files:** Analytics pages
**Description:** Replace workspace with org unit
**Testing:** Analytics show org unit data
**Commit:** `feat(frontend): update analytics for org units`

---

### **PHASE 7: Cleanup & Migration (Day 9-10)**

#### **Task 7.1: Add Data Migration Script** (2 hours)
**File:** `scripts/migrate_workspace_dept_to_org_units.py`
**Description:** Copy existing workspace/dept data to org units
**Testing:** Migration completes successfully
**Commit:** `feat(backend): add workspace/dept to org_unit migration script`

**Checklist:**
- [ ] Copy workspaces → org_units (type: business_unit)
- [ ] Copy departments → org_units (type: department)
- [ ] Update parent_id references
- [ ] Update user primary_workspace → primary_org_unit
- [ ] Test: Data migrated correctly

---

#### **Task 7.2: Deprecate Old Endpoints** (1 hour)
**Files:** Old routers
**Description:** Add deprecation warnings
**Testing:** Warnings logged
**Commit:** `feat(backend): deprecate workspace/department endpoints`

**Checklist:**
- [ ] Add deprecation headers
- [ ] Log warnings
- [ ] Update documentation
- [ ] Test: Warnings appear

---

#### **Task 7.3: Remove Old Frontend Pages** (1 hour)
**Files:**
- Delete WorkspacesPage
- Delete DepartmentsPage

**Description:** Remove old pages
**Testing:** Routes redirect correctly
**Commit:** `feat(frontend): remove old workspace/department pages`

---

#### **Task 7.4: Drop Old Tables** (30 min)
**File:** Migration
**Description:** Drop workspace_memberships, department_memberships, (optionally workspaces, departments)
**Testing:** App still works
**Commit:** `feat(backend): drop old membership tables`

---

#### **Task 7.5: Final Testing & Documentation** (2 hours)
**Description:** End-to-end testing
**Commit:** `docs: update README with new OrgUnit architecture`

---

## 📊 Summary

### **Total Tasks: 28 small tasks**
### **Total Time: ~25-30 hours**
### **Commits: 28 incremental commits**

### **Benefits:**
- ✅ Each commit is small and testable
- ✅ Can push to dev after each task
- ✅ Can review each piece independently
- ✅ Easy to rollback if needed
- ✅ Reference branch available for patterns

---

## 🚀 **Ready to Start?**

I'll begin with **Task 1.1: Create OrgUnit Entity**

Shall I proceed? 🎯

