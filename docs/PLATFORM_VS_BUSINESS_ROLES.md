# Platform Roles vs Business Roles - Design Analysis

**Date:** October 26, 2025
**Context:** Approval system needs to understand both role types

---

## 🎯 **The Core Question**

When we define an Approval Chain with levels like:
```
L1: GM (General Manager)
L2: VP (Vice President)
L3: EVP (Executive Vice President)
```

**What type of roles are these?**
- Platform Roles? (system.admin, finance.viewer, etc.)
- Business Roles? (HOD, SPG, GM, VP, CEO)
- Both?
- Something else?

---

## 📊 **Current System**

### **Platform Roles**
**Purpose:** System-level permissions (RBAC)
**Examples:** `system.admin`, `finance.approver`, `capex.viewer`
**Scope:** Account-level
**Assignment:** Via User Roles (`user_roles` table)
**Used For:**
- ✅ Page access control
- ✅ API endpoint permissions
- ✅ Feature visibility
- ❌ NOT for business workflow approvals

**Table:** `roles` (platform roles)
**Assignment Table:** `user_roles`
**Fields:**
```
Role {
  id, name, code, permissions[], is_system_role
}
```

---

### **Business Roles**
**Purpose:** Business context/responsibilities
**Examples:** `HOD`, `SPG`, `GM`, `VP`, `CEO`
**Scope:** Department, Workspace, or Account
**Assignment:** Via Role Mappings (`role_maps` table)
**Used For:**
- ✅ Approval routing (workflows)
- ✅ Business logic (who approves what)
- ✅ Dynamic role resolution
- ❌ NOT for system permissions

**Table:** `business_roles`
**Assignment Table:** `role_maps`
**Fields:**
```
BusinessRole {
  id, account_id, playbook_id, code, name, category, scope
}

RoleMap {
  id, business_role_id, user_id, department_id, workspace_id
}
```

---

## 🤔 **The Approval Chain Dilemma**

### **Current Implementation**

In `ApprovalLevel` entity:
```python
class ApprovalLevel(BaseEntity, StandardEntityMixin):
    chain_id: UUID
    level_order: int
    role_code: str        # ← What is this? Platform or Business?
    role_title: str       # ← Just a label?
```

**Problem:**
- `role_code` is a string (e.g., "GM", "VP")
- No FK to `roles` table (platform roles)
- No FK to `business_roles` table (business roles)
- **It's just a label!** 🚨

---

## 💡 **Design Options**

### **Option A: Business Roles Only** (Recommended)

**Rationale:**
- Approval chains are **business workflows**, not system permissions
- GM, VP, CEO are **business titles**, not platform permissions
- Platform roles (system.admin) should NOT be in approval flows

**Changes:**
```python
class ApprovalLevel(BaseEntity, StandardEntityMixin):
    chain_id: UUID
    level_order: int
    business_role_id: UUID  # ← FK to business_roles
    sla_hours: int | None
    can_delegate: bool
```

**Benefits:**
- ✅ Type-safe role references
- ✅ Cannot create chain with invalid role
- ✅ Can enforce that role exists
- ✅ Clear separation of concerns

**Workflow:**
```
1. Create Business Role: "GM" (General Manager)
2. Create Approval Chain with Level 1 → Select "GM" from dropdown
3. Create Role Mapping: John → GM → Marketing Dept
4. Submit proposal from Marketing
5. System resolves: Marketing → GM → John
6. Route approval to John
```

---

### **Option B: Keep String (Current)**

**Rationale:**
- Maximum flexibility
- No FK constraints
- Can use any code

**Problems:**
- ❌ No validation (can type "XYZ" and break system)
- ❌ No link to actual users
- ❌ Cannot enforce role existence
- ❌ Manual resolution at runtime

**Current Workflow:**
```
1. Create Approval Chain with "GM" (just a string)
2. Create Business Role "GM" separately
3. Hope they match! 🤞
4. At runtime, resolve "GM" → business_role → role_map → user
5. If "GM" doesn't exist → approval fails
```

---

### **Option C: Hybrid (String + Validation)**

**Rationale:**
- Keep string flexibility
- Add validation layer

**Implementation:**
```python
class ApprovalLevel:
    role_code: str           # String for flexibility
    role_type: str = "business"  # "business" or "platform"

# Validation at create/update:
if role_type == "business":
    business_role = await repo.find_by_code(role_code)
    if not business_role:
        raise ValidationError(f"Business role '{role_code}' not found")
```

**Benefits:**
- ✅ Flexible (string-based)
- ✅ Validated (must exist)
- ⚠️ Still no FK (orphan risk)

---

### **Option D: Dual Support**

**Rationale:**
- Support both platform and business roles
- Let user choose

**Implementation:**
```python
class ApprovalLevel:
    level_order: int
    role_type: str  # "platform" or "business"
    platform_role_id: UUID | None  # FK to roles
    business_role_id: UUID | None  # FK to business_roles

    # Constraint: exactly one must be set
```

**Problems:**
- ❌ Complex (two FKs)
- ❌ Confusing UX (which to use?)
- ❌ Platform roles shouldn't be in workflows

---

## 🎯 **My Recommendation: Option A (Business Roles Only)**

### **Why?**

1. **Clear Separation:**
   - **Platform Roles** → System permissions (RBAC)
   - **Business Roles** → Workflow approvals (BPM)

2. **Type Safety:**
   - FK constraint ensures role exists
   - Cannot create invalid chains

3. **Better UX:**
   - Dropdown shows available business roles
   - No manual typing errors
   - Clear role selection

4. **Audit Trail:**
   - Track which business role approved
   - Link to role mappings
   - Full traceability

---

## 🔄 **Required Changes**

### **1. Update ApprovalLevel Entity**

**Before:**
```python
class ApprovalLevel(BaseEntity, StandardEntityMixin):
    chain_id: UUID
    level_order: int
    role_code: str        # ← String
    role_title: str       # ← Just a label
```

**After:**
```python
class ApprovalLevel(BaseEntity, StandardEntityMixin):
    chain_id: UUID
    level_order: int
    business_role_id: UUID  # ← FK to business_roles
    sla_hours: int | None
    can_delegate: bool

    # Relationship
    business_role = relationship("BusinessRole")
```

---

### **2. Update Create Chain Dialog**

**Before:**
```tsx
<Input
  value={level.role_code}
  onChange={(e) => handleUpdateLevel(index, 'role_code', e.target.value.toUpperCase())}
  placeholder="Code (e.g., GM)"
/>
<Input
  value={level.role_title}
  onChange={(e) => handleUpdateLevel(index, 'role_title', e.target.value)}
  placeholder="Title (e.g., General Manager)"
/>
```

**After:**
```tsx
<Select
  value={level.business_role_id}
  onValueChange={(value) => handleUpdateLevel(index, 'business_role_id', value)}
>
  <SelectTrigger>
    <SelectValue placeholder="Select business role..." />
  </SelectTrigger>
  <SelectContent>
    {businessRoles.map(role => (
      <SelectItem key={role.id} value={role.id}>
        {role.code} - {role.name}
      </SelectItem>
    ))}
  </SelectContent>
</Select>
```

---

### **3. Update Table Display**

**Before:**
```tsx
const flow = chain.levels
  .map(l => l.role_code)  // ← String
  .join(' → ');
```

**After:**
```tsx
const flow = chain.levels
  .map(l => l.business_role.code)  // ← From relationship
  .join(' → ');
```

---

### **4. Migration Required**

```sql
-- Add business_role_id column
ALTER TABLE approval_levels
  ADD COLUMN business_role_id UUID;

-- Add FK constraint
ALTER TABLE approval_levels
  ADD CONSTRAINT fk_approval_levels_business_role
  FOREIGN KEY (business_role_id)
  REFERENCES business_roles(id)
  ON DELETE RESTRICT;  -- Prevent deletion of roles in use

-- Data migration (if any existing data):
-- For each approval_level:
--   1. Find business_role WHERE code = role_code
--   2. Update business_role_id
--   3. Remove role_code and role_title columns
```

---

## 🎨 **Updated UI Design**

### **Approval Chains Table**

| Name | Description | Roles | Levels | Status |
|------|-------------|-------|--------|--------|
| GM Only | Single-level | GM | 1 | Active |
| Standard | Two-level | GM → VP | 2 | Active |
| Full Executive | Complete chain | GM → VP → EVP → CEO | 4 | Active |

---

### **Create Chain Dialog**

```
Chain Name *: [Standard Executive Approval_____]
Description:  [For high-value proposals________]

Approval Levels *                  [+ Add Level]

┌─────────────────────────────────────────────┐
│ [L1]                              [X]       │
│ Business Role: [GM - General Manager ▼]    │
│ SLA Hours:     [24_____] (optional)        │
│ ☐ Can Delegate                             │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│ [L2]                              [X]       │
│ Business Role: [VP - Vice President ▼]     │
│ SLA Hours:     [48_____] (optional)        │
│ ☐ Can Delegate                             │
└─────────────────────────────────────────────┘

                        [Cancel] [Create Chain]
```

---

## 🚨 **Impact Analysis**

### **Breaking Changes**

1. **Database:**
   - ✅ Add `business_role_id` column
   - ✅ Remove `role_code` and `role_title` columns
   - ✅ Migration needed

2. **Backend:**
   - ✅ Update `ApprovalLevel` entity
   - ✅ Update repository to eager load `business_role`
   - ✅ Update service to validate business role exists
   - ✅ Update mapper to include business role in response

3. **Frontend:**
   - ✅ Update Create/Edit dialogs (dropdown instead of text inputs)
   - ✅ Add `useFetchBusinessRoles` to dialog
   - ✅ Update table display to show `business_role.code`
   - ✅ Update TypeScript types

4. **Existing Data:**
   - ⚠️ If any chains exist, migration will fail if business roles don't exist
   - Solution: Create business roles first OR allow null temporarily

---

## ✅ **Benefits of This Change**

1. **Type Safety:**
   - Cannot create chain with invalid role
   - FK constraint enforces data integrity

2. **Better UX:**
   - Dropdown shows available business roles
   - No typos (GM vs Gm vs gm)
   - Consistent role codes across system

3. **Traceability:**
   - Direct link: ApprovalLevel → BusinessRole → RoleMap → User
   - Clear audit trail
   - Easy to query "which chains use this role?"

4. **Validation:**
   - Cannot delete business role if used in active chains
   - System enforces role existence
   - Prevents orphaned references

5. **Extensibility:**
   - Can add role attributes (SLA from business role)
   - Can show role descriptions
   - Can filter chains by role

---

## 🔄 **Updated Complete Flow**

```
1. CREATE BUSINESS ROLES
   ├─ GM (General Manager) - Department scope
   ├─ VP (Vice President) - Department scope
   ├─ EVP (Executive VP) - Workspace scope
   └─ CEO (Chief Executive Officer) - Account scope

2. CREATE APPROVAL CHAINS (using business roles)
   ├─ "GM Only" → [GM]
   ├─ "Standard" → [GM, VP]
   └─ "Full Executive" → [GM, VP, EVP, CEO]

3. CREATE APPROVAL THRESHOLDS (apply chains to conditions)
   ├─ "₹0-5L Any" → use "GM Only" chain
   ├─ "₹5-15L Budgeted" → use "Standard" chain
   └─ "₹20L+ Any" → use "Full Executive" chain

4. ASSIGN USERS TO BUSINESS ROLES (role mappings)
   ├─ John → GM → Marketing Dept
   ├─ Sarah → VP → Marketing Dept
   └─ Mike → EVP → Workspace: Delhi Airport

5. SUBMIT PROPOSAL
   ├─ Amount: ₹12L
   ├─ Budget Status: Budgeted
   ├─ Department: Marketing
   └─ System resolves:
       → Matches "₹5-15L Budgeted" matrix
       → Uses "Standard" chain
       → Levels: [GM, VP]
       → Resolves GM in Marketing → John
       → Resolves VP in Marketing → Sarah
       → Routes approval requests to John and Sarah
```

---

## ❓ **Questions to Decide**

### **1. Should we change the entity now or later?**

**Option A: Change Now** (before any data exists)
- ✅ Clean implementation
- ✅ No migration complexity
- ✅ Proper design from start
- ⏱️ Requires immediate work

**Option B: Change Later** (after testing current design)
- ✅ Faster to test current implementation
- ✅ Can validate concept first
- ❌ Migration needed later
- ❌ Potential data loss/conversion

**My Recommendation:** **Change now** (we have no production data yet)

---

### **2. What about Platform Roles in approvals?**

**Should a Platform Role (e.g., `system.admin`) be an approver?**

**No, I don't think so:**
- Platform roles are for **permissions**, not **business workflows**
- Approvals should route to **business titles** (GM, VP), not **system permissions**
- Example:
  - ❌ Bad: "This proposal needs approval from someone with `finance.approver` permission"
  - ✅ Good: "This proposal needs approval from the GM of Marketing dept"

**Exception:**
- For internal/admin approvals (e.g., workflow template changes), platform roles might make sense
- But for CapEx proposals, use business roles

---

### **3. How do we handle role scope?**

**Business Roles have scope:**
- `department` - Role applies to a specific department
- `workspace` - Role applies to a specific workspace
- `account` - Role applies to entire account

**In Approval Chain:**
- Level 1 (GM) → Department scope (resolves to GM of proposal's department)
- Level 2 (VP) → Department scope (resolves to VP of proposal's department)
- Level 3 (EVP) → Workspace scope (resolves to EVP of proposal's workspace)
- Level 4 (CEO) → Account scope (resolves to account-level CEO)

**This is already handled by RoleMap's scope fields!**
```
RoleMap {
  user_id, business_role_id, department_id, workspace_id
}
```

---

## 🎯 **Proposed Final Design**

### **1. ApprovalLevel Entity**

```python
class ApprovalLevel(BaseEntity, StandardEntityMixin):
    """
    Individual level in an approval chain.
    References a BusinessRole, not a Platform Role.
    """
    id: UUID
    chain_id: UUID
    level_order: int                # 1, 2, 3... (sequence)
    business_role_id: UUID          # FK to business_roles ✅ NEW
    sla_hours: int | None           # Optional SLA
    can_delegate: bool = False      # Future: allow delegation
    is_parallel: bool = False       # Future: parallel approvals

    # Relationships
    chain = relationship("ApprovalChain", back_populates="levels")
    business_role = relationship("BusinessRole")  # ✅ NEW

    # Removed fields:
    # role_code: str  ❌ REMOVED
    # role_title: str ❌ REMOVED
```

---

### **2. Create Chain Dialog**

**Level Input (Updated):**
```tsx
{levels.map((level, index) => (
  <div key={index} className="p-3 bg-muted/30 rounded-md">
    <div className="flex items-center gap-2 mb-2">
      <Badge>L{index + 1}</Badge>
      {levels.length > 1 && <Button onClick={() => removeLevel(index)}>×</Button>}
    </div>

    {/* Business Role Selector */}
    <div className="space-y-2">
      <Label>Business Role *</Label>
      <Select
        value={level.business_role_id}
        onValueChange={(v) => handleUpdateLevel(index, 'business_role_id', v)}
      >
        <SelectTrigger className="h-9 text-sm">
          <SelectValue placeholder="Select role..." />
        </SelectTrigger>
        <SelectContent>
          {businessRoles.map(role => (
            <SelectItem key={role.id} value={role.id} className="text-sm">
              <div className="flex flex-col">
                <span className="font-medium">{role.code} - {role.name}</span>
                <span className="text-xs text-muted-foreground">
                  {role.scope} scope
                </span>
              </div>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>

    {/* Optional: SLA Hours */}
    <div className="space-y-2 mt-2">
      <Label>SLA Hours (optional)</Label>
      <Input
        type="number"
        value={level.sla_hours || ''}
        onChange={(e) => handleUpdateLevel(index, 'sla_hours', e.target.value)}
        placeholder="24"
        className="h-8 text-xs"
      />
    </div>

    {/* Optional: Can Delegate */}
    <div className="flex items-center space-x-2 mt-2">
      <Checkbox
        id={`delegate-${index}`}
        checked={level.can_delegate}
        onCheckedChange={(checked) => handleUpdateLevel(index, 'can_delegate', checked)}
      />
      <Label htmlFor={`delegate-${index}`} className="text-xs">
        Can delegate to another user
      </Label>
    </div>
  </div>
))}
```

---

### **3. Updated Table Display**

**Approval Flow Column:**
```tsx
{
  key: 'levels',
  label: 'Approval Flow',
  render: (chain: ApprovalChain) => {
    const flow = chain.levels
      .sort((a, b) => a.level_order - b.level_order)
      .map(l => l.business_role.code)  // ← From relationship
      .join(' → ');

    return (
      <div className="flex items-center gap-2">
        <GitBranch className="h-3 w-3 text-blue-600" />
        <span className="font-mono text-xs">{flow}</span>
        <Badge variant="outline" className="text-xs">
          {chain.levels.length} levels
        </Badge>
      </div>
    );
  }
}
```

**OR: Separate Roles Column:**

| Name | Description | Roles | Levels | Status |
|------|-------------|-------|--------|--------|
| Standard Approval | For medium-value | GM, VP | 2 | Active |
| Full Executive | Complete chain | GM, VP, EVP, CEO | 4 | Active |

---

## 🔄 **Migration Path**

### **Step 1: Add business_role_id (Nullable)**

```python
# Migration 1: Add column
op.add_column('approval_levels',
    sa.Column('business_role_id', UUID, nullable=True)
)
```

### **Step 2: Create Business Roles**

```sql
-- For existing chains with role_code='GM':
INSERT INTO business_roles (account_id, code, name, category, scope)
VALUES (account_id, 'GM', 'General Manager', 'approval', 'department');
```

### **Step 3: Populate business_role_id**

```python
# For each approval_level:
#   role_code = 'GM'
#   Find business_role WHERE code = 'GM'
#   Update business_role_id = business_role.id
```

### **Step 4: Make business_role_id Required**

```python
# Migration 2: Make NOT NULL
op.alter_column('approval_levels', 'business_role_id',
    nullable=False
)

# Drop old columns
op.drop_column('approval_levels', 'role_code')
op.drop_column('approval_levels', 'role_title')
```

---

## 📋 **Your Decision**

**What should we do?**

**A)** Change to Business Roles now (FK to business_roles) 👈 **My recommendation**
**B)** Keep string-based for now, change later
**C)** Hybrid (string + validation)
**D)** Support both Platform and Business roles
**E)** Something else (your vision?)

---

**This is a critical architectural decision!**

Let me know your preference and I'll implement it immediately. 🚀

