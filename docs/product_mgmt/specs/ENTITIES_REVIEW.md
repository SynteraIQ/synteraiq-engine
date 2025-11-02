# 🔍 Cross-Utilization Entities Review

**Created:** 2025-01-15  
**Status:** Ready for Review  
**Files:** 5 entities created

---

## 📋 **Entities Created**

### **1. BusinessRole** ✅
**File:** `core_platform/entities/playbook/business_role.py`

**Purpose:** Define business responsibilities at account level

**Key Fields:**
```python
account_id: UUID
playbook_id: Optional[UUID]  # Global or playbook-specific
code: str                     # "HOD", "SPG", "CEO"
name: str                     # "Head of Department"
scope: str                    # "account", "workspace", "department", "project"
category: Optional[str]       # "finance", "operations", "hr"
```

**Design Decisions:**
- ✅ Optional playbook_id (can be global or playbook-specific)
- ✅ Unique constraint on (account_id, code, playbook_id)
- ✅ Scope field for hierarchical roles
- ✅ Helper methods: is_global(), is_playbook_specific()

**Examples:**
```python
# Global CEO role
BusinessRole(code="CEO", name="Chief Executive Officer", playbook_id=None)

# CapEx-specific HOD
BusinessRole(code="HOD", name="Head of Department", playbook_id=capex_id)

# HR-specific HOD  
BusinessRole(code="HOD", name="Head of Department", playbook_id=hr_id)
```

---

### **2. RoleMap** ✅
**File:** `core_platform/entities/playbook/role_map.py`

**Purpose:** Map BusinessRoles to Users in specific contexts

**Key Fields:**
```python
account_id: UUID
workspace_id: Optional[UUID]
department_id: Optional[UUID]
playbook_id: Optional[UUID]
business_role_id: UUID
user_id: UUID
valid_from: Optional[datetime]
valid_to: Optional[datetime]
is_primary: bool
```

**Design Decisions:**
- ✅ Context-aware (workspace, department, playbook)
- ✅ Time-bounded assignments
- ✅ Primary/fallback support
- ✅ Unique constraint on primary mappings
- ✅ Helper methods: is_valid_at(), is_active()

**Resolution Hierarchy (most specific to least specific):**
1. account + workspace + department + playbook + role
2. account + workspace + playbook + role
3. account + playbook + role
4. account + role (global)

**Examples:**
```python
# Neha is HOD for CapEx in IT dept at Airports
RoleMap(
    business_role_id=hod_capex_id,
    user_id=neha_id,
    workspace_id=airports_id,
    department_id=it_id,
    playbook_id=capex_id
)

# Manish is SPG for CapEx globally
RoleMap(
    business_role_id=spg_id,
    user_id=manish_id,
    workspace_id=None,
    department_id=None,
    playbook_id=capex_id
)
```

---

### **3. BudgetAllocation** (Enhanced) ✅
**File:** `core_platform/entities/finance/budget_allocation.py`

**Purpose:** Universal budget tracking for any entity

**Key Changes:**
```python
# NEW - Polymorphic entity reference
entity_type: Optional[str]  # 'Department', 'AOPProject', 'Workspace', 'CapExProposal'
entity_id: Optional[UUID]

# DEPRECATED (kept for backward compatibility)
project_id: Optional[UUID]
```

**Design Decisions:**
- ✅ Polymorphic design (any entity can have budget)
- ✅ No playbook_id (budgets are universal resources)
- ✅ Backward compatible (kept project_id)
- ✅ Existing fields unchanged

**Examples:**
```python
# Department budget
BudgetAllocation(entity_type="Department", entity_id=it_dept_id)

# Project budget
BudgetAllocation(entity_type="AOPProject", entity_id=project_id)

# Workspace pool
BudgetAllocation(entity_type="Workspace", entity_id=workspace_id)

# Proposal budget (receiver)
BudgetAllocation(entity_type="CapExProposal", entity_id=proposal_id)
```

---

### **4. CrossUtilizationRequest** ✅
**File:** `core_platform/entities/finance/cross_utilization_request.py`

**Purpose:** Track budget reallocation requests (workflow activity)

**Key Fields:**
```python
# Scoping
account_id: UUID
workspace_id: UUID
playbook_id: UUID

# Polymorphic trigger (what initiated request)
triggering_entity_type: str  # 'CapExProposal', 'HiringRequest'
triggering_entity_id: UUID

# Polymorphic requester (who needs budget)
requesting_entity_type: str  # 'Department', 'Workspace', 'User', 'Project'
requesting_entity_id: UUID

# Details
type: str                    # 'internal', 'external'
requested_amount: Decimal
total_allocated: Decimal
justification: str
status: str                  # 'draft', 'submitted', 'allocated', 'approved', 'transferred'
initiated_by: UUID
```

**Design Decisions:**
- ✅ Fully polymorphic (both trigger and requester)
- ✅ Playbook-aware (uses manifest configuration)
- ✅ Workflow activity (not standalone approval)
- ✅ Simple status (approvals in workflow system)
- ✅ Helper methods: is_fully_allocated(), has_shortfall(), has_excess()

**Examples:**
```python
# CapEx proposal needs budget for IT department
CrossUtilizationRequest(
    triggering_entity_type="CapExProposal",
    triggering_entity_id=proposal_id,
    requesting_entity_type="Department",
    requesting_entity_id=it_dept_id,
    type="internal",
    playbook_id=capex_playbook_id
)

# Workspace initiative needs cross-department budget
CrossUtilizationRequest(
    triggering_entity_type="WorkspaceInitiative",
    triggering_entity_id=initiative_id,
    requesting_entity_type="Workspace",
    requesting_entity_id=workspace_id,
    type="external",
    playbook_id=ops_playbook_id
)
```

---

### **5. CrossUtilizationAllocation** ✅
**File:** `core_platform/entities/finance/cross_utilization_allocation.py`

**Purpose:** Link requests to actual budget sources

**Key Fields:**
```python
request_id: UUID
donor_budget_id: UUID        # FK to BudgetAllocation
allocated_amount: Decimal
status: str                  # 'pending', 'approved', 'transferred'
allocated_by: UUID

# Denormalized for display
donor_name: str
donor_code: str
donor_available_budget: Decimal
```

**Design Decisions:**
- ✅ Links to BudgetAllocation (universal donor)
- ✅ Multiple allocations per request
- ✅ Denormalized display fields (snapshot)
- ✅ Status tracking per allocation
- ✅ Helper methods: is_pending(), is_transferred()

**Examples:**
```python
# Allocation from Project A
CrossUtilizationAllocation(
    request_id=request_id,
    donor_budget_id=project_a_budget_id,
    allocated_amount=Decimal("800000"),  # ₹8L
    allocated_by=hod_user_id
)

# Allocation from Workspace Pool
CrossUtilizationAllocation(
    request_id=request_id,
    donor_budget_id=workspace_pool_id,
    allocated_amount=Decimal("500000"),  # ₹5L
    allocated_by=hod_user_id
)
```

---

## 🎨 **Entity Relationships**

```
Playbook
  └── BusinessRole (optional playbook_id)
       └── RoleMap (maps role to user)
            └── User

BudgetAllocation (universal)
  ├── entity_type + entity_id (polymorphic)
  └── Used by CrossUtilizationAllocation

CrossUtilizationRequest
  ├── playbook_id → Playbook
  ├── triggering_entity_type + triggering_entity_id (polymorphic)
  ├── requesting_entity_type + requesting_entity_id (polymorphic)
  └── allocations[]
       └── CrossUtilizationAllocation
            └── donor_budget_id → BudgetAllocation
```

---

## ✅ **Design Principles Followed**

1. **Playbook-Aware**
   - BusinessRole: Optional playbook_id
   - RoleMap: Optional playbook_id
   - CrossUtilizationRequest: Required playbook_id
   - BudgetAllocation: No playbook_id (universal resource)

2. **Polymorphic**
   - CrossUtilizationRequest: Trigger + Requester
   - BudgetAllocation: entity_type + entity_id
   - Flexible for any entity type

3. **Context-Aware**
   - RoleMap: workspace, department, playbook scopes
   - Resolution hierarchy for role matching

4. **Backward Compatible**
   - BudgetAllocation: Kept project_id as deprecated

5. **Clean Architecture**
   - No approval fields in CrossUtilizationRequest
   - Workflow system handles approvals
   - Entities are just data

---

## 🔍 **Review Checklist**

### **BusinessRole**
- [x] Has playbook_id (optional)
- [x] Unique constraint on (account, code, playbook)
- [x] Scope field for hierarchy
- [x] Helper methods
- [x] Proper indexes

### **RoleMap**
- [x] Has playbook_id (optional)
- [x] Context fields (workspace, department)
- [x] Time-bounded (valid_from, valid_to)
- [x] Primary/fallback support
- [x] Unique constraint on primary
- [x] Helper methods

### **BudgetAllocation**
- [x] Polymorphic (entity_type + entity_id)
- [x] No playbook_id (universal)
- [x] Backward compatible
- [x] Existing fields unchanged

### **CrossUtilizationRequest**
- [x] Has playbook_id (required)
- [x] Polymorphic trigger
- [x] Polymorphic requester
- [x] Simple status
- [x] No approval fields
- [x] Helper methods

### **CrossUtilizationAllocation**
- [x] Links to BudgetAllocation
- [x] Denormalized display fields
- [x] Status tracking
- [x] Helper methods

---

## 🚀 **Next Steps**

1. Create repositories
2. Create services
3. Create API endpoints
4. Create migrations
5. Test entities

---

## 📝 **Notes**

- All entities follow StandardEntityMixin (created_at, updated_at, etc.)
- All entities have proper indexes for performance
- All entities have __repr__ for debugging
- All foreign keys have proper ondelete behavior
- All entities are ready for Alembic migrations

