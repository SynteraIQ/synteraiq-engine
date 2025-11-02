# 🎯 Playbook ID Strategy

**Purpose:** Document which entities get `playbook_id` and why  
**Status:** ✅ Implemented  
**Date:** 2025-01-15

---

## 📊 **Entity Classification**

### **❌ Core Platform Entities (NO playbook_id)**

These are **cross-playbook** entities used by ALL playbooks:

```python
# Multi-tenancy & Organization
Account          # Owns playbooks
Workspace        # Container for all playbooks
Department       # Used by all playbooks
User             # Works across all playbooks

# Platform Services
Role             # Platform RBAC (not BusinessRole)
Permission       # Platform RBAC
Membership       # Cross-playbook memberships
Notification     # Cross-playbook notifications

# Workflow Infrastructure  
WorkflowRun      # Executes any playbook
ApprovalRequest  # Approvals for any playbook
StepRun          # Steps in any workflow
```

**Reason:** These entities are **foundational** - they exist independent of playbooks.

---

### **✅ Domain/Business Entities (playbook_id REQUIRED)**

These are **playbook-specific** - each instance belongs to ONE playbook:

```python
# CapEx Playbook
CapExProposal.playbook_id: UUID (required)
  # Reason: Uses playbook's workflow, approval rules, forms

AOPProject.playbook_id: UUID (required)
  # Reason: Uses playbook's budget rules, planning config

# HR Playbook (future)
HiringRequest.playbook_id: UUID (required)
RequisitionForm.playbook_id: UUID (required)

# Procurement Playbook (future)  
PurchaseOrder.playbook_id: UUID (required)
VendorQuote.playbook_id: UUID (required)

# Cross-Utilization (generic)
CrossUtilizationRequest.playbook_id: UUID (required)
  # Reason: Uses playbook's manifest configuration
```

**Reason:** These entities **belong to a specific playbook** - different playbooks = different behavior.

---

### **⚙️ Configuration Entities (playbook_id OPTIONAL)**

These can be **global or playbook-specific**:

```python
ApprovalThreshold.playbook_id: Optional[UUID]
  # None → Applies to all playbooks in workspace
  # Set → Applies only to specific playbook

BusinessRole.playbook_id: Optional[UUID]
  # None → Global role (e.g., CEO)
  # Set → Playbook-specific role (e.g., HOD for CapEx vs HR)

RoleMap.playbook_id: Optional[UUID]
  # None → User has role across all playbooks
  # Set → User has role only in specific playbook
```

**Reason:** These provide **flexible configuration** - can be shared or specialized.

---

## 🎯 **Decision Matrix**

| Entity Type | playbook_id | Nullable | Reasoning |
|-------------|-------------|----------|-----------|
| **Core Platform** | ❌ No | N/A | Cross-playbook foundation |
| **Domain/Business** | ✅ Yes | ❌ Required | Playbook-specific behavior |
| **Configuration** | ✅ Yes | ✅ Optional | Global or playbook-specific |

---

## 🔄 **Migration Strategy**

### **Phase 1: New Entities** ✅
Created with playbook_id from the start:
- BusinessRole
- RoleMap
- CrossUtilizationRequest
- CrossUtilizationAllocation

### **Phase 2: Existing Entities** ✅
Added playbook_id via migration:
- CapExProposal (required)
- AOPProject (required)
- ApprovalThreshold (optional)

Backfill strategy:
```sql
-- Create CAPEX playbook if not exists
INSERT INTO playbooks (account_id, code, name, ...)
SELECT account_id, 'CAPEX', 'Capital Expenditure', ...
FROM accounts
WHERE NOT EXISTS (...);

-- Backfill existing CapEx entities
UPDATE capex_proposals SET playbook_id = (
    SELECT id FROM playbooks WHERE code = 'CAPEX' AND account_id = capex_proposals.account_id
);

-- Make mandatory
ALTER TABLE capex_proposals ALTER COLUMN playbook_id SET NOT NULL;
```

---

## 📋 **Examples**

### **CapEx Proposal with Playbook**
```python
# Create proposal
proposal = CapExProposal(
    playbook_id=capex_playbook.id,  # ← Required
    workspace_id=workspace.id,
    department_id=it_dept.id,
    name="Server Upgrade",
    amount=500000
)

# Workflow uses playbook config
approval_roles = proposal.playbook.manifest['approval_workflow']
# → ["HOD", "SPG", "CFO"]
```

### **Cross-Utilization with Playbook**
```python
# Create request
request = CrossUtilizationRequest(
    playbook_id=capex_playbook.id,  # ← Required (uses manifest config)
    triggering_entity_type="CapExProposal",
    triggering_entity_id=proposal.id,
    requesting_entity_type="Department",
    requesting_entity_id=it_dept.id
)

# Get configuration from playbook
config = request.playbook.manifest['cross_utilization']
first_approver_role = config['first_level_approver_role']
# → "HOD"
```

### **BusinessRole (Global vs Playbook-Specific)**
```python
# Global CEO role (all playbooks)
ceo_role = BusinessRole(
    code="CEO",
    name="Chief Executive Officer",
    playbook_id=None  # ← Global
)

# CapEx-specific HOD
capex_hod = BusinessRole(
    code="HOD",
    name="Head of Department",
    playbook_id=capex_playbook.id  # ← Playbook-specific
)

# HR-specific HOD
hr_hod = BusinessRole(
    code="HOD",
    name="Head of Department",  
    playbook_id=hr_playbook.id  # ← Different playbook
)
```

---

## ✅ **Benefits**

1. **Clear Separation**
   - Core platform vs domain entities
   - Global vs playbook-specific config

2. **Flexibility**
   - Some roles global, some playbook-specific
   - Easy to add new playbooks

3. **Testability**
   - Can test each playbook independently
   - No cross-contamination

4. **Scalability**
   - Add HR, Procurement, Tax playbooks easily
   - Each with own rules and entities

---

## 🚀 **Ready for Testing**

All entities now have proper playbook_id strategy:
- Core: No playbook_id
- Domain: Required playbook_id
- Config: Optional playbook_id

Migration backfills existing CapEx data automatically! 🎯
