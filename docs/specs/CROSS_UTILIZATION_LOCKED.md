# 🔒 Cross-Utilization Design - LOCKED DOWN

**Status:** ✅ Design Complete & Locked  
**Date:** 2025-01-15  
**Ready for Implementation:** Yes

---

## 🎯 **Final Architecture**

### **1. CrossUtilizationRequest (Data Entity)**
- **Purpose:** Tracks budget reallocation details
- **Type:** Workflow activity (NOT standalone approval)
- **Polymorphic:** Both triggering & requesting entities

```python
class CrossUtilizationRequest:
    # Polymorphic trigger (what initiated it)
    triggering_entity_type: str  # 'CapExProposal', 'HiringRequest', etc.
    triggering_entity_id: UUID
    
    # Polymorphic requester (who needs budget)
    requesting_entity_type: str  # 'Department', 'Workspace', 'User', 'Project'
    requesting_entity_id: UUID
    
    # Budget details
    requested_amount: Decimal
    total_allocated: Decimal
    justification: str
    
    # Simple status
    status: str  # 'draft', 'submitted', 'allocated', 'approved', 'rejected', 'transferred'
    
    # Relationships
    allocations: CrossUtilizationAllocation[]
```

### **2. CrossUtilizationAllocation (Budget Sources)**
- **Purpose:** Links request to actual budget sources
- **Polymorphic:** Any budget type (projects, departments, workspaces)

```python
class CrossUtilizationAllocation:
    request_id: UUID
    donor_budget_id: UUID  # BudgetAllocation.id
    allocated_amount: Decimal
    allocated_by: UUID
    status: str
```

### **3. Workflow System (Existing!)**
- **WorkflowRun:** Orchestrates entire process
- **ApprovalRequest:** Tracks approvals
- **No duplication!**

---

## ✅ **Key Design Decisions**

| Decision | Rationale |
|----------|-----------|
| **Fully Polymorphic** | Both trigger & requester can be ANY entity type |
| **No source_department_id** | Sources tracked in allocations (can be mixed types) |
| **No approval fields** | Reuse workflow system's ApprovalRequest |
| **Generic terminology** | "first_level"/"next_level" instead of "department"/"strategic" |
| **Workflow activity** | Part of larger workflow, not standalone |
| **Manifest config** | Use Playbook.manifest['cross_utilization'] |

---

## 🎨 **Playbook Configuration**

```python
playbook.manifest = {
    "cross_utilization": {
        "enabled": True,
        "first_level_approver_role": "HOD",
        "next_level_approver_role": "SPG",
        "max_allocation_per_project": 0.5,
        "approval_threshold": 500000,
        "allowed_source_types": ["AOPProject", "DepartmentBudget", "WorkspaceBudget"],
        "allow_internal": True,
        "allow_external": True
    }
}
```

---

## 🔄 **Workflow Flow**

```
1. User creates CrossUtilizationRequest (draft)
   ↓
2. Triggers workflow activity
   ↓
3. Workflow creates ApprovalRequest(s) dynamically
   - Role resolution via BusinessRole + RoleMap
   - Context-aware (workspace, department)
   ↓
4. Approver allocates budgets
   - Service.allocate_budgets()
   - Creates CrossUtilizationAllocation records
   ↓
5. Workflow handles routing
   - May create additional ApprovalRequests
   - Based on manifest configuration
   ↓
6. Final approval → Transfer budgets
   - Service.apply_budget_transfer()
   - Updates BudgetAllocation entities
```

---

## 🧩 **Integration with Existing Systems**

### **Playbook (Existing)**
✅ Uses `manifest` JSONB field  
✅ No schema changes needed

### **BusinessRole (Existing)**
✅ Account-level role definitions  
✅ Generic codes (HOD, SPG, etc.)

### **RoleMap (Existing)**
✅ Maps roles to users  
✅ Context-aware resolution

### **Resolver (Existing)**
✅ Runtime role resolution  
✅ Used by workflows

### **WorkflowRun + ApprovalRequest (Existing)**
✅ Orchestrates approvals  
✅ No duplication of logic

---

## 📋 **Service Responsibilities**

### **CrossUtilizationService**
- `create_request()` - Create data entity
- `allocate_budgets()` - Record allocations
- `apply_budget_transfer()` - Execute transfer
- `validate_allocations()` - Business rule validation

### **NO approval routing logic!**
- Workflow system handles all routing
- Service just manages data

---

## ✅ **Benefits**

1. **Clean Architecture**
   - Clear separation: data vs workflow
   - No duplication of approval logic
   - Reuses existing systems

2. **Maximum Flexibility**
   - Works with ANY entity type
   - Configurable per playbook
   - Dynamic role resolution

3. **Easy to Maintain**
   - Single source of truth (workflow)
   - Simple service code
   - No hardcoded logic

4. **Future-Proof**
   - Extends to new playbooks easily
   - Supports new entity types
   - Scales with complexity

---

## 🚀 **Ready for Implementation!**

All design decisions locked. No ambiguities. Ready to code! 🎯
