# 🎯 Approval Complexity Analysis

**Date:** October 25, 2025
**Context:** Discovering that approval rules have MULTIPLE dimensions, not just amount

---

## 📊 **Multiple Approval Dimensions**

### **Dimension 1: Amount-Based (What we saw)**
| Amount Range | Approvers |
|--------------|-----------|
| ≤ ₹5L | GM |
| >₹5L & ≤₹10L | GM → VP |
| >₹10L & ≤₹15L | GM → VP → EVP |
| >₹15L & ≤₹20L | GM → VP → EVP → Dy.CEO |
| >₹20L | GM → VP → EVP → Dy.CEO → CEO |

---

### **Dimension 2: Budget Status**
Different approval chains based on whether proposal is budgeted:

#### **Budgeted (In AOP)**
```
Proposal is in Annual Operating Plan
→ Already planned and approved at year start
→ SIMPLIFIED approval chain
→ May skip levels or auto-approve

Example:
- ₹0-10L: Auto-approve (GM signature only)
- ₹10-20L: GM approval only
- >₹20L: GM + VP (skip higher levels)
```

#### **Unbudgeted (Not in AOP)**
```
Proposal is NEW, not planned
→ Full scrutiny required
→ COMPLETE approval chain
→ All levels must approve

Example (same amounts, more approvers):
- ₹0-10L: GM + VP
- ₹10-20L: GM + VP + EVP
- >₹20L: Full chain (GM → VP → EVP → Dy.CEO → CEO)
```

---

### **Dimension 3: Proposal Category?**
Might also vary by:
- **Maintenance** (recurring) → Simpler approval
- **Capital Expense** (one-time) → Full approval
- **Emergency** → Fast-track approval
- **IT/Software** → Different approval chain (IT Head involved)
- **Real Estate** → Different approvers

---

### **Dimension 4: Department?**
- Each department might have different thresholds
- Or use same thresholds but different role mappings

---

## 🤯 **This is Actually a Multi-Dimensional Matrix!**

### **Full Complexity:**
```
Approval Chain = f(
    amount,
    is_budgeted,
    category,
    department,
    urgency,
    ...
)
```

### **Example Scenarios:**

**Scenario 1: Budgeted IT Expense, ₹8L**
- Category: IT
- Budgeted: Yes
- Amount: ₹8L
→ Approval: GM only (auto-approved, in AOP)

**Scenario 2: Unbudgeted Real Estate, ₹8L**
- Category: Real Estate
- Budgeted: No
- Amount: ₹8L
→ Approval: GM → VP → Real Estate Head → CFO

**Scenario 3: Emergency Maintenance, ₹25L**
- Category: Maintenance
- Budgeted: No (emergency)
- Urgency: High
- Amount: ₹25L
→ Approval: GM → VP → EVP (fast-track, skip CEO)

---

## 💡 **Design Options**

### **Option A: Matrix per Dimension (Complex but Complete)**
```python
ApprovalMatrix:
  - amount_range
  - is_budgeted: bool
  - category: str (optional)
  - department_id: UUID (optional)
  - urgency: str (optional)
  - approval_levels: [...]

# Results in MANY matrix records:
Matrix 1: ₹0-5L, budgeted=True
Matrix 2: ₹0-5L, budgeted=False
Matrix 3: ₹5-10L, budgeted=True
Matrix 4: ₹5-10L, budgeted=False
...
```

**Pros:** Handles all scenarios
**Cons:** Explosion of records, hard to maintain

---

### **Option B: Base Matrix + Rule Modifiers (Flexible)**
```python
ApprovalMatrix:
  - amount_range
  - base_approval_chain: [GM, VP, EVP, CEO]

ApprovalRule:
  - condition: {is_budgeted: true}
  - action: "simplify_chain"
  - modified_chain: [GM]  # OR skip_levels: [3,4,5]

ApprovalRule:
  - condition: {category: "IT", amount < 1000000}
  - action: "add_approver"
  - additional_approver: "IT_HEAD"
  - insert_at_level: 2
```

**Pros:** Very flexible, handles complex scenarios
**Cons:** Complex rule engine, harder to understand

---

### **Option C: Separate Matrices (KISS + Practical)**
```python
# Simple separation by major dimension
ApprovalMatrixType = "budgeted" | "unbudgeted"

ApprovalMatrix:
  - amount_range
  - matrix_type: ApprovalMatrixType
  - approval_levels: [...]

# Results in:
Matrix 1: ₹0-5L, type=budgeted → [GM]
Matrix 2: ₹0-5L, type=unbudgeted → [GM, VP]
Matrix 3: ₹5-10L, type=budgeted → [GM]
Matrix 4: ₹5-10L, type=unbudgeted → [GM, VP, EVP]
...
```

**Pros:** Simple to understand, covers main use case
**Cons:** Doubles the records, but manageable

---

### **Option D: Just Amount-Based + Manual Overrides (KISS++)**
```python
# Keep it simple for now
ApprovalMatrix:
  - amount_range
  - approval_levels: [GM, VP, EVP, CEO]
  # No rules, no conditions

# In the WORKFLOW, apply business logic:
def get_required_approvers(proposal):
    # Get base chain from matrix
    base_chain = get_matrix_for_amount(proposal.amount)

    # Apply business rules in code
    if proposal.is_budgeted:
        return base_chain[:1]  # Just GM

    if proposal.category == "emergency":
        return base_chain[:-1]  # Skip CEO

    return base_chain  # Full chain
```

**Pros:** SIMPLEST, flexible in code, easy to change
**Cons:** Business logic in code, not in database/UI

---

## 🤔 **Questions to Clarify:**

### **1. How many "types" of matrices do you actually need?**
- Just: Budgeted vs Unbudgeted?
- Or also: By category (IT, Real Estate, Maintenance)?
- Or also: By department?
- Or also: By urgency?

### **2. Are the rules STATIC or do they need to be CONFIGURABLE?**
- Static: "Budgeted always skips levels 3-5" → Hardcode in workflow
- Configurable: Users can define rules via UI → Need ApprovalRule entity

### **3. What's the PRIMARY driver?**
- **Amount** (most important)
- **Budget status** (second most important)
- **Category** (less important)
- **Department** (context, not driver)

---

## 💡 **My Recommendation for GMR:**

### **Start with Option C: Separate by Budget Status**

**Why:**
1. Budget status is BINARY (yes/no) - easy to model
2. Budgeted vs Unbudgeted is a MAJOR difference
3. Other dimensions (category, urgency) can be handled later
4. Still KISS - just 2x the matrices

### **Implementation:**
```python
ApprovalMatrix:
  - min_amount
  - max_amount
  - matrix_type: "budgeted" | "unbudgeted"
  - approval_levels: [...]

# For GMR:
5 budgeted matrices (simplified approval)
5 unbudgeted matrices (full approval)
= 10 total matrices
```

### **UI Design:**
```
┌─────────────────────────────────────────────────────┐
│ Approval Thresholds          [Budgeted ▼] [+ New]  │
├─────────────────────────────────────────────────────┤
│                                                     │
│ BUDGETED PROPOSALS (In AOP)                        │
│ ┌─────────────────────────────────────────────────┐│
│ │ ₹0-5L    │ GM                    │ Active      ││
│ │ ₹5-10L   │ GM                    │ Active      ││
│ │ ₹10-15L  │ GM → VP               │ Active      ││
│ └─────────────────────────────────────────────────┘│
│                                                     │
│ UNBUDGETED PROPOSALS (Not in AOP)                  │
│ ┌─────────────────────────────────────────────────┐│
│ │ ₹0-5L    │ GM → VP               │ Active      ││
│ │ ₹5-10L   │ GM → VP → EVP         │ Active      ││
│ │ >₹20L    │ GM → VP → EVP → CEO   │ Active      ││
│ └─────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────┘
```

---

## 🚀 **Proposed Implementation:**

### **Phase 1: Core (Today)**
- ✅ ApprovalMatrix entity with `matrix_type`
- ✅ ApprovalLevel entity (clean, no rules)
- ✅ UI with tabs: Budgeted | Unbudgeted
- ✅ Simple create/edit dialogs

### **Phase 2: Later (When Needed)**
- Additional dimensions (category, urgency)
- More sophisticated rules
- Conditional logic engine

---

**Shall I proceed with Option C: Matrix Type = Budgeted/Unbudgeted?** 🎯

This keeps it KISS while handling GMR's actual requirements!
